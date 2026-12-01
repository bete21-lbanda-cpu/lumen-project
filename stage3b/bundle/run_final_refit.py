"""Freeze roles, select hourly ETS on development data, then refit before FY2025."""
import gc,time,json,warnings
import numpy as np
import pandas as pd
import joblib
from final_refit_core import *
from tuning_core import calendar_origins,Cohort,fit_ets_config,predict_ets_cohort
from run_models import write_json

def log(s):print(time.strftime('%H:%M:%S')+' '+s,flush=True)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
 RUN.mkdir(parents=True,exist_ok=True);models=RUN/'models';models.mkdir(exist_ok=True)
 prior=ROOT/'runs/peak_weighting_v2';verified=json.loads((prior/'verification_report.json').read_text());assert verified['status']=='passed' and verified['source_fingerprints']==peak_fingerprint()
 spec=dict(version='final_refit_v1',source_fingerprint=source_fingerprint(),cutoff_exclusive=str(CUTOFF.date()),station_count=31,
  candidate_roles={'next_hour_primary':'ETS variant selected by prior three-month development-window MAE',
   'next_day_primary':'Normal-training Extra Trees','next_week_primary':'Normal-training Extra Trees',
   'next_day_peak_emphasis':'Extra Trees with high-demand multiplier 4','next_week_peak_emphasis':'Extra Trees with high-demand multiplier 4'},
  trees=TREE_CONFIG,tree_fit_threads=1,tree_prediction_threads=1,seed=SEED,training_rows_requested=TRAINING_ROWS,training_rows_actual_per_tree_horizon=19995,
  training_sampling='Frozen station-balanced point sampling across the full available pre-cutoff period; same rows for ordinary and weighted versions',
  normalization='Station median trusted demand calculated before cutoff',peak_threshold='Station 90th-percentile trusted demand before cutoff',peak_weight_normalization='Mean sample weight one within each station',
  ETS_selection=dict(train_end_exclusive='2024-02-01',selection_end_exclusive=str(CUTOFF.date()),calendar_origins=18,variants=ETS_GRID,metric='Pooled raw-MW MAE on eligible next-hour curves',tie_break='Lower variant index',
   purpose='Final development setting selection; this is not an independent final-test score'),
  final_test_start=str(CUTOFF.date()),final_test_scored=False,source_scope='Corrected FY2020-FY2024 cache only; no FY2025 source archive read',
  limitations=['31 substations; four more identities are needed to reach 35.','Repeat quarantine remains an unverified retrospective sensitivity assumption.',
   'Published extreme peaks remain unvalidated and are retained.','Peak-emphasis predictions are not calibrated upper bounds.',
   'Saved backtest checkpoints are replaced only by new final-development artifacts in this separate run; prior experiments remain unchanged.',
   'Demonstration dates begin in May 2024 from the historical endpoint; future actuals remain unavailable and unscored.'],
  evidence_files=[dict(path=p.relative_to(ROOT).as_posix(),sha256=digest(p)) for p in [prior/'verification_report.json',prior/'candidate_assessment.json',prior/'summary.json',prior/'guardrail_outcomes.json',ROOT/'runs/tuning_v1/summary.json']])
 spec=json.loads(json.dumps(spec));sp=RUN/'specification.json'
 if sp.exists():assert json.loads(sp.read_text())==spec,'Changed final-fit specification; use a new version'
 else:write_json(sp,spec)
 mp=RUN/'manifest.json'
 if mp.exists() and json.loads(mp.read_text()).get('status')=='complete':
  assert json.loads(mp.read_text())['source_fingerprint']==spec['source_fingerprint'];log('FINAL REFIT ALREADY COMPLETE');return
 manifest=dict(status='running',source_fingerprint=spec['source_fingerprint'],trained_before_exclusive=str(CUTOFF.date()),final_test_scored=False)
 write_json(mp,manifest)
 selection_dir=RUN/'hour_selection';selection_dir.mkdir(exist_ok=True);inner=QualityForecastData('2024-02-01','2024-05-01')
 origins=calendar_origins(inner,True);cohort=Cohort(inner,origins,4);records=[];cubes={};refs=[]
 for k,config in enumerate(ETS_GRID):
  path=selection_dir/f'ETS_candidate_{k}.json';log('Selecting hourly ETS variant '+str(k)+' '+str(config))
  if path.exists() and json.loads(path.read_text()).get('source_fingerprint')==spec['source_fingerprint']:info=json.loads(path.read_text())
  else:
   info=fit_ets_config(inner,config,path);info['source_fingerprint']=spec['source_fingerprint'];write_json(path,info)
  pred,checks=predict_ets_cohort(cohort,info);refs.extend(checks);record,details=cohort.metric('ETS_candidate_'+str(k),'ETS',pred,info['fit_seconds'])
  record.update(candidate_index=k,scope='Development selection only',config=config);records.append(record);cubes[record['model']]=pred
  log('Hourly candidate '+str(k)+' selection MAE '+format(record['mae_mw'],'.6f')+' MW')
 chosen=min(records,key=lambda r:(r['mae_mw'],r['candidate_index']))
 selection=dict(chosen_index=chosen['candidate_index'],chosen_config=chosen['config'],chosen_selection_mae_mw=chosen['mae_mw'],selection_records=records,
  train_end_exclusive='2024-02-01',selection_end_exclusive='2024-05-01',origins=len(origins),eligible_station_curves=int(cohort.eligibility.sum()),possible_station_curves=int(cohort.eligibility.size),
  coverage_percent=float(100*cohort.eligibility.mean()),minimum_station_curves=int(cohort.eligibility.sum(axis=0).min()),reference_checks=refs,final_test_scored=False)
 write_json(selection_dir/'selection.json',selection);pd.DataFrame(records).to_csv(selection_dir/'selection_scores.csv',index=False)
 cohort.save(selection_dir/'selection_curves_h4.npz',cubes)
 del inner,cohort,cubes,pred;gc.collect()
 data=DevelopmentRefitData();data.save_preparation(RUN/'data_preparation.npz')
 np.savez_compressed(RUN/'training_references.npz',station_names=np.array(data.names),station_medians=data.medians,high_threshold_mw=data.high_threshold,
  cutoff_exclusive=np.array(str(CUTOFF.date())),source_fingerprint_json=np.array(json.dumps(spec['source_fingerprint'])))
 log('Refitting selected hourly ETS on clean historical segments before '+str(CUTOFF.date()))
 info=fit_ets_config(data,selection['chosen_config'],models/'ETS_next_hour.json');info.update(source_fingerprint=spec['source_fingerprint'],role='primary',horizon_steps=4)
 write_json(models/'ETS_next_hour.json',info)
 fits=[]
 for horizon,H in [('next_day',96),('next_week',672)]:
  X,y,s,o,h,target,weights,details=training_examples(data,H)
  np.savez_compressed(RUN/f'training_indices_h{H}.npz',station=s,origin=o,lead=h,target_mw=target,normalized_target=y,peak_sample_weight=weights)
  for role,multiplier in [('primary',1),('peak_emphasis',4)]:
   log('Final fit '+horizon+' '+role+' on '+str(len(y))+' point examples')
   begun=time.perf_counter();model=final_estimator(H)
   with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter('always')
    model.fit(X,y) if multiplier==1 else model.fit(X,y,sample_weight=weights)
   if caught:raise RuntimeError('Unexpected final-fit warning: '+repr([str(w.message) for w in caught]))
   seconds=time.perf_counter()-begun
   bundle=dict(estimator=model,station_names=data.names,station_scales=data.medians,high_threshold_mw=data.high_threshold,feature_names=data.feature_names,
    horizon_steps=H,role=role,high_demand_multiplier=multiplier,weight_details=details if multiplier==4 else [],tree_config=TREE_CONFIG,
    trained_before_exclusive=str(CUTOFF.date()),source_fingerprint=spec['source_fingerprint'],training_rows=len(y),fit_seconds=seconds,seed=SEED+H,threads=1,quality_policy=POLICY)
   path=models/f'ExtraTrees_{horizon}_{role}.joblib';joblib.dump(bundle,path,compress=3)
   ix=np.unique(np.rint(np.linspace(0,len(X)-1,101)).astype(int));np.savez_compressed(path.with_name(path.stem+'_probe.npz'),X=X[ix],prediction=model.predict(X[ix]))
   fits.append(dict(horizon=horizon,role=role,training_rows=len(y),high_demand_multiplier=multiplier,fit_seconds=seconds,model_path=path.relative_to(RUN).as_posix()))
   del model,bundle;gc.collect()
  del X,y,s,o,h,target,weights,details;gc.collect()
 write_json(RUN/'fit_summary.json',fits)
 model_paths=[models/'ETS_next_hour.json']+sorted(models.glob('*.joblib'))
 manifest.update(status='models_fitted',station_names=data.names,station_count=data.nstation,development_first_timestamp=str(data.dates[0]),development_last_timestamp=str(data.dates[-1]),
  ETS_config=selection['chosen_config'],training_rows_per_tree_horizon=19995,model_files=[dict(path=p.relative_to(RUN).as_posix(),bytes=p.stat().st_size,sha256=digest(p)) for p in model_paths])
 write_json(mp,manifest);del data;gc.collect()
 from forecast_final import write_endpoint_forecasts
 forecast=write_endpoint_forecasts();manifest.update(status='complete',fitted_model_roles=5,demonstration_issue_timestamp=forecast['issue_timestamp'],demonstration_eligible_stations=forecast['history_eligible_stations'],demonstration_accuracy_scored=False)
 write_json(mp,manifest);log('FINAL DEVELOPMENT REFIT COMPLETE')

if __name__=='__main__':main()
