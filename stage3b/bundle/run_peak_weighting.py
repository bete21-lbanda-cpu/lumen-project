"""Bounded high-demand weighting with inner-only guardrails and later evaluation."""
import os,sys,json,gc,argparse,subprocess
from pathlib import Path
from peak_weighting_core import *
from run_cross_validation import FOLDS

def reproduce_control(cohort,pred,fold,stage,family,config):
 path=PRIOR/f'fold{fold:02d}'/f'{stage}_curves_h{cohort.H}.npz'
 with np.load(path,allow_pickle=False) as z:
  np.testing.assert_array_equal(cohort.actual,z['actual']);np.testing.assert_array_equal(cohort.eligibility,z['eligible_curves'])
  np.testing.assert_array_equal(np.array([str(d) for d in cohort.data.dates[cohort.origins]]),z['forecast_origins'])
  name=family+'_c'+str(config) if stage=='inner' else family+'_tuned'
  old=z[name];np.testing.assert_allclose(pred,old,rtol=2e-6,atol=2e-5,equal_nan=True)
  valid=np.isfinite(cohort.actual);maximum=float(np.max(np.abs(pred[valid]-old[valid])))
 return dict(fold=fold,stage=stage,horizon=cohort.H,family=family,max_absolute_difference_mw=maximum,reference=str(path),status='passed')

def fold_run(number):
 a,b=FOLDS[number-1];inner_a=str((pd.Timestamp(a)-pd.DateOffset(months=3)).date())
 folder=RUN/f'fold{number:02d}';folder.mkdir(parents=True,exist_ok=True);model_dir=folder/'models';model_dir.mkdir(exist_ok=True)
 manifest=dict(status='running',fold=number,inner_train_end_exclusive=inner_a,inner_validation_end_exclusive=a,outer_train_end_exclusive=a,outer_validation_end_exclusive=b,
  source_fingerprints=code_fingerprint(),final_test_scored=False)
 write_json(folder/'manifest.json',manifest)
 prior_selection=json.loads((PRIOR/f'fold{number:02d}'/'selection.json').read_text());choices={};control_checks=[];inner_records=[];inner_station=[]
 data=QualityForecastData(inner_a,a);data.save_preparation(folder/'inner_preparation.npz');origins=calendar_origins(data,True)
 for horizon,H in [('next_day',96),('next_week',672)]:
  X,y,s,target,q90=training_pack(data,H,INNER_ROWS,'inner',number,folder);cohort=PeakCohort(data,origins,H)
  np.savez_compressed(folder/f'inner_references_h{H}.npz',station_names=np.array(data.names),station_medians=data.medians,high_threshold_mw=q90)
  models={};config={f:prior_selection['per_family'][horizon][f]['candidate'] for f in FAMILIES}
  for f in FAMILIES:
   for m in MULTIPLIERS:
    name=key(f,m);log(f'Fold {number}: inner {horizon} {name}, {len(y)} training examples')
    models[name],bundle=fit_candidate(data,f,config[f],m,H,X,y,s,target,q90,model_dir/f'inner_{name}_h{H}.joblib')
  cubes=cohort.forecast(models,f'Fold {number} inner {horizon}');records=[]
  for f in FAMILIES:
   for m in MULTIPLIERS:
    name=key(f,m);r,detail=cohort.measure(name,f,m,cubes[name],'inner',number,q90);records.append(r);inner_station.extend(detail);inner_records.append(r)
    if m==1:control_checks.append(reproduce_control(cohort,cubes[name],number,'inner',f,config[f]))
  choices[horizon]=dict(per_family={f:pick_inner([r for r in records if r['family']==f],reference_family=f) for f in FAMILIES},overall=pick_inner(records),tree_config_indices=config)
  cohort.save(folder/f'inner_curves_h{H}.npz',cubes)
  write_json(folder/'inner_metrics.json',inner_records);write_json(folder/'inner_station_metrics.json',inner_station);write_json(folder/'selection.json',choices)
  log('INNER SELECTION '+horizon+' '+json.dumps({f:choices[horizon]['per_family'][f]['chosen']['multiplier'] for f in FAMILIES})+' overall '+choices[horizon]['overall']['chosen']['model'])
  del X,y,s,target,cohort,models,cubes;gc.collect()
 del data;gc.collect()
 data=QualityForecastData(a,b);data.save_preparation(folder/'outer_preparation.npz');origins=calendar_origins(data);outer_records=[];outer_station=[]
 for horizon,H in [('next_day',96),('next_week',672)]:
  X,y,s,target,q90=training_pack(data,H,OUTER_ROWS,'outer',number,folder);cohort=PeakCohort(data,origins,H)
  np.savez_compressed(folder/f'outer_references_h{H}.npz',station_names=np.array(data.names),station_medians=data.medians,high_threshold_mw=q90)
  chosen=choices[horizon];required={(f,1) for f in FAMILIES}
  for item in [*[chosen['per_family'][f]['chosen'] for f in FAMILIES],chosen['overall']['chosen']]:required.add((item['family'],item['multiplier']))
  models={}
  for f,m in sorted(required):
   name=key(f,m);config=chosen['tree_config_indices'][f];log(f'Fold {number}: outer {horizon} refitting {name}, {len(y)} examples')
   models[name],bundle=fit_candidate(data,f,config,m,H,X,y,s,target,q90,model_dir/f'outer_{name}_h{H}.joblib')
  raw_cubes=cohort.forecast(models,f'Fold {number} outer {horizon}')
  for f in FAMILIES:control_checks.append(reproduce_control(cohort,raw_cubes[key(f,1)],number,'outer',f,chosen['tree_config_indices'][f]))
  roles={}
  for f in FAMILIES:
   roles[f+'_unweighted']=(key(f,1),f,1)
   c=chosen['per_family'][f]['chosen'];roles[f+'_peak_selected']=(c['model'],f,c['multiplier'])
  c=chosen['overall']['chosen'];roles['peak_strategy_selected']=(c['model'],c['family'],c['multiplier'])
  cubes={}
  for role,(name,f,m) in roles.items():
   cubes[role]=raw_cubes[name];r,detail=cohort.measure(role,f,m,cubes[role],'outer',number,q90)
   outer_records.append(r);outer_station.extend(detail)
   log(f'Fold {number} {horizon} {role}: relative MAE {r["mae_percent_reference"]:.4f}%, actual-peak shortfall {r["actual_peak_shortfall_mean_percent_reference"]:.4f}%')
  with np.load(PRIOR/f'fold{number:02d}'/f'outer_curves_h{H}.npz',allow_pickle=False) as z:
   cubes['random_forest_reference']=z['random_forest_tuned'];r,detail=cohort.measure('random_forest_reference','random_forest',1,cubes['random_forest_reference'],'outer',number,q90)
  outer_records.append(r);outer_station.extend(detail)
  cohort.save(folder/f'outer_curves_h{H}.npz',cubes)
  write_json(folder/('outer_roles_h'+str(H)+'.json'),roles)
  write_json(folder/'outer_metrics.json',outer_records);write_json(folder/'outer_station_metrics.json',outer_station)
  del X,y,s,target,cohort,models,cubes,raw_cubes;gc.collect()
 write_json(folder/'control_reproduction.json',control_checks)
 assert len(inner_records)==12 and len(outer_records)==12 and len(control_checks)==8
 manifest.update(status='complete',inner_scores=len(inner_records),outer_scores=len(outer_records),outer_issue_times=len(origins),selection_uses_outer_scores=False)
 write_json(folder/'manifest.json',manifest);log(f'PEAK WEIGHTING FOLD {number} COMPLETE')

def main():
 p=argparse.ArgumentParser();p.add_argument('--fold',type=int);args=p.parse_args()
 if args.fold:fold_run(args.fold);return
 RUN.mkdir(parents=True,exist_ok=True)
 spec=dict(source_fingerprints=code_fingerprint(),folds=FOLDS,families=FAMILIES,high_demand_multipliers=MULTIPLIERS,
  high_demand_definition='Target MW at or above station training-only 90th percentile',weight_normalization='Within each station, rescale sample weights to mean one; preserve equal total station weight',
  inner_rows_requested=INNER_ROWS,outer_rows_requested=OUTER_ROWS,inner_origins=18,outer_schedule='Frozen tuning_v1 daily-origin schedule; 936 issue times total',
  tree_settings='Each family uses its existing inner-MAE-selected tree settings from tuning_v1; only high-demand weights are compared',
  selection=dict(primary='Minimum equal-station actual-peak-time mean shortfall / training median demand',
   full_curve_guardrail='Inner normalized MAE <= 1.05 times reference',peak_guardrail='Inner normalized whole-curve peak magnitude MAE <= 1.05 times reference',
   reference='Own unweighted model for per-family choice; lowest-inner-normalized-MAE unweighted family for overall strategy',
   tie_break='Lower multiplier, then family name',guardrail_scope='Inner means only; not a guarantee on later folds or an operating acceptance limit'),
  fit_threads={'extra_trees':1,'xgboost':2},prediction_threads=1,seed=SEED,final_test_scored=False,final_test_start='2024-05-01',station_count=31,
  limitations=['Repeated-profile quarantine is an unverified retrospective sensitivity assumption.','Exceptional source peaks are unvalidated and remain included.',
   'Development periods have been inspected before; FY2025 remains the reserved final test.','Daily week-ahead curves overlap and are correlated.',
   'Weights may worsen overprediction or full-curve errors; later-period guardrail violations are reported without reselection.','Next-hour ETS is unchanged; this experiment targets day and week tree models.'])
 prior_inputs=[]
 for number in range(1,6):
  directory=PRIOR/f'fold{number:02d}'
  paths=[directory/'selection.json',directory/'inner_metrics.json',directory/'outer_metrics.json']
  paths += [directory/f'{stage}_{kind}_h{H}.npz' for stage in ['inner','outer'] for kind in ['training','curves'] for H in [96,672]]
  for item in paths:prior_inputs.append(dict(path=item.relative_to(ROOT).as_posix(),sha256=hashlib.sha256(item.read_bytes()).hexdigest(),bytes=item.stat().st_size))
 spec['prior_inputs']=prior_inputs
 spec=json.loads(json.dumps(spec));path=RUN/'specification.json'
 if path.exists():assert json.loads(path.read_text())==spec,'Changed experiment; use a new run version'
 else:write_json(path,spec)
 records=[]
 for number in range(1,6):
  folder=RUN/f'fold{number:02d}';mp=folder/'manifest.json';done=mp.exists() and json.loads(mp.read_text()).get('status')=='complete'
  if done:assert json.loads(mp.read_text())['source_fingerprints']==spec['source_fingerprints']
  else:subprocess.run([sys.executable,str(Path(__file__).resolve()),'--fold',str(number)],cwd=ROOT,check=True)
  records.extend(json.loads((folder/'outer_metrics.json').read_text()))
 write_json(RUN/'fold_metrics.json',records);pd.DataFrame(records).to_csv(RUN/'fold_metrics.csv',index=False)
 summary=aggregate(records);write_json(RUN/'summary.json',summary);pd.DataFrame(summary).to_csv(RUN/'summary.csv',index=False)
 write_json(RUN/'manifest.json',dict(status='complete',folds=5,outer_scores=len(records),inner_scores=60,station_count=31,final_test_scored=False,source_fingerprints=spec['source_fingerprints']))
 log('ALL PEAK-WEIGHTING FOLDS COMPLETE')

if __name__=='__main__':main()
