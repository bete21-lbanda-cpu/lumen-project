"""Peak-focused sample weights and inner-only model selection; frozen inputs unchanged."""
import os,json,time,hashlib,warnings
from pathlib import Path
ROOT=Path(__file__).resolve().parent
for k in ['TEMP','TMP']:os.environ[k]=str(ROOT/'work_tmp')
os.environ['MPLCONFIGDIR']=str(ROOT/'work_tmp/matplotlib')
import numpy as np
import pandas as pd
import joblib
from tuning_core import QualityForecastData,Cohort,calendar_origins,make_tree,TREE_GRID,fingerprint,SEED
from station_peak_metrics import training_references,curve_metrics,average_metrics
from run_models import write_json
FAMILIES=['extra_trees','xgboost'];MULTIPLIERS=[1,2,4];GUARDRAIL=1.05
INNER_ROWS=8000;OUTER_ROWS=20000
RUN=ROOT/'runs/peak_weighting_v2';PRIOR=ROOT/'runs/tuning_v1'

def log(s):print(time.strftime('%H:%M:%S')+' '+s,flush=True)
def key(family,multiplier):return family+'_w'+str(multiplier)
def code_fingerprint():
 return dict(frozen=fingerprint(),peak_code_sha256=hashlib.sha256(b''.join((ROOT/n).read_bytes() for n in ['peak_weighting_core.py','run_peak_weighting.py','station_peak_metrics.py'])).hexdigest())

def weights_for(target_mw,station,threshold,multiplier):
 target=np.asarray(target_mw,dtype=float);s=np.asarray(station,dtype=int);q=np.asarray(threshold,dtype=float)
 if multiplier not in MULTIPLIERS or len(target)!=len(s) or not np.isfinite(target).all() or not np.isfinite(q).all():raise ValueError('Invalid weight inputs')
 high=target>=q[s];weight=np.where(high,float(multiplier),1.)
 details=[]
 for j in np.unique(s):
  mask=s==j;weight[mask]/=weight[mask].mean()
  details.append(dict(station_index=int(j),rows=int(mask.sum()),high_rows=int(high[mask].sum()),total_weight=float(weight[mask].sum()),minimum_weight=float(weight[mask].min()),maximum_weight=float(weight[mask].max())))
 assert np.isfinite(weight).all() and np.all(weight>0)
 return weight,details

def pick_inner(rows,reference_family=None):
 if not rows or any(r.get('stage')!='inner' for r in rows):raise ValueError('Only inner scores can select weights')
 controls=[r for r in rows if r['multiplier']==1 and (reference_family is None or r['family']==reference_family)]
 if not controls:raise ValueError('Unweighted reference required')
 reference=min(controls,key=lambda r:(r['mae_percent_reference'],r['family']))
 eligible=[r for r in rows if r['mae_percent_reference']<=reference['mae_percent_reference']*GUARDRAIL+1e-12 and r['peak_mae_percent_reference']<=reference['peak_mae_percent_reference']*GUARDRAIL+1e-12]
 assert eligible
 chosen=min(eligible,key=lambda r:(r['actual_peak_shortfall_mean_percent_reference'],r['multiplier'],r['family']))
 return dict(chosen=chosen,reference=reference,eligible_models=[r['model'] for r in eligible],guardrail_ratio=GUARDRAIL,
  objective='Minimum equal-station actual-peak-time mean shortfall divided by training median demand',outer_scores_used=False)

class PeakCohort(Cohort):
 def forecast(self,models,label):
  cubes={name:np.full(self.actual.shape,np.nan,dtype=np.float32) for name in models};bound=max(1,int(np.ceil(len(self.po)/256/4)))
  for n,(a,b,X,s) in enumerate(self.batches(curves=256),1):
   for name,model in models.items():
    estimate=(model.predict(X)*self.data.medians[s]).reshape(b-a,self.H)
    cubes[name][self.pi[a:b],:,self.ps[a:b]]=estimate
   if n%bound==0 or b==len(self.po):log(label+' predicted '+str(b)+'/'+str(len(self.po))+' eligible station curves')
  return cubes
 def measure(self,name,family,multiplier,pred,stage,fold,threshold):
  d=self.data;rows=[]
  np.testing.assert_array_equal(np.isfinite(pred),np.isfinite(self.actual))
  for j,station in enumerate(d.names):
   good=self.eligibility[:,j];a=self.actual[good,:,j];p=pred[good,:,j]
   m=curve_metrics(a,p,float(d.medians[j]),float(threshold[j]))
   rows.append(dict(fold=fold,stage=stage,horizon='next_day' if self.H==96 else 'next_week',model=name,family=family,multiplier=multiplier,station=station,
    possible_curves=len(self.origins),coverage_percent=float(100*good.mean()),**m))
  macro=average_metrics(rows)
  record=dict(fold=fold,stage=stage,horizon=rows[0]['horizon'],model=name,family=family,multiplier=multiplier,
   station_count=len(rows),issue_times=len(self.origins),eligible_curves=int(self.eligibility.sum()),possible_curves=int(self.eligibility.size),coverage_percent=float(100*self.eligibility.mean()),**macro)
  point,_=self.metric(name,family,pred)
  record.update(point_weighted_mae_mw=point['mae_mw'],point_weighted_rmse_mw=point['rmse_mw'])
  return record,rows

def training_pack(data,H,rows,stage,fold,folder):
 X,y,s,o,h=data.training(H,rows,SEED);target=data.raw[o+h,s]
 old=PRIOR/f'fold{fold:02d}'/f'{stage}_training_h{H}.npz'
 with np.load(old,allow_pickle=False) as z:
  for label,value in [('station',s),('origin',o),('lead',h)]:np.testing.assert_array_equal(z[label],value)
 assert np.all(o+H<data.train_stop) and data.eligible(s,o,H).all()
 np.savez_compressed(folder/f'{stage}_training_h{H}.npz',station=s,origin=o,lead=h,target_mw=target)
 scale,q90=training_references(data.raw,data.train_stop);np.testing.assert_array_equal(scale,data.medians)
 return X,y,s,target,q90

def peak_estimator(family,config,H):
 return make_tree(family,config,H).set_params(n_jobs=2 if family=='xgboost' else 1)

def fit_candidate(data,family,config,multiplier,H,X,y,s,target,q90,path):
 weights,details=weights_for(target,s,q90,multiplier)
 model=peak_estimator(family,config,H)
 start=time.perf_counter()
 with warnings.catch_warnings(record=True) as caught:
  warnings.simplefilter('always')
  model.fit(X,y) if multiplier==1 else model.fit(X,y,sample_weight=weights)
 if caught:raise RuntimeError('Fit warning: '+repr([str(w.message) for w in caught]))
 seconds=time.perf_counter()-start
 fit_threads=model.n_jobs;model.set_params(n_jobs=1)
 bundle=dict(estimator=model,feature_names=data.feature_names,station_names=data.names,station_scales=data.medians,high_threshold_mw=q90,
  family=family,candidate=config,fit_threads=fit_threads,prediction_threads=1,tree_config=TREE_GRID[family][config],high_demand_multiplier=multiplier,station_weight_normalization=True,
  train_end_exclusive=str(data.train_end.date()),horizon_steps=H,fit_seconds=seconds,training_rows=len(y),weight_details=details,code_fingerprint=code_fingerprint())
 joblib.dump(bundle,path,compress=3)
 ix=np.unique(np.rint(np.linspace(0,len(X)-1,101)).astype(int));small=X[ix]
 np.savez_compressed(path.with_name(path.stem+'_probe.npz'),X=small,prediction=model.predict(small))
 return model,bundle

def aggregate(records):
 result=[]
 for h,name in sorted({(r['horizon'],r['model']) for r in records}):
  rows=sorted([r for r in records if r['horizon']==h and r['model']==name],key=lambda r:r['fold']);assert [r['fold'] for r in rows]==list(range(1,6))
  metrics=average_metrics(rows)
  result.append(dict(horizon=h,model=name,folds=5,aggregation='Equal station means in each fold, then equal fold means',
   point_weighted_mae_mw=float(np.mean([r['point_weighted_mae_mw'] for r in rows])),point_weighted_rmse_mw=float(np.mean([r['point_weighted_rmse_mw'] for r in rows])),
   coverage_percent=float(100*sum(r['eligible_curves'] for r in rows)/sum(r['possible_curves'] for r in rows)),
   eligible_curves=sum(r['eligible_curves'] for r in rows),possible_curves=sum(r['possible_curves'] for r in rows),
   fold_mae_percent_reference=[r['mae_percent_reference'] for r in rows],fold_peak_shortfall_percent_reference=[r['actual_peak_shortfall_mean_percent_reference'] for r in rows],**metrics))
 return result
