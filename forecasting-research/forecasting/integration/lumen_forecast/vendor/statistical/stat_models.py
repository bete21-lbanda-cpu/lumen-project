"""Station-level statistical fits and fixed-parameter rolling prediction."""
from .common import *
from numba import njit
from scipy.optimize import minimize, least_squares
from statsmodels.regression.linear_model import OLS
import warnings

@njit(cache=True)
def ets_recursion(y,initial,params,origins):
    alpha,beta,gamma,phi=params
    level,trend=initial[0],initial[1]
    season=initial[2:].copy()
    pred=np.empty((len(origins),H))
    squared=0.; count=0; i=0
    for t in range(len(y)):
        slot=t%96
        center=level+phi*trend
        error=y[t]-center-season[slot]
        if np.isfinite(y[t]):
            level=center+alpha*error
            trend=phi*trend+beta*error
            season[slot]+=gamma*error
            if t>=96:
                squared+=error*error
                count+=1
        else:
            level=center
            trend=phi*trend
        if i<len(origins) and origins[i]==t:
            path_level=level
            path_trend=trend
            for h in range(H):
                path_trend*=phi
                path_level+=path_trend
                pred[i,h]=path_level+season[(t+h+1)%96]
            i+=1
    return squared/max(count,1),pred

@njit(cache=True)
def autoregression(y,origins,lags,coef,intercept,integrated,stationary_mean):
    # Conditional state: observations replace the predictive mean only when their time is reached.
    maxlag=lags.max()
    history=np.full(len(y)+maxlag,stationary_mean)
    if integrated:
        history[:maxlag]=0.
    prior_level=stationary_mean
    predicted=np.zeros((len(origins),H))
    i=0
    for t in range(len(y)):
        pos=t+maxlag
        value=intercept
        for j in range(len(lags)):
            value+=coef[j]*history[pos-lags[j]]
        level=value+prior_level if integrated else value
        if np.isfinite(y[t]):
            level=y[t]
        history[pos]=level-prior_level if integrated else level
        prior_level=level
        if i<len(origins) and origins[i]==t:
            work=np.empty(maxlag+H)
            work[:maxlag]=history[pos-maxlag+1:pos+1]
            forecast_level=prior_level
            for h in range(H):
                value=intercept
                step=maxlag+h
                for j in range(len(lags)):
                    value+=coef[j]*work[step-lags[j]]
                work[step]=value
                forecast_level=forecast_level+value if integrated else value
                predicted[i,h]=forecast_level
            i+=1
    return predicted

def calendar(dates,config):
    time_of_day=np.asarray((dates.hour*60+dates.minute)/1440.)
    weekly=(np.asarray(dates.dayofweek)+time_of_day)/7
    phases=[(time_of_day,config['daily_harmonics']),(weekly,config['weekly_harmonics'])]
    values=[np.ones(len(dates)),np.asarray(dates.dayofweek>=5,dtype='float64')]
    for data,n in phases:
        for harmonic in range(1,n+1):
            values.extend([np.sin(2*np.pi*harmonic*data),np.cos(2*np.pi*harmonic*data)])
    return np.column_stack(values)

def coverage(y,family):
    valid=np.isfinite(y)
    indices=np.flatnonzero(valid)
    minimum=MIN_OBS[family]
    span=int(indices[-1]-indices[0]+1) if len(indices) else 0
    if len(indices)<minimum or span<minimum:
        raise ValueError(f'Insufficient history: {len(indices)} observed over {span} grid steps, minimum {minimum}')
    if family=='sarimax':
        # Check every weekly phase has multiple original observations across the history.
        minimum_phase=int(np.bincount(indices%672,minlength=672).min())
        if minimum_phase<2:
            raise ValueError(f'Insufficient weekly phase coverage: minimum repetitions {minimum_phase}')
    return int(indices[0]),int(len(indices)),span

def fit_ets(y,config):
    start=y[:min(len(y),28*96)]
    level=float(np.nanmedian(start))
    seasonal=np.array([np.nanmedian(start[k::96]) if np.isfinite(start[k::96]).any() else level for k in range(96)])-level
    seasonal-=seasonal.mean()
    initial=np.r_[level,0.,seasonal]
    def params(x):
        alpha=float(x[0])
        return np.array([alpha,alpha*float(x[1]),(1-alpha)*float(x[2]),float(x[3]) if config['damped'] else 1.])
    def objective(x):
        return ets_recursion(y,initial,params(x),np.empty(0,dtype=np.int64))[0]
    bounds=[(.005,.995),(1e-5,.995),(1e-5,.995),(.8,.9999)]
    attempts=[]
    for method,maxiter in [('L-BFGS-B',65),('Powell',45)]:
        result=minimize(objective,[.35,.06,.15,.98],method=method,bounds=bounds,options={'maxiter':maxiter})
        attempts.append(dict(method=method,success=bool(result.success),message=str(result.message),evaluations=int(result.nfev)))
        if result.success and np.isfinite(result.fun):
            return dict(parameters=params(result.x).tolist(),initial=initial.tolist(),innovation_mse=float(result.fun)),attempts
    raise FitError('ETS additive innovations did not converge',attempts)

class FitError(RuntimeError):
    def __init__(self,message,attempts):
        super().__init__(message)
        self.attempts=attempts

def fit_arima(y,config):
    p,d,q=config['order']
    z=np.diff(y) if d else y
    lags=np.arange(1,p+1)
    t=np.arange(p,len(z))
    target=z[t]
    features=z[t[:,None]-lags]
    valid=np.isfinite(target)&np.isfinite(features).all(axis=1)
    t,features=target[valid],features[valid]
    if len(t)<1000:
        raise ValueError('Too few original complete lag tuples for ARIMA conditional fit')
    design=features if d else np.column_stack([np.ones(len(t)),features])
    fit=OLS(t,design).fit()
    coef=fit.params if d else fit.params[1:]
    intercept=0. if d else float(fit.params[0])
    roots=np.roots(np.r_[1.,-coef])
    if not np.isfinite(coef).all() or np.max(abs(roots))>=1:
        raise ValueError('ARIMA conditional estimate failed stationarity check')
    level=float(np.nanmedian(y)) if d else float(intercept/(1-coef.sum()))
    return dict(lags=lags.tolist(),coef=coef.tolist(),intercept=intercept,integrated=bool(d),
                center=level,fit_tuples=len(t)),[dict(method='Statsmodels OLS conditional Gaussian',success=True)]

def fit_seasonal(y,dates,config):
    exog='daily_harmonics' in config
    if exog:
        x=calendar(dates,config)
        valid=np.isfinite(y)
        beta=OLS(y[valid],x[valid]).fit().params
        y=y-x@beta
    else:
        beta=None
    s=config['season']
    k=np.arange(s+1,len(y))
    required=np.column_stack([y[k],y[k-1],y[k-s],y[k-s-1]])
    if not config['p']:
        valid=np.isfinite(required[:,[0,2]]).all(axis=1)
    else:
        valid=np.isfinite(required).all(axis=1)
    v=required[valid]
    if len(v)<1000:
        raise ValueError('Too few original complete seasonal lag tuples')
    target,prior,seasonal,cross=v.T
    if config['p']:
        def residual(theta):
            intercept,phi,season_phi=theta
            return intercept+phi*prior+season_phi*seasonal-phi*season_phi*cross-target
        def jac(theta):
            _,phi,season_phi=theta
            return np.column_stack([np.ones(len(v)),prior-season_phi*cross,seasonal-phi*cross])
        result=least_squares(residual,[0,.75,.2],jac=jac,bounds=([-np.inf,-.997,-.997],[np.inf,.997,.997]),
                             max_nfev=35)
        if not result.success or not np.isfinite(result.x).all():
            raise FitError('Seasonal conditional Gaussian optimizer failed',[dict(message=str(result.message),evaluations=int(result.nfev),success=False)])
        intercept,phi,season_phi=map(float,result.x)
        lags=[1,s,s+1]; coefficients=[phi,season_phi,-phi*season_phi]
        attempts=[dict(method='Sparse conditional Gaussian, analytic Jacobian',success=True,evaluations=int(result.nfev))]
    else:
        design=np.column_stack([np.ones(len(v)),seasonal])
        fit=OLS(target,design).fit()
        season_phi=float(np.clip(fit.params[1],-.997,.997))
        intercept=float((target-seasonal*season_phi).mean())
        lags=[s]; coefficients=[season_phi]
        attempts=[dict(method='Statsmodels OLS bounded seasonal AR',success=True)]
    mean=float(intercept/(1-sum(coefficients)))
    return dict(lags=lags,coef=coefficients,seasonal_order=[1,0,0,s],order=[config['p'],0,0],
                intercept=intercept,center=mean,integrated=False,fit_tuples=len(v),
                exog_coefficients=beta.tolist() if beta is not None else None),attempts

def prophet_fit(y,dates,config):
    from prophet import Prophet
    from prophet.serialize import model_to_json
    valid=np.isfinite(y)
    frame=pd.DataFrame({'ds':dates[valid],'y':y[valid]})
    yearly=(frame.ds.iloc[-1]-frame.ds.iloc[0]).days>=730
    model=Prophet(yearly_seasonality=4 if yearly else False,weekly_seasonality=4,
                  daily_seasonality=8,n_changepoints=8,uncertainty_samples=0,**config)
    inputs=model.preprocess(frame)
    t=np.asarray(inputs.t)
    knot=np.asarray(inputs.t_change)
    x=np.column_stack((t,np.ones(len(t)),np.maximum(t[:,None]-knot,0),np.asarray(inputs.X)))
    response=np.asarray(inputs.y)
    if not (np.all(inputs.s_a) and not np.any(inputs.s_m)):
        raise ValueError('MAP backend supports additive linear Prophet only')
    n,k=x.shape
    s=len(knot)
    # Eliminate the Gaussian observation scale analytically. Sufficient
    # statistics keep optimizer iterations independent of history length.
    gram=x.T@x
    xy=x.T@response
    yy=response@response
    precision=np.r_[.2,.2,np.zeros(s),1/np.asarray(inputs.sigmas)]
    tau=float(inputs.tau)
    def unpack(v):
        w=v[:k].copy()
        w[2:2+s]-=v[k:]
        return w
    def objective(v):
        w=unpack(v)
        residual_gradient=gram@w-xy
        sse=max(yy+w@(residual_gradient-xy),1e-12)
        sigma2=2*sse/(n+np.sqrt(n*n+16*sse))
        prior=w*precision
        value=.5*(n*np.log(sigma2)+sse/sigma2+4*sigma2+prior@prior)
        value+=(v[2:2+s].sum()+v[k:].sum())/tau
        gradient=residual_gradient/sigma2+precision*prior
        dg=np.r_[gradient,-gradient[2:2+s]]
        dg[2:2+s]+=1/tau
        dg[k:]+=1/tau
        return value/n,dg/n
    init=model.calculate_initial_params(inputs.K)
    v=np.r_[init.k,init.m,np.zeros(s),init.beta,np.zeros(s)]
    bounds=[(None,None)]*2+[(0,None)]*s+[(None,None)]*inputs.K+[(0,None)]*s
    attempts=[]
    for iterations in (500,2000):
        fit=minimize(objective,v,jac=True,bounds=bounds,method='L-BFGS-B',
                     options=dict(maxiter=iterations,ftol=1e-11,gtol=1e-7))
        attempts.append(dict(method='SciPy additive Prophet MAP',iterations=int(fit.nit),
                             budget=iterations,success=bool(fit.success),message=str(fit.message)))
        v=fit.x
        if fit.success and np.isfinite(v).all():
            break
    else:
        raise FitError('Additive Prophet MAP backend failed to converge',attempts)
    w=unpack(v)
    sse=float(np.sum(np.square(response-x@w)))
    sigma2=2*sse/(n+np.sqrt(n*n+16*sse))
    model.params={name:np.atleast_2d(value) for name,value in
        dict(k=w[0],m=w[1],delta=w[2:2+s],beta=w[2+s:],sigma_obs=max(np.sqrt(sigma2),1e-9)).items()}
    # Deterministic predict uses fitted parameters and scales. Training
    # observations are reproducibly referenced in the canonical archive.
    model.history=model.history.iloc[[0,-1]].copy()
    model.history_dates=model.history_dates.iloc[[0,-1]].copy()
    return dict(yearly_enabled=bool(yearly),prophet_json=model_to_json(model),
                backend='Prophet features and inference with SciPy exact additive MAP objective'),attempts

def fit_station(family,config,y,dates):
    start,count,span=coverage(y,family)
    y=y[start:]; dates=dates[start:]
    scale=max(float(np.nanmedian(abs(y))),1e-6)
    y=y/scale
    if family=='ets':
        result,attempts=fit_ets(y,config)
    elif family=='arima':
        result,attempts=fit_arima(y,config)
    elif family in ('sarima','sarimax'):
        result,attempts=fit_seasonal(y,dates,config)
    elif family=='prophet':
        result,attempts=prophet_fit(y,dates,config)
    else:
        raise ValueError(f'Unknown family {family}')
    return dict(family=family,config=config,start_index=start,training_start=str(dates[0]),
                training_end=str(dates[-1]),observed=count,span_steps=span,scale_mw=scale,**result),attempts

def predict_saved(info,historical,dates,origins):
    family=info['family']
    origins=np.asarray(origins,dtype=np.int64)
    if not len(origins) or np.any(np.diff(origins)<=0) or origins[0]<0 or origins[-1]>=len(historical):
        raise ValueError('Issue origins must be ordered, distinct and within the history')
    start=info['start_index']
    dates=extended(dates)
    lead=np.arange(1,H+1)
    target=origins[:,None]+lead
    if family=='prophet':
        from prophet.serialize import model_from_json
        model=model_from_json(info['prophet_json'])
        unique=np.unique(target)
        forecast=model.predict(pd.DataFrame({'ds':dates[unique]})).yhat.to_numpy()
        values=forecast[np.searchsorted(unique,target)]
    else:
        y=np.asarray(historical[start:origins[-1]+1],dtype='float64')/info['scale_mw']
        if family=='ets':
            _,values=ets_recursion(y,np.asarray(info['initial']),np.asarray(info['parameters']),origins-start)
        else:
            x=None
            if info.get('exog_coefficients') is not None:
                x=calendar(dates,info['config'])@np.asarray(info['exog_coefficients'])
                y=y-x[start:origins[-1]+1]
            values=autoregression(y,origins-start,np.asarray(info['lags']),np.asarray(info['coef']),
                                  info['intercept'],info['integrated'],info['center'])
            if x is not None:
                values+=x[target]
    return safe_forecast(values*info['scale_mw'])

