"""Shared statistical and AI metrics, evidence export and research report."""
from __future__ import annotations
import itertools
from pathlib import Path
import numpy as np
import pandas as pd
from common import *
from run import atomic_npz

RESULT=ROOT/'results'
COMP=ROOT/'comparison'
INDEP=RESULT/'independent_test'
STATCOLS=dict(mae_mw='MAE (MW)',rmse_mw='RMSE (MW)',wape_pct='WAPE (%)',mape_pct='MAPE (%)',
              mase='MASE',nrmse_pct='Normalised RMSE (%)',r2='R²',bias_mw='Bias (MW)')
SCORES=[*STATCOLS,'peak_mae_mw','peak_underforecast_mw','peak_timing_mae_hours']
TARGET_COHORTS=('observed_points','complete_observed_curves','complete_quality_curves')

def scales(clean):
    denom=np.nanmean(abs(clean),axis=0)
    seasonal=np.nanmean(abs(clean[96:]-clean[:-96]),axis=0)
    return np.where(denom>EPS,denom,np.nan),np.where(seasonal>EPS,seasonal,np.nan)

def div(num,den):
    num,den=np.asarray(num,dtype='float64'),np.asarray(den,dtype='float64')
    result=np.divide(num,den,out=np.full(num.shape,np.nan,dtype='float64'),where=den>EPS)
    return result.item() if result.ndim==0 else result

def stats(actual,pred,mask,level,seasonal,axis=None):
    a=np.where(mask,actual,0.)
    err=np.where(mask,pred-a,0.)
    ae=np.abs(err)
    n=mask.sum(axis=axis)
    pos=mask&(a>EPS)
    positive=pos.sum(axis=axis)
    sst=(a*a).sum(axis=axis)-np.divide(a.sum(axis=axis)**2,np.maximum(n,1))
    sse=np.square(err).sum(axis=axis)
    nrm=np.isfinite(level)&mask
    nmase=np.isfinite(seasonal)&mask
    return dict(scored_points=n,mae_mw=div(ae.sum(axis=axis),n),
                rmse_mw=np.sqrt(div(sse,n)),wape_pct=100*div(ae.sum(axis=axis),abs(a).sum(axis=axis)),
                mape_pct=100*div(np.divide(ae,a,out=np.zeros_like(ae),where=pos).sum(axis=axis),positive),
                mape_positive_points=positive,bias_mw=div(err.sum(axis=axis),n),
                mase=div(np.nansum(ae/seasonal,axis=axis),nmase.sum(axis=axis)),
                mase_points=nmase.sum(axis=axis),
                nrmse_pct=100*np.sqrt(div(np.nansum(np.square(err/level),axis=axis),nrm.sum(axis=axis))),
                nrmse_points=nrm.sum(axis=axis),r2=1-div(sse,sst))

def peak(actual,pred,mask):
    a=actual.swapaxes(1,2); p=pred.swapaxes(1,2)
    complete=mask.all(axis=1)
    a=a[complete]; p=p[complete]
    if not len(a):
        return dict(complete_peak_curves=0,peak_mae_mw=np.nan,peak_underforecast_mw=np.nan,peak_timing_mae_hours=np.nan)
    delta=p.max(axis=1)-a.max(axis=1)
    return dict(complete_peak_curves=len(a),peak_mae_mw=np.abs(delta).mean(),
                peak_underforecast_mw=np.maximum(-delta,0).mean(),
                peak_timing_mae_hours=np.abs(p.argmax(axis=1)-a.argmax(axis=1)).mean()/4)

def summary_rows(model,h,actual,pred,target_scope,matched,stations,level,seasonal,panel,cohort,
                 dates,target_times,stage,origin_label='',detailed=False):
    shared=matched&target_scope
    valid=np.isfinite(pred)
    rows=[]
    def add(y,p,t,m,v,l,s,group='all',value='all',station='ALL',aggregation='pooled_points',with_peaks=False,possible=None):
        row=dict(model=model,horizon_steps=h,stage=stage,validation_origin=origin_label,panel=panel,cohort=cohort,
                 breakdown=group,group=value,station=station,aggregation=aggregation,
                 possible_points=t.size if possible is None else possible,eligible_actuals=int(t.sum()),forecast_valid=int(v.sum()),
                 individually_available=int((t&v).sum()),**stats(y,p,m,l,s))
        row['coverage']=float(div(row['individually_available'],row['eligible_actuals']))
        row['common_coverage']=float(div(row['scored_points'],row['eligible_actuals']))
        row['target_availability']=float(div(row['eligible_actuals'],row['possible_points']))
        row['unavailable_forecast_rate']=float(1-div(row['forecast_valid'],row['possible_points']))
        if with_peaks:
            row.update(peak(y,p,m))
        rows.append(row)
        return row
    def block(select,group,value,target_filter=None,full=False):
        y,p,t,m,v=(a[select] for a in (actual,pred,target_scope,shared,valid))
        if target_filter is not None:
            t=t&target_filter
            m=m&target_filter
            v=v&target_filter
        per_station=int(target_filter.sum()) if target_filter is not None else None
        head=add(y,p,t,m,v,level,seasonal,group,value,with_peaks=target_filter is None,
                 possible=per_station*len(stations) if per_station is not None else None)
        by=[]
        for j,name in enumerate(stations):
            by.append(add(y[:,:,j:j+1],p[:,:,j:j+1],t[:,:,j:j+1],m[:,:,j:j+1],v[:,:,j:j+1],level[j:j+1],
                          seasonal[j:j+1],group,value,str(name),with_peaks=target_filter is None,possible=per_station))
        avg=dict(head,aggregation='equal_station_mean',stations_with_points=sum(r['scored_points']>0 for r in by))
        for key in [*SCORES,'coverage','common_coverage','target_availability','unavailable_forecast_rate']:
            values=[d[key] for d in by if key in d and np.isfinite(d[key])]
            avg[key]=np.mean(values) if values else np.nan
        rows.append(avg)
        if not full:
            rows[:]=[r for r in rows if r['station']=='ALL' or r['breakdown']!=group or r['group']!=value]
    block(slice(None),'all','all',full=True)
    if detailed:
        month=pd.DatetimeIndex(pd.to_datetime(dates.tolist())).strftime('%Y-%m').to_numpy()
        for label in np.unique(month):
            block(month==label,'issue_month',label,full=True)
        hour=(target_times.astype('datetime64[m]').astype('int64')%1440)//60
        weekend=(target_times.astype('datetime64[D]').astype('int64')+3)%7>=5
        for key,labels,flag in [('demand_period',('peak','off_peak'),(hour>=16)&(hour<22)),
                                ('day_type',('weekend','weekday'),weekend)]:
            for label,sel in zip(labels,(flag,~flag)):
                block(slice(None),key,label,sel[:,:,None],full=True)
        if cohort=='observed_points':
            pooled=stats(actual,pred,shared,level,seasonal,axis=(0,2))
            by=stats(actual,pred,shared,level,seasonal,axis=0)
            for step in range(h):
                t=target_scope[:,step]
                v=valid[:,step]
                row=dict(model=model,horizon_steps=h,stage=stage,validation_origin=origin_label,panel=panel,
                         cohort=cohort,station='ALL',breakdown='lead',group=step+1,aggregation='pooled_points',
                         possible_points=t.size,eligible_actuals=int(t.sum()),forecast_valid=int(v.sum()),
                         individually_available=int((t&v).sum()),**{k:a[step] for k,a in pooled.items()})
                row['coverage']=float(div(row['individually_available'],row['eligible_actuals']))
                row['common_coverage']=float(div(row['scored_points'],row['eligible_actuals']))
                row['target_availability']=float(div(row['eligible_actuals'],row['possible_points']))
                row['unavailable_forecast_rate']=float(1-div(row['forecast_valid'],row['possible_points']))
                rows.append(row)
                equal=dict(row,aggregation='equal_station_mean',stations_with_points=int((by['scored_points'][step]>0).sum()))
                for key in STATCOLS:
                    values=by[key][step]
                    equal[key]=values[np.isfinite(values)].mean() if np.isfinite(values).any() else np.nan
                for key,num,den in [('coverage',(t&v).sum(0),t.sum(0)),('common_coverage',shared[:,step].sum(0),t.sum(0)),
                                     ('target_availability',t.sum(0),np.full(t.shape[1],len(t))),
                                     ('unavailable_forecast_rate',(~v).sum(0),np.full(t.shape[1],len(t)))]:
                    values=div(num,den)
                    equal[key]=values[np.isfinite(values)].mean() if np.isfinite(values).any() else np.nan
                rows.append(equal)
    return rows

def read_pred(file,key,n,h):
    with np.load(file,allow_pickle=False) as z:
        return z[key][:n,:h]

def add_baseline_improvement(table):
    join=['horizon_steps','stage','validation_origin','panel','cohort','breakdown','group','station','aggregation']
    for baseline in BASE:
        ref=table[table.model==baseline][join+['mae_mw']].rename(columns={'mae_mw':'baseline_mae'})
        if not len(ref):
            continue
        ref=ref[ref.panel=='all_families_plus_baselines']
        table=table.merge(ref,on=join,how='left',validate='many_to_one')
        reference=table.pop('baseline_mae')
        table[f'{baseline}_improvement_pct']=100*(1-div(table.mae_mw.to_numpy(),reference.to_numpy()))
    return table

def shared_fy(clean,names):
    level,seasonal=scales(clean)
    pd.DataFrame(dict(station=names,mean_absolute_development_mw=level,
                      mean_absolute_lag96_error_development_mw=seasonal)).to_csv(COMP/'development_metric_scales.csv',index=False)
    rows=[]
    panels=COMP/'fy2025'; panels.mkdir(exist_ok=True)
    coverage=[]
    for h in HS:
        axis=AI/'comparison/alignment'/f'axes_masks_h{h}.npz'
        with np.load(axis) as z:
            actual=z['actual']; origins=z['origins']; target_times=z['target_timestamp']; legacy_hist=z['legacy_history_eligible']
            valid=z['finite_actual']; observed=z['observed_complete']; quality=z['quality_complete']
        n=len(origins)
        providers={k:(INDEP/f'{k}.npz','predicted') for k in FAMILIES}
        providers.update({k:(AI/'results/independent_test'/f'{k}.npz','predicted') for k in AI_FAMILIES})
        providers.update({k:(INDEP/'references.npz',k) for k in BASE})
        available={}
        for model,(file,key) in providers.items():
            with np.load(file) as z:
                exact(z['origins'][:n],origins,f'{model} issue order')
                exact(z['stations'],names,f'{model} FY keys')
                observed_vals=z['actual'][:n,:h]
                exact(observed_vals,actual.astype(observed_vals.dtype),f'{model} FY actuals')
                available[model]=np.isfinite(z[key][:n,:h])
        pairwise={}
        for a,b in itertools.combinations(providers,2):
            pairwise[f'{a}__{b}']=np.packbits(valid&available[a]&available[b],axis=None)
        common=np.logical_and.reduce([available[k] for k in (*FAMILIES,*AI_FAMILIES)])
        common_plus=common&np.logical_and.reduce([available[k] for k in BASE])
        targets=(valid,np.broadcast_to(observed[:,None,:],actual.shape),np.broadcast_to(quality[:,None,:],actual.shape))
        masks={}
        for panel,here in [('all_ten_families',common),('all_families_plus_baselines',common_plus)]:
            for i,key in enumerate(TARGET_COHORTS):
                masks[f'{panel}__{key}']=targets[i]&(here if i==0 else here.all(axis=1)[:,None,:])
        atomic_npz(panels/f'masks_h{h}.npz',origins=origins,stations=names,target_timestamp=target_times,
                   lead_quarters=np.arange(1,h+1),actual=actual,shape=np.asarray(actual.shape),
                   finite_actual=valid,observed_complete=observed,quality_complete=quality,legacy_history_eligible=legacy_hist,
                   **{f'{k}_available':v for k,v in available.items()},**masks)
        atomic_npz(panels/f'pairwise_points_h{h}.npz',shape=np.array(actual.shape),**pairwise)
        del pairwise
        for model,(file,key) in providers.items():
            pred=read_pred(file,key,n,h).astype(float,copy=False)
            indiv=available[model]&valid
            rows.extend(summary_rows(model,h,actual,pred,valid,indiv,names,level,seasonal,'individual','observed_points',
                                     origins,target_times,'FY2025',detailed=True))
            for panel in ('all_ten_families','all_families_plus_baselines'):
                if model in BASE and panel=='all_ten_families':
                    continue
                for i,cohort in enumerate(TARGET_COHORTS):
                    match=masks[f'{panel}__{cohort}']
                    rows.extend(summary_rows(model,h,actual,pred,targets[i],match,names,level,seasonal,panel,
                                              cohort,origins,target_times,'FY2025',detailed=i==0 and panel=='all_ten_families'))
        for label,mask in masks.items():
            coverage.append(dict(horizon_steps=h,mask=label,count=int(mask.sum()),observed_points=int(valid.sum())))
        print('Shared FY2025 scoring',h,len(origins),'origins; ten-family observed points',int((valid&common).sum()),flush=True)
    table=add_baseline_improvement(pd.DataFrame(rows))
    table.to_csv(panels/'shared_metrics.csv',index=False)
    pd.DataFrame(coverage).to_csv(panels/'mask_counts.csv',index=False)
    return table

def development_metrics(raw,clean,dates,names):
    frozen=load(ROOT/'configs/statistical_model_configurations.json')['families']
    ai_configs=load(AI/'configs/frozen.json')['models']
    all_rows=[]; ver=[]
    for label in FOLDS:
        origin=int(dates.get_indexer([pd.Timestamp(label)])[0])
        origins=np.array([str(dates[origin])])
        a=actual_grid(raw,np.array([origin]))
        target=extended(dates).to_numpy(dtype='datetime64[m]')[origin+np.arange(1,H+1)][None,:]
        level,seasonal=scales(clean[:origin+1])
        outputs=baseline_grid(clean,np.array([origin]))
        for name in (*FAMILIES,*AI_FAMILIES):
            is_ai=name in AI_FAMILIES
            c=ai_configs[name]['candidate'] if is_ai else frozen[name]['candidate']
            folder=(AI/'results/validation') if is_ai else (RESULT/'validation')
            with np.load(folder/label[:10]/f'{name}_{c}.npz') as z:
                exact(z['station_names'] if is_ai else z['stations'],names,f'validation {name} stations')
                original=z['actual']
                exact(original,a.astype(original.dtype),f'validation {name} actual')
                time_string=str(z['origin']) if is_ai else str(z['origins'][0])
                if pd.Timestamp(time_string)!=dates[origin]:
                    raise ValueError(f'Validation issue differs for {name}')
                outputs[name]=z['predicted']
        for h in HS:
            point=np.isfinite(a[:,:h])
            joint=point&np.logical_and.reduce([np.isfinite(outputs[k][:,:h]) for k in (*FAMILIES,*AI_FAMILIES)])
            with_base=joint&np.logical_and.reduce([np.isfinite(outputs[k][:,:h]) for k in BASE])
            for name,p in outputs.items():
                pp=p[:,:h].astype(float,copy=False)
                for panel,mask in [('individual',point&np.isfinite(pp)),('all_ten_families',joint),('all_families_plus_baselines',with_base)]:
                    if name in BASE and panel=='all_ten_families':
                        continue
                    all_rows.extend(summary_rows(name,h,a[:,:h],pp,point,mask,names,level,seasonal,panel,
                                                'observed_points',origins,target[:,:h],'validation',label))
            atomic_npz(COMP/'validation'/label[:10]/f'h{h}.npz',origins=origins,stations=names,
                       actual=a[:,:h],target_timestamp=target[:,:h],lead_quarters=np.arange(1,h+1),
                       actual_valid=point,all_ten_families=joint,all_families_plus_baselines=with_base,
                       **{name:p[:,:h] for name,p in outputs.items()})
            pairs={f'{x}__{y}':np.packbits(point&np.isfinite(outputs[x][:,:h])&np.isfinite(outputs[y][:,:h]),
                                         axis=None) for x,y in itertools.combinations(outputs,2)}
            atomic_npz(COMP/'validation'/label[:10]/f'pairwise_points_h{h}.npz',shape=np.array(point.shape),**pairs)
            ver.append(dict(origin=label,horizon=h,observed=int(point.sum()),all_ten=int(joint.sum()),plus_baselines=int(with_base.sum())))
    add_baseline_improvement(pd.DataFrame(all_rows)).to_csv(RESULT/'validation/shared_validation_metrics.csv',index=False)
    pd.DataFrame(ver).to_csv(COMP/'validation/mask_counts.csv',index=False)

def pilot_metrics(clean,dates,names):
    folder=RESULT/'pilot'/FOLDS[1][:10]
    index=dates.get_indexer([pd.Timestamp(FOLDS[1])])[0]
    level,seasonal=scales(clean[:index+1])
    rows=[]
    for file in sorted(folder.glob('*.npz')):
        with np.load(file) as z:
            actual=z['actual']; pred=z['predicted']
            picks=[names.tolist().index(s) for s in z['stations']]
            for h in HS:
                y=actual[:,:h]; p=pred[:,:h]; valid=np.isfinite(y)&np.isfinite(p)
                rows.append(dict(candidate=file.stem,horizon=h,observed=int(np.isfinite(y).sum()),
                                 **stats(y,p,valid,level[picks],seasonal[picks])))
    pd.DataFrame(rows).to_csv(RESULT/'pilot/pilot_metrics.csv',index=False)

def export():
    frozen=load(ROOT/'configs/statistical_model_configurations.json')['families']
    for h in HS:
        with np.load(AI/'comparison/alignment'/f'axes_masks_h{h}.npz') as axes:
            origins=axes['origins']; names=axes['stations']; actual=axes['actual']
        predictions={k:read_pred(INDEP/f'{k}.npz','predicted',len(origins),h) for k in FAMILIES}
        atomic_npz(COMP/'statistical_inputs'/f'h{h}.npz',origins=origins,stations=names,actual=actual,**predictions)
    js(COMP/'statistical_inputs/manifest.json',dict(experiment='lumen_statistical_v1',layout='issue, lead, station',
         horizon_steps=HS,files=[f'h{h}.npz' for h in HS],configurations=frozen,
         note='Weights and fitted state are referenced by the model artifact manifest. Masked predictions are NaN.'))

def performance():
    paths=[*(ROOT/'checkpoints').rglob('*.status.json'),*(ROOT/'models').rglob('*.status.json')]
    records=[load(p) for p in sorted(paths)]
    table=pd.DataFrame(records)
    table.to_csv(RESULT/'statistical_convergence_report.csv',index=False)
    tbl=table.drop(columns=['attempts','traceback'],errors='ignore')
    tbl.to_csv(RESULT/'statistical_training_history.csv',index=False)
    timing=[]
    for family in FAMILIES:
        for path in sorted((INDEP/family).glob('s*.json')):
            row=load(path)
            with np.load(path.with_suffix('.npz')) as z:
                reason=z['reason']
            timing.append(dict(family=family,**row,**{f'{k}_issues':int((reason==k).sum())
                           for k in ('available','insufficient_recent_history','fit_failed','forecast_failed')}))
    times=pd.DataFrame(timing)
    keys=['family','station']
    final=tbl[tbl.stage=='final'].drop(columns=['stage','origin'])
    times.merge(final,on=keys,how='left',validate='one_to_one').to_csv(RESULT/'statistical_computational_metrics.csv',index=False)
    return times

def calculate():
    raw,clean,ticks,dates,names,_=read_dev()
    pilot_metrics(clean,dates,names)
    development_metrics(raw,clean,dates,names)
    table=shared_fy(clean,names)
    timing=performance()
    stat=table[table.model.isin(FAMILIES)]
    stat[(stat.breakdown=='all')&(stat.station=='ALL')].to_csv(RESULT/'statistical_model_metrics.csv',index=False)
    stat[(stat.breakdown=='all')&(stat.station!='ALL')].to_csv(RESULT/'statistical_station_metrics.csv',index=False)
    stat[(stat.breakdown=='all')&(stat.station=='ALL')].to_csv(RESULT/'statistical_horizon_metrics.csv',index=False)
    stat[stat.breakdown=='issue_month'].to_csv(RESULT/'statistical_monthly_metrics.csv',index=False)
    stat[stat.breakdown=='lead'].to_csv(RESULT/'statistical_lead_metrics.csv',index=False)
    stat[stat.breakdown.isin(['demand_period','day_type'])].to_csv(RESULT/'statistical_period_metrics.csv',index=False)
    coverage=stat[(stat.breakdown=='all')&(stat.aggregation=='pooled_points')][[
        'model','horizon_steps','panel','cohort','station','possible_points','eligible_actuals','forecast_valid',
        'individually_available','scored_points','coverage','common_coverage','target_availability','unavailable_forecast_rate']]
    coverage.to_csv(RESULT/'statistical_coverage_report.csv',index=False)
    timing.to_csv(RESULT/'statistical_issue_failures.csv',index=False)

def run_evidence(stage):
    if stage=='all':
        from inference import create_states
        create_states()
    if stage in ('all','export'):
        export()
    if stage in ('all','metrics'):
        calculate()
    if stage in ('all','figures','report'):
        from research_report import render_figures,report,inventory
        if stage in ('all','figures'):
            render_figures()
        if stage in ('all','report'):
            report()
            inventory()

