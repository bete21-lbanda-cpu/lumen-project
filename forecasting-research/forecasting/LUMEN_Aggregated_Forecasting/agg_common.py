"""Shared readers and aggregate metrics. Existing experiments are read-only."""
from pathlib import Path
import os
import json
import hashlib
ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parent
AI=PROJECT/'LUMEN_AI_Forecasting'
STAT=PROJECT/'LUMEN_Statistical_Forecasting'
CMP=PROJECT/'LUMEN_Model_Comparison'
OUT=ROOT/'tables'
FIG=ROOT/'figures'
WORK=ROOT/'work'
for p in (OUT,FIG,WORK,ROOT/'logs'):
    p.mkdir(exist_ok=True)
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[k]='1'
os.environ['NUMBA_CACHE_DIR']=str(WORK/'numba')
os.environ['MPLCONFIGDIR']=str(WORK/'mpl')
import numpy as np
import pandas as pd

MODELS=('ets','arima','sarima','sarimax','prophet','extra_trees','random_forest','xgboost','lstm','transformer')
BASE=('persistence','daily_naive','weekly_naive')
ALL=MODELS+BASE
LABEL=dict(zip(ALL,('ETS','ARIMA','SARIMA','SARIMAX','Prophet','Extra Trees','Random Forest','XGBoost','LSTM','Transformer','Persistence','Daily seasonal naïve','Weekly seasonal naïve')))
H=(4,96,672)
HT={4:'Next hour',96:'Next day',672:'Next week'}
FOLDS=('2023-06-30','2023-09-30','2023-12-31','2024-03-31')
EXPECTED={4:366,96:365,672:359}
EPS=1e-6
DEV=PROJECT/'canonical_data_v3/prepared_data_cache.npz'
TEST=PROJECT/'reserved_fy2025_v1/observations.npz'
REG=PROJECT/'quality_policy_v3/quality_registry.npz'

def load_json(p):
    return Path(p).read_text(encoding='utf-8-sig')

def digest(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def exact(x,y,what):
    a,b=np.asarray(x),np.asarray(y)
    if not np.array_equal(a,b,equal_nan=a.dtype.kind in 'fc'):
        raise ValueError(f'Alignment differs in {what}')

def data():
    with np.load(DEV,allow_pickle=False) as d,np.load(TEST,allow_pickle=False) as t,np.load(REG,allow_pickle=False) as r:
        names=d['stations']
        exact(names,r['station_names'],'quality registry station identities')
        source=t['station_names'].tolist()
        assert len(names)==len(set(names))==len(source)==31 and set(names)==set(source)
        raw=np.vstack([d['demand_mw'],t['demand_mw'][:,[source.index(n) for n in names]]])
        ticks=np.r_[d['timestamp_ticks'],t['timestamp_ticks']]
        n=len(d['timestamp_ticks'])
        assert n==175391 and len(ticks)-n==35040 and np.all(np.diff(ticks)==1)
        accepted=raw.copy()
        accepted[:n]=np.where(r['quarantine'],np.nan,accepted[:n])
        meta=json.loads(str(d['source_metadata_json']))
    dates=pd.DatetimeIndex(pd.to_datetime(ticks*900,unit='s',origin='1899-12-30'))
    return raw,accepted,dates,names,n,meta

def complete_total(a):
    return np.where(np.isfinite(a).all(axis=-1),np.sum(a,axis=-1,dtype='float64'),np.nan)

def scales(x):
    eligible=np.isfinite(x)
    m=eligible[96:]&eligible[:-96]
    level=float(np.abs(x[eligible]).mean()) if eligible.any() else np.nan
    lag=float(np.abs(x[96:][m]-x[:-96][m]).mean()) if m.any() else np.nan
    return dict(complete_training_intervals=int(eligible.sum()),naive_lag96_pairs=int(m.sum()),
                mean_absolute_training_mw=level,mase_lag96_scale_mw=lag)

def ratio(num,den):
    return num/den if np.isfinite(den) and den>EPS else np.nan

def score(a,p,mask,ref):
    y=a[mask]
    est=p[mask]
    n=len(y)
    fields=['mae_mw','rmse_mw','mape_pct','wape_pct','mase','nrmse_pct','r2','bias_mw']
    if not n:
        return dict(scored_points=0,mape_positive_points=0,**dict.fromkeys(fields,np.nan))
    e=est-y
    ae=np.abs(e)
    mse=np.square(e).mean()
    pos=y>EPS
    return dict(scored_points=n,mape_positive_points=int(pos.sum()),mae_mw=float(ae.mean()),
       rmse_mw=float(np.sqrt(mse)),mape_pct=float(np.mean(ae[pos]/y[pos])*100) if pos.any() else np.nan,
       wape_pct=100*ratio(float(ae.sum()),float(abs(y).sum())),mase=ratio(float(ae.mean()),ref['mase_lag96_scale_mw']),
       nrmse_pct=100*ratio(float(np.sqrt(mse)),ref['mean_absolute_training_mw']),
       r2=1-ratio(float(np.square(e).sum()),float(np.square(y-y.mean()).sum())),bias_mw=float(e.mean()))

def peak_arrays(a,p,mask):
    used=mask.all(axis=1)
    a,p=a[used],p[used]
    i,j=a.argmax(axis=1),p.argmax(axis=1)
    v,w=a.max(axis=1),p.max(axis=1)
    return used,i,j,v,w,p[np.arange(len(a)),i]

def peaks(a,p,mask):
    used,i,j,v,w,at=peak_arrays(a,p,mask)
    if not used.any():
        return dict(complete_peak_curves=0,peak_magnitude_mae_mw=np.nan,peak_timing_mae_hours=np.nan,
                    peak_bias_mw=np.nan,peak_underprediction_pct=np.nan,peak_shortfall_mw_per_curve=np.nan,
                    mean_shortfall_when_under_mw=np.nan,actual_peak_time_shortfall_mw=np.nan)
    delta=w-v
    under=delta<0
    return dict(complete_peak_curves=int(used.sum()),peak_magnitude_mae_mw=float(np.abs(delta).mean()),
                peak_timing_mae_hours=float(np.abs(j-i).mean()/4),peak_bias_mw=float(delta.mean()),
                peak_underprediction_pct=float(100*under.mean()),peak_shortfall_mw_per_curve=float(np.maximum(-delta,0).mean()),
                mean_shortfall_when_under_mw=float((-delta[under]).mean()) if under.any() else np.nan,
                actual_peak_time_shortfall_mw=float(np.maximum(v-at,0).mean()))

