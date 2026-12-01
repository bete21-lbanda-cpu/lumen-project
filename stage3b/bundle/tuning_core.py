"""Bounded time-ordered tuning. Frozen quality_v3 helpers are imported, never edited."""
import os, json, hashlib, time, warnings
from pathlib import Path
ROOT=Path(__file__).resolve().parent
for key in ['TEMP','TMP']: os.environ[key]=str(ROOT/'work_tmp')
os.environ['MPLCONFIGDIR']=str(ROOT/'work_tmp'/'matplotlib')
import numpy as np
import pandas as pd
from quality_pipeline import QualityForecastData, SOURCE_CACHE, REGISTRY, POLICY, HORIZONS
from run_quality_models import quality_score, ets_forecasts_batch, source_hash as frozen_hash
from run_models import write_json

TREE_GRID={
 'extra_trees':[
  dict(n_estimators=60,max_depth=12,min_samples_leaf=8,max_features=.85),
  dict(n_estimators=160,max_depth=18,min_samples_leaf=4,max_features=.85),
  dict(n_estimators=160,max_depth=None,min_samples_leaf=8,max_features=1.0)],
 'random_forest':[
  dict(n_estimators=60,max_depth=12,min_samples_leaf=8,max_features=.85),
  dict(n_estimators=160,max_depth=18,min_samples_leaf=4,max_features=.85),
  dict(n_estimators=160,max_depth=None,min_samples_leaf=8,max_features=1.0)],
 'xgboost':[
  dict(n_estimators=200,max_depth=4,learning_rate=.05,reg_lambda=2),
  dict(n_estimators=300,max_depth=5,learning_rate=.04,reg_lambda=4),
  dict(n_estimators=350,max_depth=3,learning_rate=.05,reg_lambda=2)]}
ETS_GRID=[dict(period=p,damped=d) for p in [96,672] for d in [False,True]]
INNER_ROWS=8000
OUTER_ROWS=20000
SEED=42

def fingerprint():
 return {'new_source_sha256':hashlib.sha256(b''.join((ROOT/n).read_bytes() for n in ['tuning_core.py','run_tuning.py'])).hexdigest(),
  'frozen_source_sha256':frozen_hash(),
  'source_cache_sha256':hashlib.sha256(SOURCE_CACHE.read_bytes()).hexdigest(),
  'registry_sha256':hashlib.sha256(REGISTRY.read_bytes()).hexdigest()}

def make_tree(family,index,H):
 from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor
 config=TREE_GRID[family][index]
 if family=='xgboost':
  from xgboost import XGBRegressor
  return XGBRegressor(**config,subsample=.85,colsample_bytree=.85,objective='reg:squarederror',tree_method='hist',n_jobs=2,random_state=SEED+H)
 cls=ExtraTreesRegressor if family=='extra_trees' else RandomForestRegressor
 return cls(**config,n_jobs=2,random_state=SEED+H)

def calendar_origins(data,inner=False):
 # Calendar fixed before any error is calculated. All horizons use the same times.
 days=pd.date_range(data.train_end,data.validation_end-pd.Timedelta(days=8),freq='D')
 offset=(data.train_end.year*12+data.train_end.month)%24
 dates=days+pd.to_timedelta((np.arange(len(days))*5+offset)%24,unit='h')
 origins=data.dates.get_indexer(dates)
 origins=origins[(origins>=data.train_stop)&(origins+672<data.val_stop)]
 if inner:
  origins=origins[np.rint(np.linspace(0,len(origins)-1,18)).astype(int)]
 else:
  origins=np.unique(np.r_[origins,data.issue_origins(36)])
 assert len(np.unique(origins))==len(origins)
 assert np.all(origins>=data.train_stop) and np.all(origins+672<data.val_stop)
 return origins

class Cohort:
 def __init__(self,data,origins,H):
  self.data=data;self.origins=np.asarray(origins);self.H=H
  po=np.repeat(origins,data.nstation);ps=np.tile(np.arange(data.nstation),len(origins))
  good=data.eligible(ps,po,H)
  self.eligibility=good.reshape(len(origins),data.nstation)
  self.po=po[good];self.ps=ps[good]
  self.pi=np.repeat(np.arange(len(origins)),data.nstation)[good]
  actual=data.original_raw[origins[:,None]+np.arange(1,H+1)[None,:],:]
  self.actual=np.where(self.eligibility[:,None,:],actual,np.nan)
  assert len(self.po)>0 and np.isfinite(self.actual).sum()==len(self.po)*H
 def batches(self,curves=64):
  for start in range(0,len(self.po),curves):
   end=min(start+curves,len(self.po));s=np.repeat(self.ps[start:end],self.H)
   o=np.repeat(self.po[start:end],self.H);h=np.tile(np.arange(1,self.H+1),end-start)
   X=self.data.contexts(s,o,h)
   yield start,end,X,s
 def predict_trees(self,models):
  cubes={key:np.full(self.actual.shape,np.nan,dtype=np.float32) for key in models}
  for a,b,X,s in self.batches():
   for key,model in models.items():
    values=(model.predict(X)*self.data.medians[s]).reshape(b-a,self.H)
    cubes[key][self.pi[a:b],:,self.ps[a:b]]=values
  return cubes
 def metric(self,key,family,cube,fit_seconds=0):
  return quality_score(key,family,next(k for k,v in HORIZONS.items() if v==self.H),cube,self.actual,self.origins,self.data.names,fit_seconds,0)
 def save(self,path,cubes):
  np.savez_compressed(path,actual=self.actual,eligible_curves=self.eligibility,
   forecast_origins=np.array([str(d) for d in self.data.dates[self.origins]]),
   station_names=np.array(self.data.names),**cubes)

def choose(rows):
 # Stable deterministic tie break. No outer metrics accepted by this function.
 if not rows or any(r.get('stage')!='inner' for r in rows):raise ValueError('Settings must use inner validation scores only')
 return min(rows,key=lambda r:(r['mae_mw'],r['family'],r['candidate']))

def ets_reference(history,config,parameters,H):
 from statsmodels.tsa.holtwinters import ExponentialSmoothing
 p=config['period'];kw=dict(trend='add',damped_trend=config['damped'],seasonal='add',seasonal_periods=p)
 if len(history)>=2*p:kw['initialization_method']='heuristic'
 else:
  level=float(np.mean(history[:p]));kw.update(initialization_method='known',initial_level=level,initial_trend=0,initial_seasonal=history[:p]-level)
 return np.asarray(ExponentialSmoothing(history,**kw).fit(optimized=False,**parameters).forecast(H),dtype=np.float32)

def ets_batch(histories,config,parameters,H):
 if not config['damped']:return ets_forecasts_batch(histories,config['period'],parameters,H)
 from statsmodels.tsa.holtwinters import ExponentialSmoothing
 p=config['period'];n=len(histories)
 if not n:return np.empty((0,H),dtype=np.float32)
 lengths=np.array([len(h) for h in histories]);maximum=int(lengths.max())
 y=np.zeros((n,maximum));level=np.empty(n);trend=np.empty(n);season=np.empty((n,p));prior=np.empty(n)
 for j,history in enumerate(histories):
  if len(history)<p or not np.isfinite(history).all():raise ValueError('Incomplete seasonal input cycle')
  y[j,:len(history)]=history
  if len(history)>=2*p:
   m=ExponentialSmoothing(history,trend='add',damped_trend=True,seasonal='add',seasonal_periods=p,initialization_method='heuristic')
   level[j],trend[j],season[j]=m.initial_values()
  else:level[j]=np.mean(history[:p]);trend[j]=0;season[j]=history[:p]-level[j]
 alpha=np.array([v['smoothing_level'] for v in parameters]);beta=np.array([v['smoothing_trend'] for v in parameters]);gamma=np.array([v['smoothing_seasonal'] for v in parameters]);phi=np.array([v['damping_trend'] for v in parameters])
 for t in range(maximum):
  active=t<lengths;old_l=level;old_b=trend;old_s=season[:,t%p].copy();last=t==lengths-1;prior[last]=old_s[last]
  base=old_l+phi*old_b
  new_l=alpha*y[:,t]-alpha*old_s+(1-alpha)*base
  new_b=beta*(new_l-old_l)+(1-beta)*phi*old_b
  new_s=gamma*y[:,t]-gamma*base+(1-gamma)*old_s
  level=np.where(active,new_l,old_l);trend=np.where(active,new_b,old_b);season[active,t%p]=new_s[active]
 season[np.arange(n),(lengths-1)%p]=prior
 damped_sum=np.cumsum(phi[:,None]**np.arange(1,H+1)[None,:],axis=1)
 phase=(lengths[:,None]+np.arange(H)[None,:])%p
 return (level[:,None]+trend[:,None]*damped_sum+season[np.arange(n)[:,None],phase]).astype(np.float32)

def fit_ets_config(data,config,path):
 from statsmodels.tsa.holtwinters import ExponentialSmoothing
 params=[];provenance=[];begun=time.perf_counter()
 for j,name in enumerate(data.names):
  end=data.ets_training_end(j);hist,start=data.clean_history(j,end);attempts=[]
  for method,budget in [('L-BFGS-B',500),('Powell',2000)]:
   with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter('always')
    fit=ExponentialSmoothing(hist,trend='add',damped_trend=config['damped'],seasonal='add',seasonal_periods=config['period'],initialization_method='heuristic').fit(optimized=True,use_brute=False,method=method,minimize_kwargs={'options':{'maxiter':budget}})
   messages=[str(w.message) for w in caught];ok=bool(fit.mle_retvals.get('success',False)) and not messages
   attempts.append(dict(method=method,maxiter=budget,success=ok,warnings=messages))
   if ok:break
  if not ok:raise RuntimeError('ETS convergence failed: '+name+' '+str(config))
  keys=['smoothing_level','smoothing_trend','smoothing_seasonal']+(['damping_trend'] if config['damped'] else [])
  params.append({k:float(fit.params[k]) for k in keys})
  provenance.append(dict(station=name,first_timestamp=str(data.dates[start]),last_timestamp=str(data.dates[end]),end_index=end,attempts=attempts))
  assert end<data.train_stop
 info=dict(config=config,parameters=params,fit_history=provenance,station_names=data.names,fit_seconds=time.perf_counter()-begun,train_end_exclusive=str(data.train_end.date()))
 write_json(path,info);return info

def predict_ets_cohort(cohort,info):
 data=cohort.data;cube=np.full(cohort.actual.shape,np.nan,dtype=np.float32);checks=[]
 for a in range(0,len(cohort.po),128):
  b=min(a+128,len(cohort.po));histories=[data.clean_history(int(s),int(o))[0] for s,o in zip(cohort.ps[a:b],cohort.po[a:b])]
  params=[info['parameters'][int(s)] for s in cohort.ps[a:b]]
  pred=ets_batch(histories,info['config'],params,cohort.H)
  cube[cohort.pi[a:b],:,cohort.ps[a:b]]=pred
  if a==0:
   for k in [0,len(histories)-1]:
    ref=ets_reference(histories[k],info['config'],params[k],cohort.H)
    np.testing.assert_allclose(pred[k],ref,rtol=2e-6,atol=2e-5)
    checks.append(dict(station=int(cohort.ps[a+k]),origin=int(cohort.po[a+k]),maximum_absolute_difference=float(np.max(np.abs(pred[k]-ref)))))
 return cube,checks

def training(data,H,nrows,path):
 X,y,s,o,h=data.training(H,nrows,SEED)
 np.savez_compressed(path,station=s,origin=o,lead=h)
 assert np.all(o+H<data.train_stop)
 return X,y

def save_tree(model,data,H,path,family,candidate):
 import joblib
 joblib.dump(dict(estimator=model,station_names=data.names,station_scales=data.medians,feature_names=data.feature_names,horizon_steps=H,
  train_end_exclusive=str(data.train_end.date()),family=family,candidate=candidate,config=TREE_GRID[family][candidate],quality_policy=POLICY),path,compress=3)

def summarize(records):
 result=[]
 for horizon,key in sorted({(r['horizon'],r['model']) for r in records}):
  rows=sorted([r for r in records if r['horizon']==horizon and r['model']==key],key=lambda r:r['fold'])
  assert len(rows)==5 and [r['fold'] for r in rows]==[1,2,3,4,5]
  a=np.array([r['mae_mw'] for r in rows]);b=np.array([r['rmse_mw'] for r in rows]);n=np.array([r['points'] for r in rows])
  result.append(dict(horizon=horizon,model=key,mean_fold_mae_mw=float(a.mean()),sd_fold_mae_mw=float(a.std(ddof=1)),
   mean_fold_rmse_mw=float(b.mean()),pooled_mae_mw=float(np.average(a,weights=n)),pooled_rmse_mw=float(np.sqrt(np.average(b*b,weights=n))),
   coverage_percent=float(100*n.sum()/sum(r['possible_points'] for r in rows)),eligible_station_curves=sum(r['eligible_station_curves'] for r in rows),
   possible_station_curves=sum(r['possible_station_curves'] for r in rows),fold_mae_mw=a.tolist()))
 return result
