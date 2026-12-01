"""Standalone forecasting from saved fixed parameters and endpoint model state."""
from .common import *
from .stat_models import calendar, predict_saved
from numba import njit
import argparse

@njit(cache=True)
def ets_state(y,state,params,next_phase):
    alpha,beta,gamma,phi=params
    state=state.copy()
    for t,value in enumerate(y):
        slot=2+(next_phase+t)%96
        center=state[0]+phi*state[1]
        error=value-center-state[slot]
        state[0]=center
        state[1]*=phi
        if np.isfinite(value):
            state[0]+=alpha*error
            state[1]+=beta*error
            state[slot]+=gamma*error
    return state

@njit(cache=True)
def ar_state(y,state,prior,lags,coef,intercept,integrated):
    length=len(state)
    all_values=np.empty(length+len(y))
    all_values[:length]=state
    for t,value in enumerate(y):
        i=t+length
        projected=intercept
        for j in range(len(lags)):
            projected+=coef[j]*all_values[i-lags[j]]
        newest=prior+projected if integrated else projected
        if np.isfinite(value):
            newest=value
        all_values[i]=newest-prior if integrated else newest
        prior=newest
    return all_values[-length:].copy(),prior

def make_state(info,clean,dates):
    start=info['start_index']
    values=clean[start:]/info['scale_mw']
    family=info['family']
    result=dict(issue=str(dates[-1]),family=family,station=info['station'],
                recent_observed=np.isfinite(clean[-H:]).tolist())
    if family=='ets':
        result.update(state=ets_state(values,np.asarray(info['initial']),np.asarray(info['parameters']),0).tolist(),
                      next_phase=len(values)%96)
    elif family!='prophet':
        if info.get('exog_coefficients') is not None:
            values=values-calendar(dates[start:],info['config'])@np.asarray(info['exog_coefficients'])
        lags=np.asarray(info['lags']); mean=info['center']
        state=np.full(lags.max(),0. if info['integrated'] else mean)
        state,level=ar_state(values,state,mean,lags,np.asarray(info['coef']),info['intercept'],info['integrated'])
        result.update(state=state.tolist(),level=level)
    return result

def forecast(info,state,new_mw=None,new_dates=None,*,check_history=True):
    """Return one fixed 672-step path after the recorded endpoint or new aligned history."""
    issue=pd.Timestamp(state['issue'])
    expected_start=issue+pd.Timedelta(minutes=15)
    values=np.empty(0) if new_mw is None else np.asarray(new_mw,dtype=float)
    dates=pd.DatetimeIndex([]) if new_dates is None else pd.DatetimeIndex(pd.to_datetime(new_dates))
    if values.ndim!=1 or len(dates)!=len(values) or np.isinf(values).any():
        raise ValueError('History must be a one-dimensional MW series on aligned timestamps')
    if len(dates) and not np.array_equal(dates.to_numpy(),pd.date_range(expected_start,periods=len(dates),freq='15min').to_numpy()):
        raise ValueError('Supply each 15-minute interval after the saved state in order')
    recent=np.r_[state['recent_observed'],np.isfinite(values)][-H:]
    if check_history and recent.sum()<168:
        raise ValueError('Fewer than 168 observed quarter-hour readings in the trailing week')
    family=info['family']
    y=values/info['scale_mw']
    end=dates[-1] if len(dates) else issue
    future=pd.date_range(end+pd.Timedelta(minutes=15),periods=H,freq='15min')
    if family=='prophet':
        from prophet.serialize import model_from_json
        prediction=model_from_json(info['prophet_json']).predict(pd.DataFrame({'ds':future})).yhat.to_numpy()
    elif family=='ets':
        params=np.asarray(info['parameters'])
        phase=state['next_phase']
        terminal=ets_state(y,np.asarray(state['state']),params,phase)
        i=np.arange(1,H+1)
        prediction=terminal[0]+terminal[1]*np.cumsum(params[-1]**i)+terminal[2+(phase+len(y)+i-1)%96]
    else:
        exog=info.get('exog_coefficients')
        future_mean=0.
        if exog is not None:
            beta=np.asarray(exog)
            y=y-calendar(dates,info['config'])@beta
            future_mean=calendar(future,info['config'])@beta
        params=(np.asarray(info['lags']),np.asarray(info['coef']),info['intercept'],info['integrated'])
        terminal,level=ar_state(y,np.asarray(state['state']),state['level'],*params)
        # Keep the full future recurrence buffer for seasonal lags.
        lag,coef,intercept,integrated=params
        n=len(terminal)
        work=np.r_[terminal,np.empty(H)]
        for h in range(H):
            work[n+h]=intercept+coef@work[n+h-lag]
        prediction=(level+np.cumsum(work[n:]) if integrated else work[n:])+future_mean
    return pd.Series(safe_forecast((prediction*info['scale_mw'])[None])[0],index=future,name='forecast_mw')

def create_states():
    raw,clean,ticks,dates,names,_=read_dev()
    checks=[]
    for family in FAMILIES:
        for path in sorted((ROOT/'models'/family).glob('s[0-9][0-9].json')):
            info=load(path); j=info['station_index']
            status=load(path.with_suffix('.status.json'))
            if status['status']!='ok':
                continue
            state_path=path.with_suffix('.state.json')
            state=make_state(info,clean[:,j],dates)
            js(state_path,state)
            loaded=load(state_path)
            ref=np.asarray(info['reference_forecast_mw'])
            actual=forecast(info,loaded,check_history=False).to_numpy()
            np.testing.assert_allclose(actual,ref,rtol=1e-9,atol=1e-8)
            checks.append(dict(family=family,station=names[j],file=str(state_path.relative_to(ROOT)),
                               sha256=sha(state_path),max_absolute_difference_mw=float(np.max(abs(actual-ref)))))
        print('Reloaded saved endpoint states',family,flush=True)
    js(ROOT/'models/endpoint_state_manifest.json',dict(artifacts=checks,absolute_tolerance_mw=1e-8,relative_tolerance=1e-9))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-states',action='store_true')
    parser.add_argument('--model',type=Path)
    parser.add_argument('--history',type=Path,help='Optional post-fit CSV with timestamp and demand_mw')
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.build_states:
        create_states()
    else:
        if args.model is None or args.output is None:
            parser.error('--model and --output are required')
        output=forecast(load(args.model),load(args.model.with_suffix('.state.json')),
                       *([None,None] if args.history is None else _history(args.history)))
        output.rename_axis('timestamp').to_csv(args.output,mode='x')

def _history(path):
    frame=pd.read_csv(path)
    return frame.demand_mw,frame.timestamp

if __name__=='__main__':
    main()

