"""Frozen-model reserved evaluation with issue-time-only demand inputs."""
import json,hashlib
from pathlib import Path
import numpy as np
import pandas as pd
from data_pipeline import ForecastData
from quality_pipeline import QualityForecastData,past_only_fill,bad_prefix,runs,repeat_quarantine
from final_refit_core import ROOT,RUN as FIT_RUN,SOURCE_CACHE,REGISTRY,source_fingerprint
from tuning_core import ets_batch
RUN=ROOT/'runs/final_test_v1';OBS=ROOT/'reserved_fy2025_v1/observations.npz'
CUTOFF=pd.Timestamp('2024-05-01');END=pd.Timestamp('2025-05-01');NEVER=np.iinfo(np.int32).max

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def activation_times(raw,min_steps=96,lags=(96,672)):
    # Labels for a repeat run become known after its 96th matching reading.
    out=np.full(raw.shape,NEVER,dtype=np.int32)
    for lag in lags:
        a,b=raw[lag:],raw[:-lag];same=np.isfinite(a)&np.isfinite(b)&(np.abs(a)>.01)&(np.abs(b)>.01)&(a==b)
        for j in range(raw.shape[1]):
            for start,end in runs(same[:,j]):
                if end-start>=min_steps:
                    first=lag+start;last=lag+end;t=np.arange(first,last)
                    out[first:last,j]=np.minimum(out[first:last,j],np.maximum(t,first+min_steps-1))
    return out

class ReservedData:
    def __init__(self):
        with np.load(SOURCE_CACHE) as z:dev=z['demand_mw'];dt=z['timestamp_ticks'];self.names=z['stations'].tolist()
        with np.load(OBS) as z:
            assert z['station_names'].tolist()==self.names
            self.original=np.concatenate([dev,z['demand_mw']]);self.ticks=np.r_[dt,z['timestamp_ticks']]
        self.dates=pd.DatetimeIndex(pd.to_datetime(self.ticks*900,unit='s',origin='1899-12-30'));self.cut=len(dev);self.nstation=len(self.names)
        assert self.dates[self.cut]==CUTOFF and self.dates[-1]+pd.Timedelta(minutes=15)==END and np.all(np.diff(self.ticks)==1)
        with np.load(REGISTRY) as z:self.frozen_quarantine=z['quarantine'].copy()
        self.activation=activation_times(self.original)
        self.activation[:self.cut]=np.where(self.frozen_quarantine,0,NEVER)
        self.retrospective=self.activation!=NEVER
        with np.load(FIT_RUN/'training_references.npz') as z:
            assert z['station_names'].tolist()==self.names
            self.medians=z['station_medians'].copy();self.q90=z['high_threshold_mw'].copy()
        with np.load(FIT_RUN/'data_preparation.npz') as z:self.feature_names=z['feature_names'].tolist()
    def snapshot(self,origin):
        if not (self.cut-1<=origin<len(self.original)):raise ValueError('Issue time is outside the reserved evaluation')
        begin=max(0,origin+1-5380)
        return RollingHistory(self.original[begin:origin+1].copy(),self.activation[begin:origin+1]<=origin,
            self.dates[begin:origin+1],self.names,self.medians,self.feature_names,begin)
    def schedule(self,H):
        # Calendar-only daily schedule, cycling 5 hours per day, plus the saved endpoint demo.
        days=pd.date_range(CUTOFF,END-pd.Timedelta(days=1),freq='D')
        stamp=days+pd.to_timedelta((np.arange(len(days))*5+5)%24,unit='h')
        proposed=np.unique(np.r_[self.cut-1,self.dates.get_indexer(stamp)])
        assert len(proposed)==366 and np.all(proposed>=self.cut-1)
        return proposed[proposed+H<len(self.original)],len(proposed)
    def target_masks(self,origins,H):
        indices=origins[:,None]+np.arange(1,H+1)
        actual=self.original[indices,:].copy()
        observed=np.isfinite(actual).all(axis=1)
        quality=observed&~self.retrospective[indices,:].any(axis=1)
        assert indices.min()>=self.cut
        return actual,observed,quality

class RollingHistory(QualityForecastData):
    def __init__(self,original,quarantine,dates,names,medians,feature_names,global_begin=0):
        self.original_raw=original;self.quarantine=quarantine;self.raw=np.where(quarantine,np.nan,original)
        self.dates=dates;self.names=names;self.nstation=len(names);self.medians=np.asarray(medians).copy();self.feature_names=list(feature_names);self.global_begin=global_begin
        self.filled=past_only_fill(self.raw,quarantine);self.input_bad_prefix=bad_prefix(self.filled);self.target_bad_prefix=bad_prefix(self.raw)
        self.last_bad=np.maximum.accumulate(np.where(~np.isfinite(self.filled),np.arange(len(original))[:,None],-1),axis=0)
        cs=np.vstack([np.zeros((1,self.nstation)),np.cumsum(np.nan_to_num(self.filled),axis=0)]);e=np.arange(len(original))+1;self.means=[]
        for w in [4,96,672]:
            b=np.maximum(0,e-w);mean=(cs[e]-cs[b])/np.minimum(w,e)[:,None];mean[(self.input_bad_prefix[e]-self.input_bad_prefix[b])>0]=np.nan;self.means.append(mean)
        b=np.maximum(0,e-672);self.week_missing=(self.target_bad_prefix[e]-self.target_bad_prefix[b])/np.minimum(672,e)[:,None]
        extended=dates.append(pd.date_range(dates[-1]+pd.Timedelta(minutes=15),periods=672,freq='15min'))
        hour=(extended.hour.to_numpy()+extended.minute.to_numpy()/60)/24;week=extended.dayofweek.to_numpy()/7;year=(extended.dayofyear.to_numpy()-1)/365.2425
        self.calendar=np.column_stack([np.sin(2*np.pi*hour),np.cos(2*np.pi*hour),np.sin(2*np.pi*week),np.cos(2*np.pi*week),np.sin(2*np.pi*year),np.cos(2*np.pi*year),(extended.dayofweek.to_numpy()>=5).astype(float)]).astype(np.float32)
    def training(self,*a,**k):raise RuntimeError('Reserved evaluation cannot train models')
    def input_rows(self,H):
        origin=len(self.raw)-1;stations=np.arange(self.nstation);eligible=self.history_eligible(stations,np.full(self.nstation,origin));good=stations[eligible]
        s=np.repeat(good,H);o=np.full(len(s),origin);h=np.tile(np.arange(1,H+1),len(good))
        X=self.contexts(s,o,h) if len(s) else np.empty((0,len(self.feature_names)),dtype=np.float32)
        return eligible,s,o,h,X
    def predict(self,H,models=None,ets=None):
        eligible,s,o,h,X=self.input_rows(H);outputs={};shape=(H,self.nstation)
        for key,model in (models or {}).items():
            cube=np.full(shape,np.nan,dtype=np.float32)
            if len(s):cube[h-1,s]=model.predict(X)*self.medians[s]
            outputs[key]=cube
        if ets is not None:
            assert H==4;indices=np.flatnonzero(eligible);cube=np.full(shape,np.nan,dtype=np.float32)
            if len(indices):
                histories=[self.clean_history(int(j),len(self.raw)-1)[0] for j in indices]
                cube[:,indices]=ets_batch(histories,ets['config'],[ets['parameters'][int(j)] for j in indices],H).T
            outputs['primary']=cube
        for key,source in [('seasonal_daily',o+h-96*((h+95)//96)),('seasonal_weekly',o+h-672),('persistence',o)]:
            cube=np.full(shape,np.nan,dtype=np.float32)
            if len(s):cube[h-1,s]=self.filled[source,s]
            outputs[key]=cube
        return outputs,eligible

def evaluation_fingerprint():
    return dict(development=source_fingerprint(),observations_sha256=sha(OBS),evaluation_code_sha256=hashlib.sha256(b''.join((ROOT/n).read_bytes() for n in ['build_reserved_sources.py','reserved_test_core.py','run_reserved_test.py'])).hexdigest())
