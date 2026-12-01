"""Reproducible 31-station forecasting experiment. See AGENTS.md."""
import argparse
import ctypes
import hashlib
import importlib.metadata as md
import json
import os
import platform
import shutil
import sys
import time
from pathlib import Path

os.environ['OMP_NUM_THREADS'] = '2'
os.environ['MKL_NUM_THREADS'] = '2'
os.environ['OPENBLAS_NUM_THREADS'] = '2'
import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent
H = 672
NAMES = ('extra_trees', 'random_forest', 'xgboost', 'lstm', 'transformer')
BASE = ('persistence', 'daily_naive', 'weekly_naive')
FOLDS = ('2023-06-30 23:45', '2023-09-30 23:45', '2023-12-31 23:45', '2024-03-31 23:45')
HORIZONS = (4, 96, 672)
LAGS = (0, 1, 2, 4, 8, 16, 24, 48, 96, 192, 672)
WINDOWS = (4, 16, 96, 672)
SEED = 41031
EPS = 1e-6
CFG = {
    'extra_trees': [dict(n_estimators=32,max_depth=13,min_samples_split=4,min_samples_leaf=5,max_features=.8),dict(n_estimators=48,max_depth=17,min_samples_split=8,min_samples_leaf=8,max_features=1.)],
    'random_forest': [dict(n_estimators=24,max_depth=12,min_samples_leaf=6,max_features=.7,bootstrap=True),dict(n_estimators=32,max_depth=15,min_samples_leaf=9,max_features=.85,bootstrap=False)],
    'xgboost': [dict(n_estimators=180,max_depth=5,learning_rate=.09,subsample=.85,colsample_bytree=.85,reg_alpha=.05,reg_lambda=2),dict(n_estimators=240,max_depth=7,learning_rate=.065,subsample=.9,colsample_bytree=.75,reg_alpha=.15,reg_lambda=4)],
    'lstm': [dict(context=96,width=24,layers=1,dropout=.1,lr=.002,batch=96,epochs=8),dict(context=672,width=32,layers=2,dropout=.15,lr=.0015,batch=96,epochs=8)],
    'transformer': [dict(context=96,width=24,layers=1,dropout=.1,lr=.002,batch=96,epochs=8),dict(context=672,width=32,layers=2,dropout=.15,lr=.0015,batch=96,epochs=8)],
}
TREE_FEATURES = (
    [f'lag_{k}' for k in LAGS] + [f'lag_{k}_available' for k in LAGS]
    + [f'rolling_{w}_{name}' for w in WINDOWS for name in ('mean','std','min','max','fraction')]
    + ['change_15min','change_60min','change_15min_available','change_60min_available']
    + [f'current_{k}' for k in ('hour_sin','hour_cos','weekday_sin','weekday_cos','month_sin','month_cos','year_sin','year_cos','weekend','quarter')]
    + [f'future_calendar_{i}' for i in range(10)]
    + ['lead_fraction','lead_log_fraction','aligned_daily','aligned_weekly','daily_available','weekly_available']
    + [f'station_one_hot_{i}' for i in range(31)]
)

def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp = path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False, default=str),encoding='utf-8')
    tmp.replace(path)

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()

def source_paths(test=False):
    paths = [SOURCE/'canonical_data_v3/prepared_data_cache.npz', SOURCE/'quality_policy_v3/quality_registry.npz']
    if test:
        paths.append(SOURCE/'reserved_fy2025_v1/observations.npz')
    return paths

def read(test=False):
    paths = source_paths(test)
    with np.load(paths[0],allow_pickle=False) as z:
        raw, ticks, names = z['demand_mw'],z['timestamp_ticks'],z['stations'].tolist()
    with np.load(paths[1],allow_pickle=False) as z:
        if z['station_names'].tolist()!=names or z['quarantine'].shape!=raw.shape:
            raise ValueError('Development quality registry and observations differ')
        q=z['quarantine']
    if raw.shape!=(175391,31) or len(set(names))!=31:
        raise ValueError('Canonical development dimensions or station identity changed')
    cut=len(raw)
    fit=np.where(q,np.nan,raw)
    if test:
        with np.load(paths[2],allow_pickle=False) as z:
            other=z['station_names'].tolist()
            if set(other)!=set(names) or len(other)!=len(names):
                raise ValueError('FY2025 station identities differ')
            observed=z['demand_mw'][:,[other.index(name) for name in names]]
            if observed.shape!=(35040,31):
                raise ValueError('FY2025 canonical dimensions changed')
            ticks=np.r_[ticks,z['timestamp_ticks']]
        raw=np.vstack([raw,observed])
        fit=np.vstack([fit,observed])
    dates=pd.DatetimeIndex(pd.to_datetime(ticks*900,unit='s',origin='1899-12-30'))
    if not (np.all(np.diff(ticks)==1) and dates[0]==pd.Timestamp('2019-05-01 00:15') and dates[cut-1]==pd.Timestamp('2024-04-30 23:45')):
        raise ValueError('Canonical time grid changed')
    if test and dates[-1]!=pd.Timestamp('2025-04-30 23:45'):
        raise ValueError('FY2025 endpoint changed')
    return raw,fit,dates,names,cut

def calendar(dates):
    phases=[(dates.hour+dates.minute/60)/24,dates.dayofweek/7,(dates.month-1)/12,(dates.dayofyear-1)/365.2425]
    return np.column_stack([v for phase in phases for v in (np.sin(2*np.pi*phase),np.cos(2*np.pi*phase))]
                           +[dates.dayofweek>=5,dates.minute/45]).astype('float32')

def hardware():
    info={'cpu':platform.processor(),'logical_cpus':os.cpu_count(),'worker_threads':2,
          'free_storage_bytes':shutil.disk_usage(ROOT).free,'python':sys.version,'platform':platform.platform()}
    if sys.platform=='win32':
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
            info['cpu']=winreg.QueryValueEx(key,'ProcessorNameString')[0]
        mem=(ctypes.c_ulonglong*8)()
        mem[0]=ctypes.sizeof(mem)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
            info.update(total_ram_bytes=mem[1],available_ram_bytes=mem[2])
        info['physical_cores']=os.cpu_count()//2 if 'i7-8665U' in info['cpu'] else None
        info['display_devices']=[]
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}') as root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    item=winreg.OpenKey(root,winreg.EnumKey(root,i))
                except OSError:
                    continue
                with item as key:
                    record={}
                    for name in ('DriverDesc','HardwareInformation.qwMemorySize'):
                        try:
                            record[name]=winreg.QueryValueEx(key,name)[0]
                        except OSError:
                            pass
                    if record:
                        info['display_devices'].append(record)
    info['versions']={}
    for name in ('numpy','pandas','scipy','scikit-learn','joblib','xgboost','torch','matplotlib'):
        try:
            info['versions'][name]=md.version(name)
        except md.PackageNotFoundError:
            info['versions'][name]=None
    try:
        import torch
        info['cuda_available']=torch.cuda.is_available()
        if info['cuda_available']:
            props=torch.cuda.get_device_properties(0)
            info.update(cuda_gpu=props.name,cuda_memory_bytes=props.total_memory)
    except ImportError:
        info['cuda_available']=None
    return info

def audit(test):
    raw,fit,dates,names,cut=read(test)
    out=ROOT/'results/data_quality'
    out.mkdir(parents=True,exist_ok=True)
    paths=source_paths(test)+sorted((SOURCE/'source_reference').glob('Ausgrid_FY20*_original.zip'))
    if not test:
        paths=[p for p in paths if 'FY2025' not in p.name]
    cohorts=[('development',0,cut)] + ([('FY2025',cut,len(raw))] if test else [])
    summaries={}
    for stage,a,b in cohorts:
        rows=[]
        block=raw[a:b]
        for j,name in enumerate(names):
            valid=np.isfinite(block[:,j])
            edge=np.flatnonzero(np.diff(np.r_[False,~valid,False]))
            sizes=edge[1::2]-edge[::2]
            observed=block[valid,j]
            rows.append(dict(station=name,observed=int(valid.sum()),missing=int((~valid).sum()),
                             negative=int((observed<0).sum()),longest_gap_steps=int(max(sizes,default=0)),
                             leading_gap_steps=int(np.argmax(valid)) if valid.any() else len(valid),
                             median_mw=np.median(observed) if len(observed) else np.nan,
                             q05_mw=np.quantile(observed,.05) if len(observed) else np.nan,
                             q95_mw=np.quantile(observed,.95) if len(observed) else np.nan))
        pd.DataFrame(rows).to_csv(out/f'{stage}_stations.csv',index=False)
        profiles=pd.DataFrame(block,index=dates[a:b],columns=names)
        for label,group in [('daily',profiles.index.hour*4+profiles.index.minute//15),('weekly',profiles.index.dayofweek*96+profiles.index.hour*4+profiles.index.minute//15),('monthly',profiles.index.month)]:
            profiles.groupby(group).mean().to_csv(out/f'{stage}_{label}_profiles.csv')
        summaries[stage]=dict(start=str(dates[a]),end=str(dates[b-1]),shape=list(block.shape),
                              missing=sum(x['missing'] for x in rows),negative=sum(x['negative'] for x in rows),
                              duplicate_timestamps=0,missing_timestamps=0)
    save(out/('audit_with_test.json' if test else 'audit.json'),dict(periods=summaries,
         units='MW',timestamps='timezone-naive Excel serial quarter-hour ticks',stations=names,
         quarantined_development_cells=int((np.isfinite(raw[:cut])&~np.isfinite(fit[:cut])).sum()),
         sha256={str(p.relative_to(SOURCE)):digest(p) for p in paths},hardware=hardware()))
    save(ROOT/'configs/experiment.json',dict(seed=SEED,candidates=CFG,origins=FOLDS,horizons=HORIZONS,
         mape_min_positive_mw=EPS,tree_features=TREE_FEATURES,history='672 prior steps plus issue reading; no demand gap filling',
         strategy='global lead-conditioned trees and direct neural paths; one path per station and issue',
         inner_validation='last 35 days of fold, disjoint target windows; max 600 sampled origins/stations',
         test_schedule='Existing reserved_test_core schedule, with horizon-specific endpoint trimming'))
    print(summaries,flush=True)

def station_scale(raw):
    median=np.nanmedian(np.abs(raw),axis=0)
    return np.where(np.isfinite(median)&(median>EPS),median,1.).astype('float32')

class Features:
    """Bounded history features. Missing entries use zero plus explicit masks."""
    def __init__(self,raw,dates,scale):
        self.raw=np.asarray(raw,dtype=np.float32)
        self.scale=np.asarray(scale,dtype=np.float32)
        self.values=(self.raw/self.scale).astype('float32')
        self.good=np.isfinite(self.values)
        self.values=np.where(self.good,self.values,0)
        self.cal=calendar(dates.append(pd.date_range(dates[-1]+pd.Timedelta(minutes=15),periods=H,freq='15min')))
        self.dates=dates
        self.station=np.eye(self.raw.shape[1],dtype='float32')
        self.rolling={}
        for w in WINDOWS:
            roll=pd.DataFrame(self.raw/self.scale).rolling(w,min_periods=1)
            self.rolling[w]=[np.nan_to_num(getattr(roll,op)().to_numpy(dtype='float32'),nan=0)
                             for op in ('mean','std','min','max')]+[roll.count().to_numpy(dtype='float32')/w]
        self.eligible=self.rolling[672][-1]>=.25
        self.eligible[:H]=False

    def tree(self,o,s,lead):
        t=o+lead
        lag=o[:,None]-np.asarray(LAGS)
        d=t-96*((lead+95)//96)
        w=t-H
        l=self.values[lag,s[:,None]]
        m=self.good[lag,s[:,None]]
        changes=self.values[o,s,None]-self.values[o[:,None]-np.array([1,4]),s[:,None]]
        change_mask=self.good[o,s,None]&self.good[o[:,None]-np.array([1,4]),s[:,None]]
        return np.column_stack([l,m,*[a[o,s] for r in self.rolling.values() for a in r],
                                changes*change_mask,change_mask,self.cal[o],self.cal[t],lead/H,
                                np.log1p(lead)/np.log1p(H),self.values[d,s],self.values[w,s],
                                self.good[d,s],self.good[w,s],self.station[s]]).astype('float32')

    def neural(self,o,s,context):
        history=o[:,None]+np.arange(-context+1,1)
        v=self.values[history,s[:,None]].reshape(len(o),-1,8)
        m=self.good[history,s[:,None]].reshape(len(o),-1,8)
        hist=np.concatenate([v,m,self.cal[history[:,7::8],:4]],axis=2)
        target=o[:,None]+np.arange(1,H+1)
        daily=o[:,None]-95+np.arange(H)%96
        weekly=target-H
        week_available=self.good[weekly,s[:,None]]
        day_available=self.good[daily,s[:,None]]
        week=self.values[weekly,s[:,None]]
        day=self.values[daily,s[:,None]]
        template=np.where(week_available,week,np.where(day_available,day,self.rolling[96][0][o,s,None]))
        return hist.astype('float32'),self.cal[target],template.astype('float32')

def training_pairs(features,start,end,count,stations,rng):
    first=max(H,start)
    last=end-H
    if last<first:
        raise ValueError('Insufficient training period for full paths')
    o,s=np.nonzero(features.eligible[first:last+1][:,stations])
    if not len(o):
        raise ValueError('No eligible station histories')
    choose=rng.choice(len(o),min(count,len(o)),replace=False)
    return o[choose]+first,np.asarray(stations)[s[choose]]

def tree_rows(features,o,s,seed):
    rng=np.random.default_rng(seed)
    lead=np.column_stack([np.tile(np.arange(1,5),(len(o),1)),rng.integers(5,97,(len(o),4)),
                          rng.integers(97,673,(len(o),8))]).ravel()
    o=np.repeat(o,16)
    s=np.repeat(s,16)
    good=features.good[o+lead,s]
    return features.tree(o[good],s[good],lead[good]),features.values[o[good]+lead[good],s[good]]

def actual_paths(raw,origins):
    t=origins[:,None]+np.arange(1,H+1)
    valid=t<len(raw)
    return np.where(valid[:,:,None],raw[np.minimum(t,len(raw)-1)],np.nan).astype('float32')

def references(f,origins):
    o=origins[:,None]
    lead=np.arange(1,H+1)[None,:]
    return [np.broadcast_to(f.raw[o],(len(o),H,f.raw.shape[1])),
            f.raw[o+lead-96*((lead+95)//96)],f.raw[o+lead-H]]

def schedule(dates,cut):
    days=pd.date_range(dates[cut],dates[-1].normalize(),freq='D')
    rotating=days+pd.to_timedelta((np.arange(len(days))*5+5)%24,unit='h')
    origins=np.r_[cut-1,dates.get_indexer(rotating)]
    if len(origins)!=366 or np.any(origins<cut-1):
        raise ValueError('Reserved origin schedule mismatch')
    return origins

