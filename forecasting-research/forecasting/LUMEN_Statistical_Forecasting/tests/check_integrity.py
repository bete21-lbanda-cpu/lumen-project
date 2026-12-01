"""Reproducible forecast-time and metric checks using development records only."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))

from common import *
from stat_models import ets_recursion,predict_saved
from evidence import stats,peak
from statsmodels.tsa.exponential_smoothing.ets import ETSModel

def main():
    t=np.arange(500)
    y=15.0+.001*t+np.sin(t/96*2*np.pi)
    initial=np.r_[15.,.001,np.zeros(96)]
    values=np.array([.3,.03,.1,.94])
    native=ETSModel(y,error='add',trend='add',damped_trend=True,seasonal='add',seasonal_periods=96,
                  initialization_method='known',initial_level=initial[0],initial_trend=initial[1],
                  initial_seasonal=initial[2:]).smooth(values).forecast(672)
    _,ours=ets_recursion(y,initial,values,np.array([len(y)-1]))
    np.testing.assert_allclose(native,ours[0],atol=1e-8,rtol=1e-8)
    raw,clean,ticks,dates,names,_=read_dev()
    cut=int(dates.get_indexer([pd.Timestamp(FOLDS[1])])[0])
    checked={}
    for family in FAMILIES:
        folder=ROOT/'checkpoints/pilot'/FOLDS[1][:10]/family/'candidate_0'
        path=next(folder.glob('s[0-9][0-9].json'))
        info=load(path); col=info['station_index']; issue=np.array([cut])
        before=predict_saved(info,clean[:cut+1,col],dates[:cut+1],issue)
        full_calendar=predict_saved(info,clean[:,col],dates,issue)
        changed=clean[:,col].copy()
        changed[cut+1:]=1e9
        after=predict_saved(info,changed,dates,issue)
        exact(full_calendar,after,f'{family} no future demand effect')
        np.testing.assert_allclose(before,after,rtol=1e-10,atol=1e-9)
        checked[family]=dict(station=names[col],path_steps=before.shape[1],future_demand_causality=True,
                             max_abs_prefix_difference_mw=float(np.max(abs(before-after))))
    a=np.array([[[1.,2.],[3.,4.]]])
    p=2*a
    mask=np.ones(a.shape,dtype=bool)
    sample=stats(a,p,mask,np.array([2.,2.]),np.array([1.,1.]))
    assert sample['mae_mw']==2.5 and sample['wape_pct']==100 and sample['rmse_mw']==np.sqrt(7.5)
    assert peak(a,p,mask)['peak_mae_mw']==3.5
    js(ROOT/'results/pilot/integrity_verification.json',dict(families=checked,
       native_statsmodels_ets_forecast_agreement=True,native_ets_tolerance_mw=1e-8,metric_fixture=True))
    print('ETS parity, five-family causality and score fixtures passed',flush=True)
if __name__=='__main__':
    main()

