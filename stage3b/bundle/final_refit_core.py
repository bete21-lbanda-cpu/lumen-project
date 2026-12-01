"""Development-only final refit and target-free endpoint forecast helpers."""
import os,json,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
for name in ['TEMP','TMP']:os.environ[name]=str(ROOT/'work_tmp')
os.environ['MPLCONFIGDIR']=str(ROOT/'work_tmp/matplotlib')
import numpy as np
import pandas as pd
from quality_pipeline import QualityForecastData,POLICY,SOURCE_CACHE,REGISTRY
from tuning_core import fingerprint as previous_fingerprint,ETS_GRID,make_tree,ets_batch,ets_reference
from peak_weighting_core import weights_for,code_fingerprint as peak_fingerprint
from station_peak_metrics import training_references
CUTOFF=pd.Timestamp('2024-05-01')
RUN=ROOT/'runs/final_refit_v1';TRAINING_ROWS=20000;SEED=42
TREE_CONFIG={'n_estimators':160,'max_depth':18,'min_samples_leaf':4,'max_features':.85}

def source_fingerprint():
 return dict(prior=peak_fingerprint(),refit_code_sha256=hashlib.sha256(b''.join((ROOT/n).read_bytes() for n in ['final_refit_core.py','run_final_refit.py','forecast_final.py'])).hexdigest())

class DevelopmentRefitData(QualityForecastData):
 def __init__(self):
  # Build the frozen causal features through the development endpoint using a valid
  # parent split, then replace only training-derived references with full-prefix fits.
  # QualityForecastData's carry-forward and rolling inputs do not depend on its split.
  super().__init__(str((CUTOFF-pd.Timedelta(days=1)).date()),str(CUTOFF.date()))
  assert self.dates[-1]+pd.Timedelta(minutes=15)==CUTOFF
  assert np.all(np.diff(self.ticks)==1)
  self.train_end=CUTOFF;self.train_stop=self.val_stop
  self.medians,self.high_threshold=training_references(self.raw,self.train_stop)
  grouped=pd.DataFrame(self.raw[:self.train_stop]).groupby(self.slots[:self.train_stop]).median().reindex(range(672))
  self.profile=np.where(np.isfinite(grouped),grouped,self.medians[None,:])
  self.development_only_refit=True
 def validation(self,*args,**kwargs):raise RuntimeError('Final refit has no validation targets; use frozen fold experiments')
 def issue_origins(self,*args,**kwargs):raise RuntimeError('Use the explicit development endpoint for demonstrations')

def final_estimator(H):return make_tree('extra_trees',1,H).set_params(n_jobs=1)

def training_examples(data,H):
 X,y,s,o,h=data.training(H,TRAINING_ROWS,SEED);target=data.raw[o+h,s]
 assert len(y)==19995 and np.all(o+H<data.train_stop) and np.isfinite(target).all()
 weights,details=weights_for(target,s,data.high_threshold,4)
 return X,y,s,o,h,target,weights,details

def endpoint_origin(data,issue_time=None):
 origin=len(data.raw)-1
 if issue_time is not None and pd.Timestamp(issue_time)!=data.dates[origin]:raise ValueError('This adapter forecasts only from the frozen development endpoint; historical validation uses fold models')
 assert data.dates[origin]<CUTOFF and data.dates[origin]+pd.Timedelta(minutes=15)==CUTOFF
 return origin

def endpoint_inputs(data,H,issue_time=None):
 if H not in [4,96,672]:raise ValueError('Supported horizons: 4, 96, 672 quarter-hour steps')
 origin=endpoint_origin(data,issue_time);stations=np.arange(data.nstation);eligible=data.history_eligible(stations,np.full(data.nstation,origin))
 good=stations[eligible];s=np.repeat(good,H);o=np.full(len(s),origin,dtype=int);h=np.tile(np.arange(1,H+1),len(good))
 X=data.contexts(s,o,h) if len(s) else np.empty((0,len(data.feature_names)),dtype=np.float32)
 dates=pd.date_range(data.dates[origin]+pd.Timedelta(minutes=15),periods=H,freq='15min')
 return dict(origin=origin,eligible=eligible,station=s,origin_rows=o,lead=h,X=X,dates=dates)

def forecast_tree(data,bundle,H,issue_time=None):
 assert bundle['station_names']==data.names and bundle['feature_names']==data.feature_names and bundle['horizon_steps']==H
 assert bundle['trained_before_exclusive']==str(CUTOFF.date())
 np.testing.assert_array_equal(bundle['station_scales'],data.medians)
 inputs=endpoint_inputs(data,H,issue_time);cube=np.full((H,data.nstation),np.nan,dtype=np.float32)
 if len(inputs['station']):cube[inputs['lead']-1,inputs['station']]=bundle['estimator'].predict(inputs['X'])*data.medians[inputs['station']]
 return cube,inputs

def forecast_ets(data,info,issue_time=None):
 assert info['station_names']==data.names and info['train_end_exclusive']==str(CUTOFF.date())
 inputs=endpoint_inputs(data,4,issue_time);indices=np.flatnonzero(inputs['eligible']);histories=[data.clean_history(int(j),inputs['origin'])[0] for j in indices]
 parameters=[info['parameters'][int(j)] for j in indices];cube=np.full((4,data.nstation),np.nan,dtype=np.float32)
 if len(indices):cube[:,indices]=ets_batch(histories,info['config'],parameters,4).T
 return cube,inputs

def history_status(data):
 origin=endpoint_origin(data);rows=[]
 for j,name in enumerate(data.names):
  start=origin-671;eligible=bool(data.history_eligible(np.array([j]),np.array([origin]))[0]);bad=~np.isfinite(data.filled[start:origin+1,j])
  rows.append(dict(station=name,issue_timestamp=str(data.dates[origin]),history_eligible=eligible,usable_history_steps=int((~bad).sum()),required_steps=672,
   current_trusted_observation=bool(np.isfinite(data.raw[origin,j])),unfilled_history_steps=int(bad.sum()),quarantined_history_steps=int(data.quarantine[start:origin+1,j].sum()),
   status='forecast available' if eligible else 'unavailable: measured current reading and one usable week of history required'))
 return rows
