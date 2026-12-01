"""Generate clean aggregate demand figures and the technical report."""
from agg_common import *
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import matplotlib.dates as mdates

COL=dict(zip(MODELS,plt.get_cmap('tab10').colors))
COL.update({b:c for b,c in zip(BASE,['#515151','#858585','#a8a8a8'])})
LINE={m:('-' if m in MODELS[:5] else '--' if m in MODELS else ':') for m in ALL}
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,
    'axes.grid':True,'grid.alpha':.25,'savefig.dpi':245,'axes.titlesize':11})

def table(n):
    return pd.read_csv(OUT/n)

def save(fig,stem):
    for ext in ('png','svg'):
        fig.savefig(FIG/f'{stem}.{ext}',bbox_inches='tight',facecolor='white')
    plt.close(fig)

def legend(fig,include=MODELS,actual=False):
    handles=[Line2D([0],[0],ls=LINE[m],color=COL[m],label=LABEL[m],lw=1.8) for m in include]
    if actual:
        handles.insert(0,Line2D([0],[0],color='#131d23',label='Observed',lw=2))
    fig.legend(handles=handles,loc='outside lower center',ncol=5,frameon=False,fontsize=8.5)

def profiles():
    a=pd.read_csv(WORK/'aggregate_history.csv',parse_dates=['timestamp']).set_index('timestamp')
    s=a.observed_aggregate_mw
    chunks=s.resample('D').agg(['mean','count'])
    daily=chunks['mean'].where(chunks['count']==96)
    fig,ax=plt.subplots(figsize=(11,3.7),layout='constrained')
    ax.plot(daily.index,daily,color='#247c81',lw=.85)
    ax.axvline(pd.Timestamp('2024-05-01'),color='#595959',ls='--',label='Start of FY2025')
    ax.set(title='Combined recorded demand · daily means from fully observed days',ylabel='Demand (MW)',
           xlabel='Source timestamp')
    ax.legend(frameon=False)
    save(fig,'historical_aggregate_demand')
    x=a.eligible_development_aggregate_mw
    for key,ix,ylab in [('daily',x.index.hour*4+x.index.minute//15,'Time of day'),
                         ('weekly',x.index.dayofweek*96+x.index.hour*4+x.index.minute//15,'Day of week')]:
        data=x.groupby(ix).agg(median='median',lower=lambda v:v.quantile(.25),upper=lambda v:v.quantile(.75))
        fig,ax=plt.subplots(figsize=(10,3.4),layout='constrained')
        ax.fill_between(data.index,data.lower,data.upper,color='#84bac0',alpha=.4,label='25th–75th percentile')
        ax.plot(data.index,data['median'],color='#156f77',label='Median',lw=1.8)
        if key=='weekly':
            ax.set_xticks(np.arange(7)*96,['Mon','Tue','Wed','Thu','Fri','Sat','Sun'])
        else:
            ax.set_xticks(np.arange(0,96,12),[f'{h:02}:00' for h in range(0,24,3)])
        ax.set(title=f'{key.title()} pattern on complete accepted development intervals',xlabel=ylab,ylabel='Demand (MW)')
        ax.legend(frameon=False)
        save(fig,key+'_aggregate_pattern')

def archived_curves():
    with np.load(ROOT/'aggregated_forecast_predictions.npz',allow_pickle=False) as z:
        for h in H:
            key=f'fy2025_h{h}__'
            eligible=z[key+'matched_all_13']
            i=np.flatnonzero(eligible.all(axis=1))[0]
            y=z[key+'actual_mw'][i]
            p=z[key+'predicted_mw'][:,i]
            timestamp=pd.to_datetime(z[key+'target_timestamp'][i])
            issue=str(z[key+'origins'][i])
            fig,ax=plt.subplots(figsize=(10.7,4.1),layout='constrained')
            for model,v in zip(ALL,p):
                ax.plot(timestamp,v,ls=LINE[model],color=COL[model],lw=1.2)
            ax.plot(timestamp,y,color='#131d23',lw=2.35)
            ax.xaxis.set_major_formatter(mdates.DateFormatter('%d %b %H:%M'))
            ax.tick_params(axis='x',rotation=20)
            ax.set(title=f'{HT[h]} · archived forecast issued {issue}',ylabel='Demand (MW)',xlabel='Target timestamp')
            legend(fig,ALL,True)
            save(fig,f'archived_forecast_h{h}')

def bars_metrics(t):
    for col,unit in [('mae_mw','MAE (MW)'),('rmse_mw','RMSE (MW)'),('wape_pct','WAPE (%)')]:
        fig,axes=plt.subplots(1,3,figsize=(12.4,5.0),layout='constrained',sharey=True)
        for h,ax in zip(H,axes):
            d=t[t.horizon_steps==h].set_index('model').reindex(ALL)
            ix=np.arange(len(d))
            ax.barh(ix,d[col],color=[COL[m] for m in ALL],height=.65)
            ax.set_yticks(ix,[LABEL[m] for m in ALL])
            ax.set(title=HT[h],xlabel=unit)
        axes[0].invert_yaxis(); fig.suptitle('FY2025 fixed 31-station aggregate, identical support for all models and baselines')
        save(fig,'aggregate_'+col)

def comparison(t,rel,mon,peak,cancel):
    fig,axes=plt.subplots(1,3,figsize=(12.6,4.6),layout='constrained',sharey=True)
    for h,ax in zip(H,axes):
        d=rel[rel.horizon_steps==h].set_index('model').reindex(MODELS)
        y=np.arange(len(d))
        ax.barh(y-.17,d.individual_pooled_wape_pct,height=.34,color='#71949f',label='Pooled station WAPE')
        ax.barh(y+.17,d.aggregate_wape_pct,height=.34,color='#c17749',label='Aggregate WAPE')
        ax.set_yticks(y,[LABEL[m] for m in MODELS])
        ax.set(title=HT[h],xlabel='WAPE (%)')
    axes[0].invert_yaxis(); axes[-1].legend(frameon=False,fontsize=8)
    save(fig,'individual_vs_aggregate_wape')
    fig,axes=plt.subplots(1,3,figsize=(13.5,4.4),layout='constrained')
    for h,ax in zip(H,axes):
        d=mon[mon.horizon_steps==h]
        for m in MODELS:
            q=d[d.model==m].sort_values('issue_month')
            ax.plot(q.issue_month,q.mae_mw,color=COL[m],ls=LINE[m],lw=1.25)
        ax.set(title=HT[h],xlabel='Issue month',ylabel='MAE (MW)')
        ax.tick_params(axis='x',rotation=65,labelsize=8)
    legend(fig); save(fig,'monthly_aggregate_mae')
    fig,axes=plt.subplots(1,3,figsize=(12.9,4.6),layout='constrained')
    fields=[('peak_magnitude_mae_mw','Peak magnitude MAE (MW)'),('peak_timing_mae_hours','Peak timing MAE (h)'),
            ('peak_underprediction_pct','Peak underprediction (%)')]
    for ax,(field,units) in zip(axes,fields):
        for m in MODELS:
            s=peak[peak.model==m].set_index('horizon_steps').loc[list(H)]
            ax.plot(range(3),s[field],ls=LINE[m],marker='o',ms=3,lw=1.3,color=COL[m])
        ax.set_xticks(range(3),[HT[h] for h in H])
        ax.set_ylabel(units)
    legend(fig); fig.suptitle('Coincident peak of the summed demand, complete matched curves')
    save(fig,'aggregate_peak_performance')
    fig,axes=plt.subplots(1,3,figsize=(12.6,4.6),layout='constrained')
    for h,ax in zip(H,axes):
        d=cancel[cancel.horizon_steps==h]
        for m in MODELS:
            row=d[d.model==m].iloc[0]
            ax.scatter(row.mean_pairwise_station_error_correlation,100*row.cancellation_ratio,color=COL[m],s=33)
        ax.set(title=HT[h],xlabel='Mean station-error Pearson r',ylabel='Absolute error cancelled (%)')
    legend(fig); save(fig,'error_cancellation')
    with np.load(OUT/'error_correlations.npz',allow_pickle=False) as z:
        for h in H:
            fig,axes=plt.subplots(2,5,figsize=(14,6),layout='constrained')
            for m,ax in zip(MODELS,axes.ravel()):
                im=ax.imshow(z[f'h{h}__{m}'],cmap='RdBu_r',vmin=-1,vmax=1)
                ax.set_xticks([0,10,20,30],['S01','S11','S21','S31'],fontsize=7)
                ax.set_yticks([0,10,20,30],['S01','S11','S21','S31'],fontsize=7)
                ax.set_title(LABEL[m]);ax.grid(False)
            fig.colorbar(im,ax=axes,label='Pearson correlation of matched station errors',shrink=.83)
            fig.suptitle(f'{HT[h]} · fixed 31-station matched points')
            save(fig,f'station_error_correlations_h{h}')
    fig,axes=plt.subplots(1,3,figsize=(13,4.8),layout='constrained',sharey=True)
    for h,ax in zip(H,axes):
        d=t[(t.horizon_steps==h)&t.model.isin(MODELS)].set_index('model').reindex(MODELS)
        y=np.arange(len(d))
        for i,(k,marker) in enumerate(zip(BASE,['o','s','^'])):
            ax.scatter(d[f'{k}_mae_improvement_pct'],y+.19*(i-1),s=25,marker=marker,label=LABEL[k])
        ax.axvline(0,color='#535353',lw=.8)
        ax.set_yticks(y,[LABEL[m] for m in MODELS])
        ax.set(title=HT[h],xlabel='MAE improvement (%)')
    axes[0].invert_yaxis(); axes[-1].legend(frameon=False,fontsize=8)
    save(fig,'aggregate_improvement_vs_baselines')

def monday():
    actual=table('monday_demonstration_predictions.csv')
    hist=table('monday_demonstration_history.csv')
    meta=json.loads(load_json(OUT/'monday_manifest.json'))
    t=pd.to_datetime(actual.timestamp)
    fig,axes=plt.subplots(2,1,figsize=(10.8,6),layout='constrained')
    axes[0].plot(pd.to_datetime(hist.timestamp),hist.historical_actual_mw,color='#247c81',lw=1)
    axes[0].set(title='Seven days of observed history available before issue',ylabel='Demand (MW)')
    axes[0].xaxis.set_major_formatter(mdates.DateFormatter('%d %b'))
    for model in MODELS:
        axes[1].plot(t,actual[model],color=COL[model],ls=LINE[model],lw=1.2)
    axes[1].plot(t,actual.actual_mw,color='#131d23',lw=2.4)
    axes[1].set(title=f'Monday target window · issued {meta["issue"]}',ylabel='Demand (MW)',xlabel='Source timestamp')
    axes[1].xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
    legend(fig,MODELS,True)
    fig.suptitle('Monday midnight forecast demonstration')
    save(fig,'monday_frozen_forecasts')

def md(frame):
    q=frame.copy()
    for c in q.select_dtypes(include='number'):
        q[c]=q[c].map(lambda v:f'{v:,.3f}' if pd.notna(v) else '—')
    return '\n'.join(['| '+' | '.join(str(x) for x in q.columns)+' |',
        '| '+' | '.join(['---']*len(q.columns))+' |',*['| '+' | '.join(str(x) for x in r)+' |' for r in q.itertuples(index=False,name=None)]])

def report(t,rel,peak,cancel):
    coverage=table('aggregated_coverage_report.csv')
    test=coverage[coverage.stage=='FY2025']
    support=test.groupby('horizon_steps',as_index=False)[['scheduled_origins','possible_points','eligible_actual_points','matched_13_scored_points','matched_ten_scored_points']].first()
    support['excluded_missing_actual']=support.possible_points-support.eligible_actual_points
    support['excluded_missing_at_least_one_forecast']=support.eligible_actual_points-support.matched_13_scored_points
    mask_c=peak.groupby('horizon_steps',as_index=False).complete_peak_curves.first()
    support=support.merge(mask_c,on='horizon_steps')
    perf=t[['horizon_steps','model','mae_mw','rmse_mw','wape_pct','bias_mw','mase']].copy()
    perf['model']=perf.model.map(LABEL)
    rank=rel[rel.model.isin(MODELS)]
    rows=[]
    for h,s in rank.groupby('horizon_steps'):
        a=s.loc[s.retrospective_individual_rank_within_ten==1]
        b=s.loc[s.retrospective_aggregate_rank_within_ten==1]
        rows.append(dict(horizon=HT[h],individual_lowest_WAPE=', '.join(a.model.map(LABEL)),
                     lowest_individual_WAPE_pct=a.individual_pooled_wape_pct.iloc[0],
                     aggregate_lowest_WAPE=', '.join(b.model.map(LABEL)),
                     lowest_aggregate_WAPE_pct=b.aggregate_wape_pct.iloc[0],
                     changed_ranks=int((s.retrospective_individual_rank_within_ten!=s.retrospective_aggregate_rank_within_ten).sum()),
                     min_cancel_pct=100*s.cancellation_ratio.min(),max_cancel_pct=100*s.cancellation_ratio.max()))
    ranks=pd.DataFrame(rows)
    ds=table('aggregated_model_metrics.csv')
    d=ds[(ds.stage=='development')&(ds.panel=='matched_all_13')&(ds.model=='ets')]
    dev=d.pivot(index='fold',columns='horizon_steps',values='scored_points').reset_index()
    scale=table('aggregate_development_scales.csv').iloc[0]
    monday_meta=json.loads(load_json(OUT/'monday_manifest.json'))
    monday_metrics=table('monday_demonstration_metrics.csv')[['model','mae_mw','rmse_mw','wape_pct','bias_mw','peak_magnitude_mae_mw','peak_timing_mae_hours']]
    monday_metrics['model']=monday_metrics.model.map(LABEL)
    names=table('station_scope.csv')
    volt=names.voltage_suffix.value_counts().to_dict()
    with np.load(STAT/'comparison/fy2025/masks_h96.npz',allow_pickle=False) as axes:
        stamp=pd.to_datetime(axes['origins'].tolist())
    sunday_count=int(((stamp.dayofweek==6)&(stamp.hour==23)&(stamp.minute==45)).sum())
    text=f"""# LUMEN bottom-up aggregated demand forecasting

## Scope and electrical interpretation

This experiment sums the original 31 individual station forecasts for ten model families and three baselines. It measures the **combined recorded demand of the 31 selected Ausgrid zone substations** in MW. The original 15-minute grid and forecasts are used without retraining.

The archived station identifiers have these primary/secondary voltage suffixes: {volt}. All selected identifiers indicate an 11 kV secondary. Ausgrid describes its published zone dataset as interval measurements at the boundary between sub-transmission and distribution. The differing primary voltage labels do not establish a metering hierarchy among these 31. The delivered CSV/NPZ metadata identify stations and demand measurements. The public planning portal provides infrastructure layers, but the available evidence does not establish historical connectivity, switching state, metering boundaries or any overlap for these 31 throughout the evaluation period. Upstream/downstream overlap cannot be verified or ruled out. This subtotal is not a total for the full Ausgrid network or a certified electrically non-overlapping load sum.

Sources: [Ausgrid distribution zone substation data](https://www.ausgrid.com.au/about-us/about-ausgrid/research-data-sets/distribution-zone-substation-data), [Ausgrid planning report and mapping access](https://www.ausgrid.com.au/about-us/regulation-and-compliance/network-planning/dtapr), [Ausgrid voltage classes](https://www.ausgrid.com.au/asp-and-contractors/technical-document-library/ns210). See [station scope](tables/station_scope.csv) for original names.

## Alignment, eligibility and denominators

The original AI and statistical comparison manifests supplied the exact issue timestamps and station order. For every horizon, the original 15-minute leads and target timestamps were checked against the canonical grid. Observed values and missing masks matched the saved arrays, allowing for the original AI storage precision. A forecast sum is calculated only where all 31 predictions are finite. An actual sum is calculated only where all 31 original observations are finite. Negative readings remain signed, and missing values are excluded from totals and scores.

The primary panel requires a complete actual and all 13 complete forecasts at the same issue and lead, so every baseline comparison uses identical support. A second panel requires the ten families only. Both masks were independently reconstructed and checked against the station masks. Per-family coverage and reasons for unavailable totals appear separately. Counts are forecast points, so overlapping curves can contain the same target timestamp.

{md(support)}

Aggregate MASE uses the mean absolute lag-96 change between quality-accepted complete development totals, fixed for FY2025. The scale is **{scale.mase_lag96_scale_mw:.3f} MW** from {int(scale.naive_lag96_pairs):,} eligible pairs. NRMSE divides aggregate RMSE by mean absolute aggregate demand in that same eligible development history, **{scale.mean_absolute_training_mw:.3f} MW**. Validation refits neither the models nor the scales on subsequent observations: each scale uses data through its own issue only. MAPE uses positive actual totals above 0.000001 MW; WAPE uses total absolute error over total absolute actual demand. Undefined denominators and empty evaluations are blank. Bias is forecast minus actual. R² uses the observed aggregate mean on the corresponding scoring mask.

![Historical total](figures/historical_aggregate_demand.png)
![Daily pattern](figures/daily_aggregate_pattern.png)
![Weekly pattern](figures/weekly_aggregate_pattern.png)

## Independent FY2025 results

{md(perf)}

These are retrospective descriptive estimates. Model-family rankings use FY2025 and do not establish a final deployment choice. Model MAE improvement is computed on the shared 13-member mask, relative to each baseline separately. The monthly table groups by issue month and records support so an incomplete month can be identified.

![Hour forecasts](figures/archived_forecast_h4.png)
![Day forecasts](figures/archived_forecast_h96.png)
![Week forecasts](figures/archived_forecast_h672.png)
![Aggregate MAE](figures/aggregate_mae_mw.png)
![Aggregate RMSE](figures/aggregate_rmse_mw.png)
![Aggregate WAPE](figures/aggregate_wape_pct.png)
![Baseline comparison](figures/aggregate_improvement_vs_baselines.png)
![Monthly results](figures/monthly_aggregate_mae.png)

## Station versus aggregate error

Station-pooled WAPE and aggregate WAPE are computed on exactly the same issue/lead rows with 31 matched stations. The former uses sum of absolute station errors divided by sum of absolute station actuals. The latter takes absolute errors and denominators after combining station totals. The cancellation ratio, which uses no demand denominator, is one minus the sum of absolute aggregate errors divided by the sum of absolute station errors. The absolute-error sums combine MW terms over scored points and are not energy units. The error correlation matrix uses Pearson correlation between paired station error series; overlapping forecast points make these descriptive estimates.

{md(ranks)}

Rank changes use pooled WAPE on the same complete support. They reflect both error differences and which station errors offset each other. Differences in MW between a whole aggregate and an average station are not compared as like units of performance. Signed aggregate bias, fractions and sums of positive and negative errors, and all error correlations are retained. The cancellation ratio is not a significance test.

![Relative station versus aggregate performance](figures/individual_vs_aggregate_wape.png)
![Cancellation and error correlation](figures/error_cancellation.png)
![Hour error correlations](figures/station_error_correlations_h4.png)
![Day error correlations](figures/station_error_correlations_h96.png)
![Week error correlations](figures/station_error_correlations_h672.png)

## Coincident peak and development folds

Peak calculations use only forecasts with every target lead scored in the primary matched panel. They compare the maximum of each already summed curve. Recorded quantities include absolute magnitude error, timing error in hours, signed peak bias, underprediction frequency, mean shortfall across all curves, mean shortfall when underpredicting, and mean shortfall at the actual peak time. The earliest occurrence breaks a tie. Point estimates for a horizon still include eligible points on incomplete curves, so peak support can be substantially smaller.

![Peak performance](figures/aggregate_peak_performance.png)

Development uses each of the four saved approved issues. These are the primary scored point counts, shared across all participants:

{md(dev)}

## Monday demonstration

- Forecast issue: **{monday_meta['issue']}**.
- Displayed target interval: **{monday_meta['target_start']} through {monday_meta['target_end']}**. This is a full 96 quarter-hour Monday.
- The original next-day schedule has **{sunday_count}** Sunday 23:45 issues. Mode: **{monday_meta['mode']}**.
- The display uses the earliest Monday with complete 31-station actuals and a fully observed preceding seven-day history. This is a coverage filter selected for display. No forecast errors were used to choose the date.
- The forecasts use only accepted inputs available through issue. When labelled additional frozen inference, this example is excluded from all original FY2025 summary metrics. The canonical source uses wall-clock timestamps, with no time zone conversion in this study.

{md(monday_metrics)}

![Monday curves](figures/monday_frozen_forecasts.png)

## Reproduction and files

The notebook uses a compact exact slice of an original saved 96-step issue from all participants. It computes the 31-station sum, shared mask, metrics, comparison and coincident peak from those observed and predicted station arrays. Its final cells can read the full summary evidence and full aggregate archive when available. The large aggregate forecast archive is a separate deliverable. Full station-level arrays remain in the original AI and statistical workspaces. See README.md for execution order and the input integrity list for hashes. No model tuning or final deployment decision is part of this analysis.
"""
    (ROOT/'aggregated_forecasting_report.md').write_text(text,encoding='utf8')

def main():
    t=table('aggregated_horizon_metrics.csv')
    rel=table('individual_vs_aggregate_comparison.csv')
    mon=table('aggregated_monthly_metrics.csv')
    peak=table('aggregated_peak_demand_metrics.csv')
    cancel=table('error_cancellation_analysis.csv')
    profiles()
    archived_curves()
    bars_metrics(t)
    comparison(t,rel,mon,peak,cancel)
    monday()
    report(t,rel,peak,cancel)
    print('Figures and aggregation report written',flush=True)
if __name__=='__main__':
    main()

