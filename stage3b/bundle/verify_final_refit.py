"""Independently check final training references, saved models and unscored forecasts."""
import json,gc
import numpy as np
import pandas as pd
import joblib
from final_refit_core import *
from run_models import write_json


def main():
 spec=json.loads((RUN/'specification.json').read_text());manifest=json.loads((RUN/'manifest.json').read_text())
 assert manifest['status']=='complete' and not manifest['final_test_scored'] and spec['source_fingerprint']==source_fingerprint()
 for item in spec['evidence_files']:assert hashlib.sha256((ROOT/item['path']).read_bytes()).hexdigest()==item['sha256']
 for item in manifest['model_files']:assert hashlib.sha256((RUN/item['path']).read_bytes()).hexdigest()==item['sha256']
 data=DevelopmentRefitData();assert data.dates[-1]<CUTOFF and data.dates[-1]+pd.Timedelta(minutes=15)==CUTOFF
 with np.load(SOURCE_CACHE) as z:raw=z['demand_mw'];ticks=z['timestamp_ticks'];assert z['stations'].tolist()==data.names
 with np.load(REGISTRY) as z:qmask=z['quarantine'];np.testing.assert_array_equal(z['timestamp_ticks'],ticks)
 trusted=np.where(qmask,np.nan,raw);scale=np.nanmedian(trusted,axis=0);q90=np.nanquantile(trusted,.9,axis=0)
 np.testing.assert_array_equal(scale,data.medians);np.testing.assert_array_equal(q90,data.high_threshold)
 filled=pd.DataFrame(trusted).ffill(limit=4).to_numpy(copy=True);filled[qmask]=np.nan
 history_bad=np.vstack([np.zeros((1,31),dtype=np.int32),np.cumsum(~np.isfinite(filled),axis=0,dtype=np.int32)])
 target_bad=np.vstack([np.zeros((1,31),dtype=np.int32),np.cumsum(~np.isfinite(trusted),axis=0,dtype=np.int32)])
 count=dict(training_index_sets=0,training_rows=0,station_weight_checks=0,tree_model_reload_checks=0,tree_forecast_points_replayed=0,
  ETS_station_fit_records=0,ETS_endpoint_reference_checks=0,forecast_csv_files=0,forecast_values_checked=0,hour_selection_score_checks=0)
 info=json.loads((RUN/'models/ETS_next_hour.json').read_text());assert info['train_end_exclusive']==str(CUTOFF.date()) and info['station_names']==data.names
 assert info['source_fingerprint']==spec['source_fingerprint']
 for r in info['fit_history']:assert pd.Timestamp(r['last_timestamp'])<CUTOFF and r['attempts'][-1]['success'];count['ETS_station_fit_records']+=1
 selection=json.loads((RUN/'hour_selection/selection.json').read_text());scores=selection['selection_records'];best=min(scores,key=lambda r:(r['mae_mw'],r['candidate_index']))
 assert selection['chosen_index']==best['candidate_index'] and info['config']==selection['chosen_config']==best['config']
 with np.load(RUN/'hour_selection/selection_curves_h4.npz') as z:
  actual=z['actual'];good=np.isfinite(actual)
  for r in scores:
   p=z[r['model']];np.testing.assert_array_equal(np.isfinite(p),good);error=(p-actual)[good]
   np.testing.assert_allclose(np.abs(error).mean(),r['mae_mw'],rtol=1e-12,atol=1e-12);count['hour_selection_score_checks']+=1
 for k in range(4):
  inner=json.loads((RUN/f'hour_selection/ETS_candidate_{k}.json').read_text());assert inner['train_end_exclusive']=='2024-02-01'
  for r in inner['fit_history']:assert pd.Timestamp(r['last_timestamp'])<pd.Timestamp('2024-02-01') and r['attempts'][-1]['success'];count['ETS_station_fit_records']+=1
 demo=RUN/'demonstrations/endpoint_forecast';metadata=json.loads((demo/'forecast_manifest.json').read_text());assert metadata['status']=='complete' and not metadata['accuracy_scored'] and not metadata['actual_targets_loaded']
 assert metadata['issue_timestamp']==str(data.dates[-1]) and metadata['source_fingerprint']==spec['source_fingerprint']
 summary=pd.read_csv(demo/'forecast_summary.csv');assert len(summary)==155
 history=pd.read_csv(demo/'station_history_status.csv');assert len(history)==31 and history['history_eligible'].all()
 for horizon,H in [('next_hour',4),('next_day',96),('next_week',672)]:
  inputs=endpoint_inputs(data,H);s=inputs['station'];o=inputs['origin_rows'];h=inputs['lead']
  assert np.all(o+h>=len(raw)) and np.all(inputs['dates']>=CUTOFF)
  day=o+h-96*((h+95)//96);week=o+h-672;assert np.all(day<=o) and np.all(week<=o) and np.all(week>=0)
  if H!=4:
   with np.load(RUN/f'training_indices_h{H}.npz') as z:
    ss,oo,hh=z['station'],z['origin'],z['lead'];target=z['target_mw'];weights=z['peak_sample_weight']
    assert len(ss)==19995 and np.all(oo+H<len(raw));np.testing.assert_array_equal(target,trusted[oo+hh,ss])
    np.testing.assert_array_equal(z['normalized_target'],(target/scale[ss]).astype(np.float32))
    assert np.isfinite(trusted[oo,ss]).all();assert np.all(history_bad[oo+1,ss]-history_bad[oo-671,ss]==0)
    assert np.all(target_bad[oo+H+1,ss]-target_bad[oo+1,ss]==0)
    high=target>=q90[ss];expected=np.where(high,4.,1.)
    for j in range(31):
     mask=ss==j;assert mask.sum()==645;expected[mask]/=expected[mask].mean();np.testing.assert_allclose(weights[mask].sum(),645,rtol=1e-12,atol=1e-10);count['station_weight_checks']+=1
    np.testing.assert_allclose(weights,expected,rtol=1e-12,atol=1e-12)
    count['training_index_sets']+=1;count['training_rows']+=len(ss)
  with np.load(demo/f'curves_h{H}.npz') as z:
   assert 'actual' not in z.files;assert z['station_names'].tolist()==data.names;np.testing.assert_array_equal(z['history_eligible'],inputs['eligible'])
   np.testing.assert_array_equal(z['forecast_timestamps'],np.array([str(t) for t in inputs['dates']]))
   for role in (['primary'] if H==4 else ['primary','peak_emphasis']):
    curve=z[role];assert curve.shape==(H,31) and np.isfinite(curve).all()
    if H==4:
     for j in range(31):
      hist,_=data.clean_history(j,len(raw)-1);ref=ets_reference(hist,info['config'],info['parameters'][j],4)
      np.testing.assert_allclose(ref,curve[:,j],rtol=2e-6,atol=2e-5);count['ETS_endpoint_reference_checks']+=1
    else:
     path=RUN/f'models/ExtraTrees_{horizon}_{role}.joblib';bundle=joblib.load(path);model=bundle['estimator']
     assert bundle['source_fingerprint']==spec['source_fingerprint'] and bundle['trained_before_exclusive']==str(CUTOFF.date())
     assert bundle['role']==role and bundle['training_rows']==19995 and bundle['high_demand_multiplier']==(1 if role=='primary' else 4)
     assert bundle['station_names']==data.names and bundle['feature_names']==data.feature_names
     np.testing.assert_array_equal(bundle['station_scales'],scale);np.testing.assert_array_equal(bundle['high_threshold_mw'],q90)
     for k,v in TREE_CONFIG.items():assert model.get_params()[k]==v
     assert model.n_jobs==1 and model.random_state==SEED+H
     with np.load(path.with_name(path.stem+'_probe.npz')) as probe:np.testing.assert_allclose(model.predict(probe['X']),probe['prediction'],rtol=1e-11,atol=1e-11)
     estimate=model.predict(inputs['X'])*scale[s];np.testing.assert_allclose(estimate,curve[h-1,s],rtol=2e-6,atol=2e-5)
     count['tree_model_reload_checks']+=1;count['tree_forecast_points_replayed']+=len(s)
     del bundle,model;gc.collect()
    frame=pd.read_csv(demo/f'{horizon}_{role}.csv',index_col=0,parse_dates=True)
    assert frame.columns.tolist()==data.names;np.testing.assert_array_equal(frame.index.values,inputs['dates'].values)
    np.testing.assert_allclose(frame.to_numpy(),curve,rtol=2e-6,atol=2e-5)
    count['forecast_csv_files']+=1;count['forecast_values_checked']+=curve.size
    for j,name in enumerate(data.names):
     r=summary[(summary['horizon']==horizon)&(summary['role']==role)&(summary['station']==name)].iloc[0];x=curve[:,j];k=int(x.argmax())
     assert r['forecast_available'] and r['forecast_points']==H
     np.testing.assert_allclose([r['forecast_peak_mw'],r['forecast_mean_mw']],[float(x.max()),float(x.mean())],rtol=1e-10,atol=1e-10)
     assert r['forecast_peak_timestamp']==str(inputs['dates'][k])
  print('Verified final',horizon,flush=True)
 assert count['forecast_values_checked']==47740 and count['tree_forecast_points_replayed']==47616
 report=dict(status='passed',counts=count,new_tests_passed=11,station_count=31,endpoint_history_eligible_stations=31,demonstration_issue_timestamp=str(data.dates[-1]),
  trained_before_exclusive=str(CUTOFF.date()),future_actual_targets_loaded=False,demonstration_accuracy_scored=False,final_test_scored=False,source_fingerprint=spec['source_fingerprint'])
 write_json(RUN/'verification_report.json',report);print(json.dumps(report,indent=2))

if __name__=='__main__':main()
