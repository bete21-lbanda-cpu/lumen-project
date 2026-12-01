"""Run bounded nested chronological tuning on corrected development data only."""
import os,sys,json,time,gc,argparse,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parent
for key in ['TEMP','TMP']:os.environ[key]=str(ROOT/'work_tmp')
os.environ['MPLCONFIGDIR']=str(ROOT/'work_tmp'/'matplotlib')
import numpy as np
import pandas as pd
import joblib
from tuning_core import *
from run_cross_validation import FOLDS
RUN=ROOT/'runs'/'tuning_v1'

def log(s):print(time.strftime('%H:%M:%S')+' '+s,flush=True)

def tree_fit(family,candidate,H,X,y):
 begun=time.perf_counter();model=make_tree(family,candidate,H)
 with warnings.catch_warnings(record=True) as caught:
  warnings.simplefilter('always');model.fit(X,y)
 if caught:raise RuntimeError('Tree fit warnings: '+repr([str(w.message) for w in caught]))
 return model,time.perf_counter()-begun

def probe(model,X,path):
 ix=np.unique(np.rint(np.linspace(0,len(X)-1,101)).astype(int));small=X[ix]
 np.savez_compressed(path,X=small,prediction=model.predict(small))

def fold_run(number):
 folder=RUN/('fold'+format(number,'02d'));folder.mkdir(parents=True,exist_ok=True)
 models_dir=folder/'models';models_dir.mkdir(exist_ok=True)
 a,b=FOLDS[number-1];inner_a=str((pd.Timestamp(a)-pd.DateOffset(months=3)).date())
 manifest=dict(status='running',fold=number,inner_train_end_exclusive=inner_a,inner_validation_end_exclusive=a,
  outer_train_end_exclusive=a,outer_validation_end_exclusive=b,final_test_scored=False,fingerprints=fingerprint())
 write_json(folder/'manifest.json',manifest)
 inner=QualityForecastData(inner_a,a);io=calendar_origins(inner,True);inner.save_preparation(folder/'inner_preparation.npz')
 assert inner.validation_end==pd.Timestamp(a)
 log(f'Fold {number}: inner selection {inner_a} to {a}; {len(io)} fixed issue times')
 selected={};inner_rows=[];reference_checks=[]
 # Select ETS seasonal period and damping using inner next-hour curves only.
 c=Cohort(inner,io,4);ets_cubes={}
 for k,config in enumerate(ETS_GRID):
  log(f'Fold {number}: inner ETS candidate {k} {config}')
  info=fit_ets_config(inner,config,models_dir/f'inner_ETS_c{k}.json')
  pred,checks=predict_ets_cohort(c,info);reference_checks.extend(checks)
  r,_=c.metric(f'ETS_c{k}','ETS',pred,info['fit_seconds']);r.update(stage='inner',family='ETS',candidate=k,fold=number)
  inner_rows.append(r);ets_cubes[r['model']]=pred
  write_json(folder/'inner_metrics.json',inner_rows)
 c.save(folder/'inner_curves_h4.npz',ets_cubes)
 selected['next_hour']=dict(choose([r for r in inner_rows if r['family']=='ETS']))
 del c,ets_cubes;gc.collect()
 for horizon,H in [('next_day',96),('next_week',672)]:
  X,y=training(inner,H,INNER_ROWS,folder/f'inner_training_h{H}.npz');c=Cohort(inner,io,H)
  candidates={};fit_times={}
  for family in TREE_GRID:
   for k in range(3):
    log(f'Fold {number}: inner {horizon} {family} candidate {k}; {len(y)} rows')
    key=family+'_c'+str(k);candidates[key],fit_times[key]=tree_fit(family,k,H,X,y)
  cubes=c.predict_trees(candidates)
  for family in TREE_GRID:
   rows=[]
   for k in range(3):
    key=family+'_c'+str(k);r,_=c.metric(key,family,cubes[key],fit_times[key]);r.update(stage='inner',candidate=k,fold=number)
    inner_rows.append(r);rows.append(r)
   best=choose(rows)
   save_tree(candidates[best['model']],inner,H,models_dir/f'inner_{family}_h{H}.joblib',family,best['candidate'])
   probe(candidates[best['model']],X,models_dir/f'inner_{family}_h{H}_probe.npz')
  selected[horizon]=dict(choose([r for r in inner_rows if r['horizon']==horizon]))
  c.save(folder/f'inner_curves_h{H}.npz',cubes);write_json(folder/'inner_metrics.json',inner_rows)
  del X,y,c,candidates,cubes;gc.collect()
 write_json(folder/'selection.json',dict(overall=selected,per_family={h:{f:choose([r for r in inner_rows if r['horizon']==h and r['family']==f]) for f in TREE_GRID} for h in ['next_day','next_week']},selection_metric='inner validation MAE in raw MW; deterministic tie break',outer_scores_used=False))
 del inner;gc.collect()
 outer=QualityForecastData(a,b);oo=calendar_origins(outer);outer.save_preparation(folder/'outer_preparation.npz')
 log(f'Fold {number}: outer evaluation {a} to {b}; {len(oo)} issue times')
 records=[];station_metrics=[];baseline_checks=[]
 oldfolder=ROOT/'runs'/('fivefold_quality_v3_fold'+format(number,'02d'))
 def add(c,key,family,cube,fit=0):
  r,detail=c.metric(key,family,cube,fit);r.update(fold=number,stage='outer');records.append(r)
  station_metrics.append(dict(fold=number,model=key,horizon=r['horizon'],stations=detail))
  write_json(folder/'outer_metrics.json',records);write_json(folder/'station_metrics.json',station_metrics)
  log(f'Fold {number}: {r["horizon"]} {key}: MAE {r["mae_mw"]:.6f} MW; {r["eligible_station_curves"]} curves')
 def baseline_check(c,cube,H,oldkey):
  with np.load(oldfolder/f'curves_h{H}.npz',allow_pickle=False) as z:
   dates=np.array(z['forecast_origins'],dtype='datetime64[ns]');ix=np.searchsorted(outer.dates[oo].values,dates)
   np.testing.assert_array_equal(outer.dates[oo[ix]].values,dates)
   np.testing.assert_allclose(c.actual[ix],z['actual'],rtol=0,atol=0,equal_nan=True)
   np.testing.assert_allclose(cube[ix],z[oldkey],rtol=2e-6,atol=2e-5,equal_nan=True)
   mask=np.isfinite(z['actual']);delta=float(np.max(np.abs(cube[ix][mask]-z[oldkey][mask])))
  baseline_checks.append(dict(horizon=H,old_model=oldkey,retained_issue_times=len(ix),maximum_absolute_difference=delta))
 c=Cohort(outer,oo,4)
 oldinfo=json.loads((oldfolder/'models'/'ets_period_96.json').read_text());oldinfo['config']=ETS_GRID[0]
 frozen,checks=predict_ets_cohort(c,oldinfo);reference_checks.extend(checks);baseline_check(c,frozen,4,'ETS_96')
 default=fit_ets_config(outer,ETS_GRID[0],models_dir/'outer_ETS_default.json');control,checks=predict_ets_cohort(c,default);reference_checks.extend(checks)
 k=selected['next_hour']['candidate']
 chosen=default if k==0 else fit_ets_config(outer,ETS_GRID[k],models_dir/'outer_ETS_selected.json')
 if k==0:write_json(models_dir/'outer_ETS_selected.json',chosen)
 tuned,checks=predict_ets_cohort(c,chosen);reference_checks.extend(checks)
 cubes={'ETS_frozen_daily':frozen,'ETS_daily_refit':control,'ETS_inner_selected':tuned}
 for key,cube in cubes.items():add(c,key,'ETS',cube)
 c.save(folder/'outer_curves_h4.npz',cubes)
 del c,cubes,frozen,control,tuned;gc.collect()
 for horizon,H in [('next_day',96),('next_week',672)]:
  X,y=training(outer,H,OUTER_ROWS,folder/f'outer_training_h{H}.npz');c=Cohort(outer,oo,H)
  baseline=joblib.load(oldfolder/'models'/f'extra_trees_h{H}.joblib')
  np.testing.assert_array_equal(baseline['station_scales'],outer.medians);assert baseline['station_names']==outer.names
  models={'extra_trees_frozen_5k':baseline['estimator']};fit_times={'extra_trees_frozen_5k':0}
  log(f'Fold {number}: fitting {horizon} controls and selected trees on {len(y)} rows')
  control,elapsed=tree_fit('extra_trees',0,H,X,y);models['extra_trees_default_20k']=control;fit_times['extra_trees_default_20k']=elapsed
  save_tree(control,outer,H,models_dir/f'outer_extra_trees_default_h{H}.joblib','extra_trees',0)
  probe(control,X,models_dir/f'outer_extra_trees_default_h{H}_probe.npz')
  per_family={f:choose([r for r in inner_rows if r['horizon']==horizon and r['family']==f]) for f in TREE_GRID}
  aliases={}
  for f,row in per_family.items():
   key=f+'_tuned';k=row['candidate']
   if f=='extra_trees' and k==0:aliases[key]='extra_trees_default_20k';model=control
   else:models[key],fit_times[key]=tree_fit(f,k,H,X,y);model=models[key]
   save_tree(model,outer,H,models_dir/f'outer_{f}_tuned_h{H}.joblib',f,k)
   probe(model,X,models_dir/f'outer_{f}_tuned_h{H}_probe.npz')
  cubes=c.predict_trees(models)
  for key,target in aliases.items():cubes[key]=cubes[target];fit_times[key]=0
  cubes['inner_selected_tree']=cubes[selected[horizon]['family']+'_tuned'];fit_times['inner_selected_tree']=0
  baseline_check(c,cubes['extra_trees_frozen_5k'],H,'extra_trees')
  for key,cube in cubes.items():add(c,key,key.split('_tuned')[0] if key.endswith('_tuned') else 'tree_comparison',cube,fit_times[key])
  c.save(folder/f'outer_curves_h{H}.npz',cubes)
  del X,y,c,models,cubes,baseline,control;gc.collect()
 write_json(folder/'baseline_reproduction.json',baseline_checks)
 write_json(folder/'ETS_reference_checks.json',reference_checks)
 manifest.update(status='complete',outer_scores=len(records),inner_scores=len(inner_rows),outer_issue_times=len(oo),inner_issue_times=len(io))
 assert len(records)==15 and len(inner_rows)==22
 write_json(folder/'manifest.json',manifest)
 log(f'FOLD {number} COMPLETE')

def main():
 p=argparse.ArgumentParser();p.add_argument('--fold',type=int);args=p.parse_args()
 if args.fold:fold_run(args.fold);return
 RUN.mkdir(parents=True,exist_ok=True)
 spec=dict(fingerprints=fingerprint(),folds=FOLDS,tree_grid=TREE_GRID,ETS_grid=ETS_GRID,inner_rows_requested=INNER_ROWS,outer_rows_requested=OUTER_ROWS,
  inner_validation_months=3,inner_origins=18,outer_schedule='One calendar origin per day cycling all 24 hours, union the frozen 36-origin schedule; all full-week targets end before fold cutoff',
  selection='Minimum inner raw-MW MAE, per family and across families; outer observations not used for selection',
  quality_policy=POLICY,final_test_scored=False,final_test_start='2024-05-01',station_count=31,
  limitations=['Development periods have been inspected in earlier experiments; final FY2025 test remains reserved.',
   'Repeat quarantine is retrospective and unverified; this is a conservative sensitivity cohort.',
   'Overlapping daily week forecasts are correlated, not independent samples.',
   'Tuning is a bounded search; it does not establish a globally best model.'])
 specpath=RUN/'specification.json'
 if specpath.exists():assert json.loads(specpath.read_text())==spec,'Changed specification; use a new run version'
 else:write_json(specpath,spec)
 oldspec=json.loads((ROOT/'runs'/'fivefold_quality_v3'/'cross_validation_spec.json').read_text())
 assert spec['fingerprints']['frozen_source_sha256']==oldspec['source_code_sha256']
 quality=json.loads((ROOT/'quality_policy_v3'/'quality_policy.json').read_text())
 assert quality['source_cache_sha256']==spec['fingerprints']['source_cache_sha256']
 records=[]
 for number in range(1,6):
  folder=RUN/('fold'+format(number,'02d'));mp=folder/'manifest.json'
  complete=mp.exists() and json.loads(mp.read_text()).get('status')=='complete'
  if complete:assert json.loads(mp.read_text())['fingerprints']==spec['fingerprints']
  else:subprocess.run([sys.executable,str(Path(__file__).resolve()),'--fold',str(number)],cwd=ROOT,check=True)
  records.extend(json.loads((folder/'outer_metrics.json').read_text()))
 write_json(RUN/'fold_metrics.json',records);pd.DataFrame(records).to_csv(RUN/'fold_metrics.csv',index=False)
 summary=summarize(records);write_json(RUN/'summary.json',summary);pd.DataFrame(summary).to_csv(RUN/'summary.csv',index=False)
 write_json(RUN/'manifest.json',dict(status='complete',folds=5,outer_scores=len(records),final_test_scored=False,fingerprints=spec['fingerprints']))
 log('ALL TUNING FOLDS COMPLETE')

if __name__=='__main__':main()
