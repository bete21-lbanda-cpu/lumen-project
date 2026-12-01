"""Canonical data and fixed schedules for the statistical experiment."""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
from pathlib import Path
import hashlib
import json
import time
import importlib.metadata as md
import platform
import shutil
import sys
import ctypes
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
PARENT=ROOT.parent
AI=PARENT/'LUMEN_AI_Forecasting'
DEV=PARENT/'canonical_data_v3/prepared_data_cache.npz'
TEST=PARENT/'reserved_fy2025_v1/observations.npz'
QA=PARENT/'quality_policy_v3/quality_registry.npz'
H=672
HS=(4,96,672)
FAMILIES=('ets','arima','sarima','sarimax','prophet')
AI_FAMILIES=('extra_trees','random_forest','xgboost','lstm','transformer')
BASE=('persistence','daily_naive','weekly_naive')
FOLDS=('2023-06-30 23:45','2023-09-30 23:45','2023-12-31 23:45','2024-03-31 23:45')
EPS=1e-6
SEED=151
MIN_OBS={'ets':2688,'arima':2688,'sarima':5376,'sarimax':5376,'prophet':2688}
GRID={'ets':[{'damped':True},{'damped':False}],
      'arima':[{'order':[2,0,0]},{'order':[1,1,0]}],
      'sarima':[{'p':1,'season':96},{'p':0,'season':96}],
      'sarimax':[{'p':1,'season':96,'daily_harmonics':2,'weekly_harmonics':2},
                 {'p':1,'season':96,'daily_harmonics':4,'weekly_harmonics':3}],
      'prophet':[{'changepoint_prior_scale':.03,'seasonality_prior_scale':4.0},
                 {'changepoint_prior_scale':.10,'seasonality_prior_scale':10.0}]}

def js(path,value):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(value,indent=2,allow_nan=False,default=str),encoding='utf8')
    temp.replace(path)

def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def exact(x,y,name):
    if not np.array_equal(x,y,equal_nan=x.dtype.kind in 'fc'):
        raise ValueError('Canonical alignment failed: '+name)

def dates_for(ticks):
    return pd.DatetimeIndex(pd.to_datetime(ticks*900,unit='s',origin='1899-12-30'))

def read_dev():
    with np.load(DEV,allow_pickle=False) as d, np.load(QA,allow_pickle=False) as q:
        raw=d['demand_mw']; ticks=d['timestamp_ticks']; names=d['stations']
        exact(names,q['station_names'],'station quality identifiers')
        quarantine=q['quarantine']
        metadata=json.loads(str(d['source_metadata_json']))
    dates=dates_for(ticks)
    if raw.shape!=(175391,31) or quarantine.shape!=raw.shape or len(set(names))!=31 or not np.all(np.diff(ticks)==1):
        raise ValueError('Canonical development dimensions or cadence changed')
    if (str(dates[0]),str(dates[-1]))!=('2019-05-01 00:15:00','2024-04-30 23:45:00'):
        raise ValueError('Development endpoints changed')
    return raw,np.where(quarantine,np.nan,raw),ticks,dates,names,metadata

def read_test(names, dev_ticks):
    with np.load(TEST,allow_pickle=False) as d:
        original=d['station_names']
        if len(original)!=31 or set(original)!=set(names):
            raise ValueError('Test station set mismatch')
        idx=[original.tolist().index(s) for s in names]
        ticks=d['timestamp_ticks']; raw=d['demand_mw'][:,idx]
    dates=dates_for(ticks)
    if raw.shape!=(35040,31) or ticks[0]!=dev_ticks[-1]+1 or not np.all(np.diff(ticks)==1):
        raise ValueError('Canonical test dimensions, boundary or grid changed')
    if (str(dates[0]),str(dates[-1]))!=('2024-05-01 00:00:00','2025-04-30 23:45:00'):
        raise ValueError('FY2025 endpoints changed')
    return raw,ticks

def audit_array(raw,ticks,names,period):
    rows=[]
    for j,name in enumerate(names):
        col=raw[:,j]
        valid=np.isfinite(col)
        edges=np.flatnonzero(np.diff(np.r_[False,~valid,False]))
        gaps=edges[1::2]-edges[::2]
        a=col[valid]
        rows.append(dict(station=name,observed=int(valid.sum()),missing=int((~valid).sum()),
                         negative=int((a<0).sum()),leading_missing_steps=int(np.argmax(valid)) if valid.any() else len(col),
                         longest_missing_steps=int(max(gaps,default=0)),
                         q05=np.quantile(a,.05) if len(a) else np.nan,
                         median=np.median(a) if len(a) else np.nan,q95=np.quantile(a,.95) if len(a) else np.nan))
    pd.DataFrame(rows).to_csv(ROOT/'results/data_quality'/f'{period}_stations.csv',index=False)
    ix=dates_for(ticks)
    return dict(rows=len(raw),stations=len(names),start=str(ix[0]),end=str(ix[-1]),
                missing=sum(r['missing'] for r in rows),negative=sum(r['negative'] for r in rows),
                missing_timestamps=int(np.maximum(np.diff(ticks)-1,0).sum()),duplicate_timestamps=int((np.diff(ticks)==0).sum()))

def peak_ram():
    if os.name!='nt':
        return None
    class Counters(ctypes.Structure):
        _fields_=[('size',ctypes.c_uint32),('faults',ctypes.c_uint32)]+[(f'f{i}',ctypes.c_size_t) for i in range(8)]
    c=Counters(); c.size=ctypes.sizeof(c)
    k=ctypes.windll.kernel32; k.GetCurrentProcess.restype=ctypes.c_void_p
    return c.f0/2**20 if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(k.GetCurrentProcess()),ctypes.byref(c),c.size) else None

def hardware():
    info=dict(python=sys.version,python_executable=sys.executable,cpu=platform.processor(),cores_logical=os.cpu_count(),
              platform=platform.platform(),threads=1,free_bytes=shutil.disk_usage(ROOT).free)
    if os.name=='nt':
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as k:
            info['cpu']=winreg.QueryValueEx(k,'ProcessorNameString')[0]
        mem=(ctypes.c_ulonglong*8)(); mem[0]=ctypes.sizeof(mem)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
            info.update(ram_bytes=mem[1],available_ram_bytes=mem[2])
    info['versions']={}
    for pkg in ('numpy','pandas','scipy','statsmodels','prophet','cmdstanpy','stanio','holidays','numba','llvmlite','matplotlib','joblib','threadpoolctl','tqdm','python-dateutil'):
        try:
            info['versions'][pkg]=md.version(pkg)
        except md.PackageNotFoundError:
            info['versions'][pkg]=None
    return info

def verify_ai():
    expected=load(AI/'comparison/evidence_manifest.json')['artifacts']
    results=[]
    for row in expected:
        path=PARENT/row['path']
        observed=sha(path) if path.is_file() else None
        results.append(dict(path=row['path'],expected=row['sha256'],actual=observed,match=row['sha256']==observed))
    js(ROOT/'comparison/ai_integrity.json',dict(all_match=all(x['match'] for x in results),rows=results))
    if not all(x['match'] for x in results):
        raise ValueError('The preserved AI evidence or recorded inputs differ from their checksums')

def verify_sources():
    raw,clean,ticks,dates,names,metadata=read_dev()
    expected={r['path'].replace('\\','/'):r['sha256'] for r in load(AI/'comparison/evidence_manifest.json')['artifacts']}
    paths=[DEV,TEST,QA,*sorted((PARENT/'source_reference').glob('Ausgrid_FY20*_original.zip'))]
    checks={p.relative_to(PARENT).as_posix():sha(p) for p in paths}
    if any(expected.get(path)!=hashed for path,hashed in checks.items()):
        raise ValueError('Source hash does not match AI evidence')
    info=audit_array(raw,ticks,names,'development')
    info['quarantined_original_observations']=int(np.sum(np.isfinite(raw)&~np.isfinite(clean)))
    js(ROOT/'results/data_quality/dataset_hash_manifest.json',dict(sha256=checks,development=info,units='MW',
        cadence_minutes=15,timestamp_format='source quarter-hour serial ticks; timezone naive',stations=names.tolist(),source_metadata=metadata))
    env=hardware()
    js(ROOT/'configs/environment_hardware.json',env)
    (ROOT/'requirements.txt').write_text('\n'.join(f'{k}=={v}' for k,v in env['versions'].items() if v)+'\n')
    js(ROOT/'configs/experiment.json',dict(experiment='lumen_statistical_v1',families=FAMILIES,candidates=GRID,
        development_origins=FOLDS,horizons=HS,minimum_observations=MIN_OBS,seed=SEED))
    print('Verified canonical sources and development audit',info,flush=True)

def extended(dates):
    return dates.append(pd.date_range(dates[-1]+pd.Timedelta(minutes=15),periods=H,freq='15min'))

def actual_grid(raw,origins):
    t=origins[:,None]+np.arange(1,H+1)
    return np.where(t[:,:,None]<len(raw),raw[np.minimum(t,len(raw)-1)],np.nan)

def baseline_grid(clean,origins):
    o=origins[:,None]; lead=np.arange(1,H+1)[None,:]
    return dict(zip(BASE,[np.broadcast_to(clean[o],(len(o),H,clean.shape[1])),
        clean[o+lead-96*((lead+95)//96)],clean[o+lead-H]]))

def safe_forecast(values):
    values=np.asarray(values,dtype='float64')
    if values.ndim!=2 or values.shape[1]!=H or not np.isfinite(values).all():
        raise ValueError('Nonfinite or incomplete forecast path')
    return values

