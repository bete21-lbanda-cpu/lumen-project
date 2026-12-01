"""Read-only study input locations and shared comparison constants."""
import os
from pathlib import Path
ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parent
AI=PROJECT/'LUMEN_AI_Forecasting'
STAT=PROJECT/'LUMEN_Statistical_Forecasting'
SHARED=STAT/'comparison/fy2025'
HS=(4,96,672)
STATS=('ets','arima','sarima','sarimax','prophet')
AIS=('extra_trees','random_forest','xgboost','lstm','transformer')
MODELS=STATS+AIS
BASE=('persistence','daily_naive','weekly_naive')
LABEL=dict(zip(MODELS+BASE,('ETS','ARIMA','SARIMA','SARIMAX','Prophet','Extra Trees','Random Forest','XGBoost','LSTM','Transformer','Persistence','Daily naïve','Weekly naïve')))
OUT=ROOT/'tables'
FIG=ROOT/'figures'
for p in (OUT,FIG,ROOT/'work',ROOT/'logs'):
    p.mkdir(exist_ok=True)
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','BLIS_NUM_THREADS','NUMEXPR_NUM_THREADS','OMP_THREAD_LIMIT'):
    os.environ[k]='1'
os.environ['NUMBA_CACHE_DIR']=str(ROOT/'work/numba')
os.environ['MPLCONFIGDIR']=str(ROOT/'work/mpl')
os.environ['PYTHONDONTWRITEBYTECODE']='1'

