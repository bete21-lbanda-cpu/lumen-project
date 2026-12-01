"""Generate neutral charts and research report from preserved evidence."""
from common import *
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

RESULT=ROOT/'results'
INDEP=RESULT/'independent_test'
COMP=ROOT/'comparison'
LABEL={**dict(zip(FAMILIES,('ETS','ARIMA','SARIMA','SARIMAX','Prophet'))),
       'persistence':'Persistence','daily_naive':'Daily seasonal','weekly_naive':'Weekly seasonal'}
COLORS=dict(zip(FAMILIES,('#127c80','#9757a4','#dc7433','#375b97','#ba4e5f')))
plt.rcParams.update({'axes.spines.right':False,'axes.spines.top':False,'axes.grid':True,
                     'grid.alpha':.24,'font.size':10,'savefig.dpi':230})

def figsave(fig,stem):
    for ext in ('png','svg'):
        fig.savefig(ROOT/'figures'/f'{stem}.{ext}',bbox_inches='tight')
    plt.close(fig)

def curves(h):
    with np.load(COMP/'fy2025'/f'masks_h{h}.npz') as z:
        mask=z['all_ten_families__complete_observed_curves'].all(axis=1)
        if not mask.any():
            mask=np.logical_and.reduce([z[f'{k}_available'].all(axis=1) for k in FAMILIES])&z['observed_complete']
        loc=np.argwhere(mask)
        if not len(loc):
            loc=np.argwhere(z['finite_actual'].any(axis=1))
        i,j=loc[0]
        actual=z['actual'][i,:,j]
        target=pd.to_datetime(z['target_timestamp'][i])
        origin=str(z['origins'][i])
        name=str(z['stations'][j])
    fig,ax=plt.subplots(figsize=(10,3.7),layout='constrained')
    ax.plot(target,actual,'k',lw=2,label='Observed')
    for model in FAMILIES:
        with np.load(INDEP/f'{model}.npz') as z:
            p=z['predicted'][i,:h,j]
        ax.plot(target,p,lw=1.25,color=COLORS[model],label=LABEL[model] if np.isfinite(p).any() else LABEL[model]+' unavailable')
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%d %b %H:%M'))
    ax.tick_params(axis='x',rotation=20)
    ax.set(title=f'{name} | {h} quarter-hours from {origin}',ylabel='Demand (MW)',xlabel='Target timestamp')
    ax.legend(ncol=3,frameon=False)
    figsave(fig,f'actual_vs_predicted_h{h}')

def bars(table,fields,title,stem):
    fig,axes=plt.subplots(1,len(fields),figsize=(6.4*len(fields),3.7),squeeze=False,layout='constrained')
    for ax,(field,unit) in zip(axes.ravel(),fields):
        data=table.pivot(index='horizon_steps',columns='model',values=field)
        data=data.reindex(columns=[m for m in (*FAMILIES,*BASE) if m in data])
        data.rename(columns=LABEL).plot.bar(ax=ax,rot=0,width=.88,color=[COLORS.get(m,'#838d9e') for m in data])
        ax.set(xlabel='Lead in quarter-hours',ylabel=unit)
        ax.legend(frameon=False,fontsize=8,ncol=2)
    fig.suptitle(title)
    figsave(fig,stem)

def render_figures():
    for h in HS:
        curves(h)
    table=pd.read_csv(COMP/'fy2025/shared_metrics.csv')
    common=table[(table.panel=='all_ten_families')&(table.cohort=='observed_points')&
                 (table.aggregation=='pooled_points')&table.model.isin(FAMILIES)]
    total=common[(common.breakdown=='all')&(common.station=='ALL')]
    for field,unit in [('mae_mw','MAE (MW)'),('rmse_mw','RMSE (MW)')]:
        bars(total,[(field,unit)],'FY2025 on common ten-family observed points',field+'_comparison')
    bars(total,[('wape_pct','WAPE (%)'),('mape_pct','MAPE (%)')],'Percentage errors on common ten-family points','percentage_errors')
    bars(total,[('peak_mae_mw','Peak magnitude MAE (MW)'),('peak_timing_mae_hours','Peak timing MAE (h)')],
         'Peak errors on complete shared curves','peak_demand')
    bas=table[(table.panel=='all_families_plus_baselines')&(table.cohort=='observed_points')&
              (table.aggregation=='pooled_points')&(table.breakdown=='all')&(table.station=='ALL')&
              table.model.isin((*FAMILIES,*BASE))]
    bars(bas,[('mae_mw','MAE (MW)')],'Statistical models and shared baselines','baselines')
    fig,axes=plt.subplots(1,3,figsize=(13,8),sharey=True,layout='constrained')
    for h,ax in zip(HS,axes):
        selected=common[(common.breakdown=='all')&(common.horizon_steps==h)&(common.station!='ALL')]
        grid=selected.pivot(index='station',columns='model',values='mae_mw').reindex(columns=FAMILIES)
        im=ax.imshow(grid.to_numpy(),aspect='auto',cmap='viridis',vmin=0,vmax=max(1.,float(total.mae_mw.max())*2))
        ax.set_xticks(range(len(FAMILIES)),[LABEL[k] for k in FAMILIES],rotation=40,ha='right')
        ax.set_yticks(range(len(grid.index)),grid.index,fontsize=7)
        ax.set_title(f'{h} steps')
    fig.colorbar(im,ax=axes,label='MAE (MW)')
    figsave(fig,'station_heatmap')
    fig,axes=plt.subplots(1,3,figsize=(13,3.7),layout='constrained')
    for h,ax in zip(HS,axes):
        data=common[(common.breakdown=='issue_month')&(common.station=='ALL')&(common.horizon_steps==h)]
        for model,group in data.groupby('model'):
            ax.plot(group.group,group.mae_mw,label=LABEL[model],color=COLORS[model])
        ax.set(title=f'{h} steps',ylabel='MAE (MW)',xlabel='Issue month')
        ax.tick_params(axis='x',rotation=65,labelsize=8)
    axes[0].legend(frameon=False,fontsize=8)
    figsave(fig,'monthly_mae')
    fig,axes=plt.subplots(1,3,figsize=(12,3.5),layout='constrained')
    for h,ax in zip(HS,axes):
        with np.load(COMP/'fy2025'/f'masks_h{h}.npz') as z:
            a=z['actual']; mask=z['all_ten_families__observed_points']
        for model in FAMILIES:
            with np.load(INDEP/f'{model}.npz') as z:
                p=z['predicted'][:len(a),:h]
            err=p[mask]-a[mask]
            count,bins=np.histogram(err,bins=90,range=(-15,15))
            normal=max(len(err),1)
            ax.stairs(count/normal,bins,label=LABEL[model],color=COLORS[model])
        ax.set(title=f'{h} steps',xlabel='Error (MW), displayed range ±15',ylabel='Share per bin')
    axes[0].legend(frameon=False,fontsize=8)
    figsave(fig,'error_distribution')
    timing=pd.read_csv(RESULT/'statistical_computational_metrics.csv')
    fig,axes=plt.subplots(1,2,figsize=(10,3.6),layout='constrained')
    for ax,(key,title) in zip(axes,[('fit_seconds','Final fit seconds per station'),
                                  ('state_update_and_inference_seconds','FY2025 replay and forecast seconds per station')]):
        groups=timing.groupby('family')[key].median().reindex(FAMILIES)
        ax.barh([LABEL[f] for f in groups.index],groups.to_numpy(),color=[COLORS[f] for f in groups.index])
        ax.set_xlabel(title)
    figsave(fig,'runtime')
    df=pd.read_csv(RESULT/'statistical_convergence_report.csv')
    grouped=df.groupby(['family','status']).size().unstack(fill_value=0).reindex(FAMILIES)
    ax=grouped.rename(index=LABEL).plot.bar(stacked=True,rot=0,color=[('#459185' if key=='ok' else '#ca6659') for key in grouped],
                                         figsize=(8,3.5),title='Recorded fits across pilot, development and final stages')
    ax.set_ylabel('Station fits')
    figsave(ax.figure,'convergence_and_failures')

def markdown(frame):
    frame=frame.copy()
    for key in frame.select_dtypes(include='number'):
        frame[key]=frame[key].map(lambda value: f'{value:,.3f}' if pd.notna(value) else 'Unavailable')
    return '\n'.join(['| '+' | '.join(map(str,frame.columns))+' |',
                      '| '+' | '.join(['---']*len(frame.columns))+' |',
                      *['| '+' | '.join(map(str,r))+' |' for r in frame.itertuples(index=False,name=None)] ])

def report():
    audit=load(RESULT/'data_quality/dataset_hash_manifest.json')
    env=load(ROOT/'configs/environment_hardware.json')
    manifest=load(ROOT/'models/model_artifact_manifest.json')
    frozen=load(ROOT/'configs/statistical_model_configurations.json')['families']
    alignment=load(COMP/'alignment_verification.json')
    metrics=pd.read_csv(RESULT/'statistical_model_metrics.csv')
    own=metrics[(metrics.panel=='individual')&(metrics.cohort=='observed_points')&(metrics.aggregation=='pooled_points')]
    common=metrics[(metrics.panel=='all_ten_families')&(metrics.cohort=='observed_points')&(metrics.aggregation=='pooled_points')]
    timings=pd.read_csv(RESULT/'statistical_computational_metrics.csv')
    t=timings.groupby('family',as_index=False)[['fit_seconds','state_update_and_inference_seconds','model_bytes','peak_process_rss_mb_x']].median() if 'peak_process_rss_mb_x' in timings else timings.groupby('family',as_index=False)[['fit_seconds','state_update_and_inference_seconds','model_bytes']].median()
    tables=pd.read_csv(COMP/'fy2025/mask_counts.csv')
    stat_models=pd.DataFrame([dict(family=LABEL[k],fitted_stations=manifest['fitted_by_family'][k],
                                 frozen_configuration=json.dumps(frozen[k]['config'])) for k in FAMILIES])
    failures=pd.read_csv(RESULT/'statistical_issue_failures.csv')
    issue_counts=failures.groupby('family',as_index=False)[['issues',*[x for x in failures if x.endswith('_issues')]]].sum()
    issue_counts['model_failure_rate_pct']=100*(issue_counts.fit_failed_issues+issue_counts.forecast_failed_issues)/issue_counts.issues
    report_text=f"""# LUMEN statistical forecasting experiment

## Research scope

This study records the five statistical forecasting families for the ten-family LUMEN investigation. It forecasts each of 31 individual Ausgrid substations in MW. Each issue produces a fixed 672-step path. Prefixes of 4 and 96 supply the next-hour and next-day evaluations. Cross-family selection is a separate research phase.

## Canonical data and quality

{markdown(pd.DataFrame([dict(part=k,**audit[k]) for k in ('development','FY2025')]))}

The canonical development, reserve and quality file hashes match those in the AI inventory. The original source ZIP hashes and canonical metadata are retained. The original quarter-hour grid, source wall-clock timestamp convention, missing values and negative values are preserved. Development fitting uses the existing quarantine registry and trims only each station's leading unavailable history. No missing observation is written back or treated as an evaluation actual. Lag-based fits use original complete predictor and response tuples. A model may propagate its conditional mean across a gap as part of the internal state, with the missing observation left unchanged.

## Statistical families and fitting

{markdown(stat_models)}

- **ETS** uses additive error, additive trend and additive daily seasonality with period 96. The pilot screened damped and undamped trend. Initialization uses original observations in the first 28 days of the trimmed station span. Bounded conditional innovations optimisation uses the full observed span after a one-day warm-up. Missing ticks advance level and trend without a measurement update. Failed L-BFGS-B fits retry Powell. Fit records include convergence messages and parameter validity. On a complete synthetic series, the recurrence reproduced the fixed-parameter Statsmodels ETS forecast.
- **ARIMA** screens conditional Gaussian ARIMA(2,0,0) and ARIMA(1,1,0) using Statsmodels OLS, with stationarity checked on the AR polynomial. An additional native Statsmodels ARIMA(1,0,1) diagnostic confirmed that state space can retain internal missing ticks and return a finite path. The diagnostic optimiser's convergence status is recorded separately from the primary conditional fits.
- **SARIMA** estimates a native-resolution daily seasonal AR(1). The candidates compare a multiplicative short AR(1) and seasonal AR(1) to a seasonal-only AR(1), with period 96 and no temporal aggregation. The sparse recurrence is estimated on available lag tuples, using bounded coefficients and an analytic Jacobian for the multiplicative model. This is conditional fitting instead of a high-dimensional Kalman likelihood.
- **SARIMAX** uses additive timestamp regressors and a daily seasonal autoregressive disturbance. The calendar includes an intercept, weekend flag and daily and weekly Fourier pairs. The pilot screened two Fourier orders. Calendar coefficients are estimated by Statsmodels OLS on observed history, then the residuals are fitted using seasonal AR. This two-stage conditional estimate does not claim to be joint maximum likelihood. Calendar variables at forecast timestamps are known in advance.
- **Prophet** uses the Prophet Python package's preprocessing, trend breakpoints, Fourier bases, parameter serialization and prediction. The packaged Windows CmdStan binary returned WinError 623 in a diagnostic attempt. Station fits therefore use SciPy to optimise the additive linear Prophet MAP objective. The implementation uses the piecewise linear trend, Gaussian observation error, corresponding normal priors, Laplace changepoint prior, and a profiled positive observation scale. Yearly Fourier terms require at least 730 days. Checkpoint JSON retains the fitted parameters and scaling; canonical input files retain the full original history. This backend produces deterministic point forecasts.

The September pilot used the same four representative stations as the AI experiment. Two settings per family were scored on shared available pilot points. The selected settings were then evaluated on all 31 stations at the four fixed origins. June hour and day targets were missing, so those coverage entries remain zero. Final station parameters were fitted over all eligible development history through 30 April 2024. Fitted artifacts contain a 672-step reference forecast, and each successful JSON checkpoint was reloaded and checked to absolute tolerance 1e-8 MW and relative tolerance 1e-9.

## Independent FY2025 test and comparison masks

The development settings were frozen before the reserved targets were opened for scoring. The AI alignment files supply the exact issue times, station order, target timestamps and observed masks. The alignment audit confirmed {', '.join(str(x['origins']) for x in alignment['horizons'])} issues for the three horizons and verified original actuals and baselines. Parameters remain fixed throughout FY2025. ETS and the autoregressive models advance state using observations through each issue. Prophet projects its fitted components from the known timestamp. A trailing-week history gate requires at least 168 accepted observations, matching the AI gate. Forecasts issued with later known observations do not modify earlier paths.

{markdown(tables)}

The comparison preserves individual availability, bit-packed pairwise masks, and separate ten-family and ten-family-plus-baseline masks. Original-point and complete-curve cohorts support independent checks. The quality cohort adds the archived statistical target-quality rule. Target and forecast validity are separate. See [shared scoring protocol](../COMPARISON_PROTOCOL.md) for definitions of MASE, normalised RMSE, R², peak errors, percentage metrics and aggregation. The independent archive retains dimensions for recalculating scores on alternative preregistered panels.

## FY2025 evidence

### Individual coverage and metrics

{markdown(own[['model','horizon_steps','scored_points','coverage','target_availability','mae_mw','rmse_mw','wape_pct','mape_pct','mase','nrmse_pct','r2','bias_mw']])}

### Statistical rows on the shared ten-family points

{markdown(common[['model','horizon_steps','scored_points','mae_mw','rmse_mw','wape_pct','mase','peak_mae_mw','peak_timing_mae_hours']])}

### Issue availability and failures

{markdown(issue_counts)}

Station and calendar breakdowns are in the CSV exports. For comparisons with persistence or seasonal-naive forecasts, use the all-families-plus-baselines panel and its common mask. A blank score indicates an undefined denominator or no eligible scored points. No family was removed.

![Next hour](../figures/actual_vs_predicted_h4.png)
![Next day](../figures/actual_vs_predicted_h96.png)
![Next week](../figures/actual_vs_predicted_h672.png)
![Station results](../figures/station_heatmap.png)
![Monthly trends](../figures/monthly_mae.png)
![Peak demand](../figures/peak_demand.png)
![Baseline comparison](../figures/baselines.png)

## Computational measurements

CPU: {env['cpu']}. Logical processors: {env['cores_logical']}. Recorded RAM: {env.get('ram_bytes',0)/2**30:.2f} GiB. Threads limited to one. Python {env['python'].split()[0]}. Process CPU time is recorded for parameter fits. A percentage CPU-utilisation estimate is unavailable. Peak RAM is the process lifetime resident-set peak rather than RAM attributable solely to one model. Fit times and fixed-parameter replay plus forecast times are recorded as separate stages.

{markdown(t)}

{markdown(pd.DataFrame(list(env['versions'].items()),columns=['Package','Version']))}

![Runtime](../figures/runtime.png)
![Convergence and failures](../figures/convergence_and_failures.png)

## Limitations and reproduction

Seasonal parameters rely on observed lag tuples, so periods with gaps contribute fewer conditional residuals. The state propagation is deterministic and does not quantify missing-state uncertainty. Static Prophet trends can extrapolate without within-year adaptation. The shared intersection can exclude difficult issue and station combinations; use individual coverage and pairwise masks to examine this. Forecast paths overlap across successive issues, so errors within the FY2025 archive are correlated. These data represent 31 Ausgrid substations.

Run the master stages in [README](../README.md). The comparison inputs follow the existing AI schema without modifying that evidence. Consolidated scores use shared metric code for both the AI and statistical members. The separate comparison evidence includes the saved statistical parameters, data hashes, original forecasts, metrics, mask counts and software versions. The hashes in the evidence manifests document the artifacts.
"""
    (ROOT/'reports/statistical_technical_report.md').write_text(report_text,encoding='utf-8')

def inventory():
    verify_ai()
    records=[]
    dirs=('configs','src','tests','models','results','comparison','reports','figures','logs','checkpoints')
    paths=[p for d in dirs for p in (ROOT/d).rglob('*')
           if p.is_file() and '__pycache__' not in p.parts and not p.name.endswith('.tmp') and p.name!='evidence_inventory.json']
    paths += [p for p in ROOT.iterdir() if p.is_file()]
    for file in sorted(set(paths)):
        records.append(dict(path=file.relative_to(ROOT).as_posix(),bytes=file.stat().st_size,sha256=sha(file)))
    js(COMP/'evidence_inventory.json',dict(experiment='lumen_statistical_v1',artifacts=records,
       ai_evidence_matches=True,model_manifest='models/model_artifact_manifest.json',
       canonical_hash_manifest='results/data_quality/dataset_hash_manifest.json'))

