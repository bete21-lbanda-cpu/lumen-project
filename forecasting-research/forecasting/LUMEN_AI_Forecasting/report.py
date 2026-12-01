"""Generate figures and a technical report from completed experiment artifacts."""
import json
from pathlib import Path

import experiment as e
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

R=e.ROOT
LABEL=dict(extra_trees='Extra Trees',random_forest='Random Forest',xgboost='XGBoost',
           lstm='LSTM',transformer='Transformer',persistence='Persistence',
           daily_naive='Daily seasonal',weekly_naive='Weekly seasonal')
plt.rcParams.update({'figure.dpi':120,'savefig.dpi':240,'axes.spines.top':False,
                     'axes.spines.right':False,'axes.grid':True,'grid.alpha':.23})

def figure(fig,name):
    for ext in ('png','svg'):
        fig.savefig(R/'figures'/f'{name}.{ext}',bbox_inches='tight')
    plt.close(fig)

def markdown(frame):
    shown=frame.copy()
    for col in shown.select_dtypes(include='number'):
        shown[col]=shown[col].map(lambda x: '—' if pd.isna(x) else f'{x:,.3f}')
    return '\n'.join(['| '+' | '.join(map(str,shown.columns))+' |',
                      '| '+' | '.join(['---']*len(shown.columns))+' |',
                      *['| '+' | '.join(map(str,row))+' |' for row in shown.itertuples(index=False,name=None)]])

def generate():
    (R/'figures').mkdir(exist_ok=True)
    (R/'reports').mkdir(exist_ok=True)
    root=R/'results/independent_test'
    spec=json.loads((R/'configs/frozen.json').read_text())
    audit=json.loads((R/'results/data_quality/audit_with_test.json').read_text())
    schedule_path=root/'statistical_schedule_check.json'
    checks=json.loads(schedule_path.read_text()) if schedule_path.exists() else {}
    alignment=('The saved statistical issue arrays were checked against the AI schedule at all three horizons. '
               'The origins matched exactly.' if len(checks)==3 and all(c.get('exact_origin_match') for c in checks.values())
               else 'The schedule is taken from the available statistical runner. Check the saved alignment diagnostics for artifact availability.')
    test=pd.read_csv(root/'metrics.csv')
    val=pd.read_csv(R/'results/validation/metrics.csv')
    pilot=pd.read_csv(R/'results/pilot/metrics.csv')
    metadata={n:json.loads((R/'models'/n/'metadata.json').read_text()) for n in e.NAMES}
    timing={n:json.loads((root/(n+'.json')).read_text()) for n in e.NAMES}
    own=test[(test.station=='ALL')&(test.month=='all')&(test.cohort=='own')]
    common=test[(test.station=='ALL')&(test.month=='all')&(test.cohort=='common')]
    selected=[f"{n}_{spec['models'][n]['candidate']}" for n in e.NAMES]
    cv=val[(val.station=='ALL')&(val.cohort=='ai_common')&val.model.isin(selected)]
    by_cv=cv.groupby(['horizon','model'],as_index=False).mae.mean()
    cv = cv.copy()
    cv['family'] = cv.model.str.rsplit('_',n=1).str[0]
    candidate_summary=pd.DataFrame([dict(model=LABEL[name],candidate=selection['candidate'],
            mean_validation_mae_mw=selection['mean_validation_mae'],refit_rounds=selection['rounds'])
            for name,selection in spec['models'].items()])
    screened=json.loads((R/'configs/screening.json').read_text())['models']
    screen_table=pd.DataFrame([dict(model=LABEL[name],**row,selected=row['candidate']==entry['selected'])
                               for name,entry in screened.items() for row in entry['candidates']])
    highest_cost=screen_table.loc[screen_table.fit_seconds.idxmax()]
    fig,axes=plt.subplots(1,3,figsize=(12,3.1),layout='constrained')
    dq=R/'results/data_quality'
    focus=['Narrabeen 33_11kV','Strathfield South 132_11kV']
    for ax,label in zip(axes,('daily','weekly','monthly')):
        x=pd.read_csv(dq/f'development_{label}_profiles.csv',index_col=0)
        for name in focus:
            ax.plot(x.index,x[name],label=name.split(' 1')[0].split(' 3')[0])
        ax.set(xlabel={'daily':'Quarter-hour of day','weekly':'Quarter-hour of week','monthly':'Month'}[label],
               ylabel='Mean demand (MW)',title=f'Development {label} profile')
    axes[0].legend(frameon=False,fontsize=8)
    figure(fig,'historical_profiles')
    for metric,unit in [('mae','MW'),('rmse','MW'),('wape','%')]:
        wide=common.pivot(index='horizon',columns='model',values=metric).rename(columns=LABEL)
        ax=wide.plot.bar(figsize=(10,4),width=.85,rot=0)
        ax.set(xlabel='Forecast steps (15 minutes each)',ylabel=f'{metric.upper()} ({unit})',
               title=f'FY2025 {metric.upper()} on common observations')
        ax.legend(ncol=3,frameon=False,fontsize=8)
        figure(ax.figure,metric+'_comparison')
    for h in e.HORIZONS:
        with np.load(root/(e.NAMES[0]+'.npz')) as z:
            actual=z['actual'][:,:h]
            valid=np.isfinite(actual).all(axis=1)
            for name in e.NAMES:
                with np.load(root/(name+'.npz')) as candidate:
                    valid &= np.isfinite(candidate['predicted'][:,:h]).all(axis=1)
            eligible=np.argwhere(valid)
            i,s=eligible[0]
            start=pd.Timestamp(str(z['origins'][i]))
            station=str(z['stations'][s])
            x=start+pd.to_timedelta(15*np.arange(1,h+1),unit='min')
            fig,ax=plt.subplots(figsize=(10,3.4),layout='constrained')
            ax.plot(x,actual[i,:,s],label='Observed',lw=1.8)
            for name in e.NAMES:
                with np.load(root/(name+'.npz')) as candidate:
                    ax.plot(x,candidate['predicted'][i,:h,s],label=LABEL[name],lw=1.2)
            ax.set(title=f'{station} | {h} steps from {start}',ylabel='Demand (MW)',xlabel='Target timestamp')
            ax.legend(frameon=False)
            figure(fig,f'actual_forecast_{h}')
    stations=test[(test.station!='ALL')&(test.month=='all')&(test.cohort=='common')&test.model.isin(e.NAMES)]
    fig,axes=plt.subplots(1,3,figsize=(13,8),sharey=True,layout='constrained')
    scale=stations.mae.quantile(.98)
    for ax,h in zip(axes,e.HORIZONS):
        grid=stations[stations.horizon==h].pivot(index='station',columns='model',values='mae')
        im=ax.imshow(grid.to_numpy(),aspect='auto',vmin=0,vmax=scale,cmap='viridis')
        ax.set_xticks(range(len(grid.columns)),[LABEL[k] for k in grid.columns],rotation=45,ha='right')
        ax.set_yticks(range(len(grid.index)),grid.index,fontsize=7)
        ax.set_title(f'{h} steps')
    fig.colorbar(im,ax=axes,label='MAE (MW)')
    figure(fig,'station_error_heatmap')
    fig,axes=plt.subplots(1,3,figsize=(13,3.3),layout='constrained')
    monthly=test[(test.station=='ALL')&(test.month!='all')&(test.cohort=='common')&test.model.isin(e.NAMES)]
    for h,ax in zip(e.HORIZONS,axes):
        for name,g in monthly[monthly.horizon==h].groupby('model'):
            ax.plot(g.month,g.mae,label=LABEL[name])
        ax.set(title=f'{h} steps',ylabel='MAE (MW)')
        ax.tick_params(axis='x',rotation=65,labelsize=7)
    axes[0].legend(frameon=False,fontsize=7)
    figure(fig,'monthly_mae')
    fig,axes=plt.subplots(1,3,figsize=(13,3.1),layout='constrained')
    for name in e.NAMES:
        with np.load(root/(name+'.npz')) as z:
            errors=z['error']
            for h,ax in zip(e.HORIZONS,axes):
                values=errors[:,:h].ravel()
                values=values[np.isfinite(values)]
                counts,bins=np.histogram(values,bins=80,range=(-15,15),density=True)
                ax.stairs(counts,bins,label=LABEL[name])
                ax.set(title=f'{h} steps',xlabel='Forecast minus actual (MW)',ylabel='Density')
    axes[0].legend(frameon=False,fontsize=7)
    figure(fig,'error_distribution')
    for name in ('lstm','transformer'):
        fig,ax=plt.subplots(figsize=(8,3.5),layout='constrained')
        for stamp in e.FOLDS:
            row=json.loads((R/'results/validation'/stamp[:10]/f"{name}_{spec['models'][name]['candidate']}.json").read_text())
            loss=pd.DataFrame(row['loss'])
            x=np.arange(1,len(loss)+1)
            line=ax.plot(x,loss.training_loss,label=stamp[:10]+' training')[0]
            ax.plot(x,loss.validation_loss,'--',color=line.get_color(),label=stamp[:10]+' inner validation')
        ax.set(xlabel='Epoch',ylabel='Scaled masked MAE',title=LABEL[name]+' convergence')
        ax.legend(frameon=False,fontsize=7,ncol=2)
        figure(fig,name+'_loss')
    runtime=pd.DataFrame([dict(model=LABEL[n],fit_seconds=metadata[n]['training_seconds'],
                              inference_ms_per_issue=timing[n]['seconds_per_origin']*1000,
                              model_mb=metadata[n]['model_bytes']/2**20,
                              peak_process_ram_mb=timing[n]['peak_process_rss_mb'],
                              device=metadata[n]['device']) for n in e.NAMES])
    runtime.to_csv(R/'results/runtime.csv',index=False)
    fig,axes=plt.subplots(1,2,figsize=(10,3.5),layout='constrained')
    for ax,column,unit in zip(axes,['fit_seconds','inference_ms_per_issue'],['Training seconds','Milliseconds per 31-station issue']):
        ax.barh(runtime.model,runtime[column])
        ax.set_xlabel(unit)
    figure(fig,'runtime')
    perf=common[common.model.isin(e.NAMES)].groupby(['horizon','model']).persistence_improvement_pct.first().unstack().rename(columns=LABEL)
    ax=perf.plot.bar(figsize=(10,4),rot=0)
    ax.set(xlabel='Forecast steps',ylabel='MAE reduction (%)',title='Improvement over persistence on common FY2025 points')
    ax.axhline(0,color='black',lw=.8)
    figure(ax.figure,'baseline_improvement')
    september_week=cv[(cv.origin==e.FOLDS[1])&(cv.horizon==672)][['family','mae','coverage']].rename(columns={'mae':'MAE (MW)'})
    september_week['family']=september_week.family.map(LABEL)
    host=audit['hardware']
    gpu=', '.join(str(x.get('DriverDesc','Unknown')) for x in host.get('display_devices',[])) or 'Unidentified'
    ram=host.get('total_ram_bytes',0)/2**30
    free=host.get('free_storage_bytes',0)/2**30
    packages=pd.DataFrame(host['versions'].items(),columns=['Package','Version'])
    pilot_comparison=R/'results/pilot/station_specific_comparison.csv'
    if pilot_comparison.exists():
        local=pd.read_csv(pilot_comparison)
        local=local[local.matched_points>0]
        station_comparison=(
            'A September pilot compared pooled Extra Trees with four single-station Extra Trees fits. '
            'The local fits each used 300 sampled histories. This small comparison informs the trade-off '
            'between pooling and fitting separate artifacts.\n\n'+markdown(local)
        ) if len(local) else 'The local-versus-pooled pilot had no jointly scoreable targets at the fixed issue.'
    else:
        station_comparison='Separate station models were considered on data sufficiency and resource grounds.'
    report=f"""# LUMEN AI load forecasting

## Scope and evidence

Forecast 15-minute demand for each of 31 Ausgrid substations and assess whether five AI approaches improve on historical reference forecasts. Each model produces one 672-step path. The first 4 and 96 steps are the hour and day forecasts.

All five AI families are retained for a separate comparison with the five statistical families. The development screen fixed one configuration within each family before FY2025. The frozen records preserve that chronology. This report documents the experiment and leaves model selection to the comparative investigation.

## Data, audit and preprocessing

{markdown(pd.DataFrame.from_dict(audit['periods'],orient='index').reset_index().drop(columns='shape'))}

The canonical archives are aligned by station name and use a continuous 15-minute grid in MW. The audit records SHA-256 hashes of the canonical archives, quality registry and original source ZIPs. See the per-station audit for negative observations, long gaps, leading gaps and quantiles. The fit view excludes {audit['quarantined_development_cells']:,} finite development cells flagged by the existing repeat-block registry. Strathfield South contributes only after records begin. Zero plus a mask encodes unavailable features, with no reconstructed readings. Observed negatives are retained and evaluation targets are never filled.

![Historical profiles](../figures/historical_profiles.png)

## Model design

The three global tree models use station one-hot indicators, normalized lags, trailing means, standard deviations, extrema, demand changes, future calendar and lead, and daily and weekly history aligned to the requested lead. Each predicts one lead directly and can be called across all 672 leads. Training samples include all four short leads and randomly sampled longer leads.

The LSTM and Transformer use tokens containing eight consecutive demand readings, eight validity masks and historical time encodings. The LSTM reads these sequentially. The Transformer uses learned positions, four attention heads and feedforward blocks. Both use a station embedding and predict a full residual path over an observed historical seasonal template. Future calendar features are known at issue time. Global models pool training observations and preserve station identity and station-specific median absolute demand scaling.

{station_comparison}

## Pilot and expanding windows

The September 2023 pilot used {', '.join(json.loads((R/'results/pilot/stations.json').read_text()))}. See the pilot predictions and runtime metadata in the results folder. At this issue the preceding 24 hours had no observed readings for any station. The weekly input gate preserves the fixed issue and leaves persistence and daily reference forecasts unavailable where their source observations are missing.

Full validation used {', '.join(e.FOLDS)}. Training targets and fitted scales were restricted to each outer fitting window. Neural and XGBoost early stopping used a chronological split inside that window. Two configurations per family were screened at the June origin. The June next-hour and next-day actuals were entirely missing, so only its weekly curve could be scored. The fastest configuration within 5% of each family's lowest available common AI MAE was carried into the three remaining folds. Mean development scores use three scoreable origins for the hour and day and four for the week. Validation used up to 4,200 sampled origin-station pairs per configuration and final refits used up to 9,000. Sampling covers the eligible fitting period and bounds CPU and RAM use.

{markdown(by_cv)}

{markdown(candidate_summary)}

{markdown(screen_table)}

### September coverage stress case

This origin tests forecast behavior after a full day without updates. The week scores below show how each model handles masked history. The neural decoder falls back to an older seasonal template or trailing mean where its primary reference is unavailable. The table measures the resulting performance on common AI targets.

{markdown(september_week)}

![LSTM losses](../figures/lstm_loss.png)

![Transformer losses](../figures/transformer_loss.png)

## Independent FY2025 test

The final models were fitted through 30 April 2024. Only after configurations were frozen and refits saved did the runner open FY2025. The schedule includes the development endpoint and one rotating-hour issue each calendar day. Each metric table trims origins at the end of each horizon. {alignment} Predictions use only data at or before each issue. Point scoring uses original finite targets and compares all methods on a common mask. The statistical experiment additionally applies complete-curve and quality-cohort filters, so the published tables require a shared scoring mask for direct numerical comparison.

WAPE divides total absolute error by total absolute actual demand when above 0.000001 MW. MAPE uses actuals greater than 0.000001 MW. Bias is forecast minus actual. Coverage is scored points divided by observed target points. Peak magnitude, underforecast and timing use complete curves. Monthly groupings use issue month.

{markdown(common[['horizon','model','valid_predictions','mae','rmse','wape','mape','bias','persistence_improvement_pct','daily_naive_improvement_pct','weekly_naive_improvement_pct']])}

The results above use the original AI experiment scoring masks. The separate shared scoring export defines the keys, eligibility and aggregation for comparing AI and statistical forecasts. Keep the original scores as evidence of each experiment's individual protocol.

### Individual coverage and peak demand

{markdown(own[own.model.isin(e.NAMES)][['horizon','model','coverage','complete_peak_curves','peak_mae','peak_underforecast','peak_timing_hours']])}

![Next hour](../figures/actual_forecast_4.png)

![Next day](../figures/actual_forecast_96.png)

![Next week](../figures/actual_forecast_672.png)

![Station heatmap](../figures/station_error_heatmap.png)

![Monthly MAE](../figures/monthly_mae.png)

![Error distribution](../figures/error_distribution.png)

## Engineering performance

The host used an {host['cpu']} with {host.get('physical_cores')} physical cores, {host['logical_cpus']} logical processors and {ram:.1f} GiB RAM. Free storage at the audit was {free:.1f} GiB. The display device was {gpu}. CUDA availability was {host['cuda_available']}. No dedicated CUDA memory was available. Python {host['python'].split()[0]} ran with a two-thread training limit.

{markdown(packages)}

{markdown(runtime)}

The most expensive screened setting was **{highest_cost['model']} candidate {highest_cost['candidate']}** at {highest_cost['fit_seconds']:.1f} seconds in the June fold. The memory figure is process-wide peak resident RAM and includes preparation and earlier work in the same run. GPU and CUDA availability and the exact software versions are in the audit JSON. Timings are for this host. Forecasts may miss abrupt changes, high demand or shifts in seasonal patterns, especially at longer leads. Sparse histories reduce issue coverage. These observations describe the Ausgrid data.

## Artifact reuse and reproduction

All five final artifacts include fitted scales, architecture or feature metadata, station names and issue rules. Each passed a save/reload forecast comparison. See the README for independent inference and the master runner. For comparisons against ETS, ARIMA, SARIMA, SARIMAX or Prophet, use shared origins, station data, input availability, target masks and metrics. The existing statistical numbers use different scoring eligibility.

Figures are available in PNG and SVG. Independent prediction archives store the model name, station, origin, relative target time, actual, prediction, error and eligibility.
"""
    (R/'reports/technical_report.md').write_text(report,encoding='utf-8')


