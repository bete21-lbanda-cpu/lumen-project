"""Generate publication figures and the engineering report from checked outputs."""
from common import *
import hashlib
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator
from engineering import CRIT,SCENARIOS

COLORS=dict(zip(MODELS,plt.get_cmap('tab10').colors))
LT={name:('-' if name in STATS else '--') for name in MODELS}
TITLE={4:'Next hour',96:'Next day',672:'Next week'}
plt.rcParams.update({'savefig.dpi':250,'axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,
                     'grid.alpha':.2,'font.size':9.5,'axes.titlesize':10})
def table(filename):
    return pd.read_csv(OUT/filename)

def savefig(fig,name):
    for ext in ('png','svg'):
        fig.savefig(FIG/f'{name}.{ext}',bbox_inches='tight',facecolor='white')
    plt.close(fig)

def fig_legend(fig):
    handles=[Line2D([0],[0],label=LABEL[k],color=COLORS[k],ls=LT[k]) for k in MODELS]
    fig.legend(handles=handles,loc='outside lower center',ncol=5,frameon=False,fontsize=8)

def runtime_plot(run):
    fig,axes=plt.subplots(1,3,figsize=(12.6,5.0),layout='constrained',sharey=True)
    y=np.arange(len(MODELS))
    for h,ax in zip(HS,axes):
        t=run[run.horizon_steps==h].set_index('family').reindex(MODELS)
        ax.barh(y,t.warm_p95_ms,height=.61,color='#dce6ec',label='95th percentile')
        ax.scatter(t.warm_median_ms,y,c=[COLORS[k] for k in MODELS],s=25,zorder=3,label='Median')
        ax.set_yticks(y,[LABEL[k] for k in MODELS])
        ax.set_xscale('log')
        ax.set(xlabel='31-station request (ms, log scale)',title=TITLE[h])
    axes[0].invert_yaxis()
    axes[2].legend(frameon=False)
    fig.suptitle('Warm forecast latency with one CPU thread per backend')
    savefig(fig,'runtime_warm_latency')
    t=run[run.horizon_steps==672].set_index('family').reindex(MODELS)
    fig,axes=plt.subplots(1,2,figsize=(10.5,4.7),layout='constrained')
    axes[0].barh(y,t.fresh_process_to_first_output_h672_ms/1000,color='#477c9f')
    axes[1].barh(y,t.peak_working_set_request_phase_mib,color='#5f9384')
    for ax,label in zip(axes,('Fresh process to first 672-step result (s)','Peak process working set (MiB)')):
        ax.set_yticks(y,[LABEL[k] for k in MODELS])
        ax.set_xlabel(label)
        ax.invert_yaxis()
    savefig(fig,'runtime_startup_memory')

def paired_plot(effects,significance):
    tests=significance[significance.primary & (significance.loss=='absolute_error')]
    effects=effects[effects.loss=='absolute_error']
    cap=max(abs(effects.difference_a_minus_b).max(),.1)
    fig,axes=plt.subplots(1,3,figsize=(14,5),layout='constrained')
    for h,ax in zip(HS,axes):
        p=effects[effects.horizon_steps==h]
        s=tests[tests.horizon_steps==h].set_index(['model_a','model_b'])
        grid=np.full((10,10),np.nan)
        for row in p.itertuples(index=False):
            i,j=MODELS.index(row.model_a),MODELS.index(row.model_b)
            grid[i,j]=row.difference_a_minus_b
            grid[j,i]=-grid[i,j]
            if s.loc[(row.model_a,row.model_b),'p_holm']<.05:
                ax.text(j,i,'•',ha='center',va='center',fontsize=8,color='black')
                ax.text(i,j,'•',ha='center',va='center',fontsize=8,color='black')
        im=ax.imshow(grid,aspect='equal',vmin=-cap,vmax=cap,cmap='RdBu_r')
        ax.set_xticks(range(10),[LABEL[k] for k in MODELS],rotation=65,ha='right',fontsize=8)
        ax.set_yticks(range(10),[LABEL[k] for k in MODELS],fontsize=8)
        ax.set(title=TITLE[h])
        ax.grid(False)
    fig.colorbar(im,ax=axes,label='Row MAE minus column MAE (MW)',shrink=.68)
    fig.suptitle('Paired MAE differences · dots mark Holm-adjusted p < 0.05')
    savefig(fig,'paired_mae_matrix')

    fig,axes=plt.subplots(1,3,figsize=(12,4.6),layout='constrained',sharey=True)
    for h,ax in zip(HS,axes):
        t=effects[(effects.horizon_steps==h)&(effects.model_a=='ets')].set_index('model_b').reindex(MODELS[1:])
        y=np.arange(len(t))
        ax.axvspan(-.1,.1,color='#dce6ec',alpha=.65)
        ax.axvline(0,color='#333333',lw=.9)
        ax.hlines(y,t.primary_ci95_low,t.primary_ci95_high,color='#315e81')
        ax.scatter(t.difference_a_minus_b,y,color='#315e81',s=18)
        ax.set_yticks(y,[LABEL[k] for k in t.index])
        ax.set(xlabel='ETS MAE minus comparator (MW)',title=TITLE[h])
    axes[0].invert_yaxis()
    fig.suptitle('ETS reference contrasts · pointwise 95% intervals, 14-issue moving blocks')
    savefig(fig,'paired_confidence_intervals')

def consistency_figs(station,monthly,lead,peak,dev,coverage):
    fig,axes=plt.subplots(1,3,figsize=(16,8),layout='constrained',sharey=True)
    for h,ax in zip(HS,axes):
        t=station[station.horizon_steps==h].pivot(index='station',columns='model',values='station_rank_mae').reindex(columns=MODELS)
        im=ax.imshow(t,aspect='auto',cmap='viridis_r',vmin=1,vmax=10)
        ax.set_yticks(range(len(t)),t.index,fontsize=7)
        ax.set_xticks(range(len(t.columns)),[LABEL[k] for k in t.columns],rotation=62,ha='right',fontsize=8)
        ax.grid(False);ax.set_title(TITLE[h])
    fig.colorbar(im,ax=axes,label='Within-station MAE rank (1 is lowest)')
    fig.suptitle('Station consistency on the shared FY2025 mask')
    savefig(fig,'station_mae_rank')
    for frame,x,stem,ylabel in [(monthly[monthly.aggregation=='pooled_points'],'group','monthly_mae','MAE (MW)'),
                                   (lead[lead.aggregation=='pooled_points'],'lead_minutes','lead_time_mae','MAE (MW)')]:
        fig,axes=plt.subplots(1,3,figsize=(13.2,4.2),layout='constrained')
        for h,ax in zip(HS,axes):
            t=frame[frame.horizon_steps==h]
            for model in MODELS:
                s=t[t.model==model].sort_values(x)
                ax.plot(s[x],s.mae_mw,color=COLORS[model],linestyle=LT[model],lw=1.2)
            ax.set(title=TITLE[h],xlabel='Issue month' if x=='group' else 'Lead (minutes)',ylabel=ylabel)
            if x=='group':
                ax.tick_params(axis='x',rotation=65,labelsize=7)
        fig_legend(fig)
        savefig(fig,stem)
    selected=peak[(peak.aggregation=='pooled_points')&(peak.station=='ALL')&(peak.analysis_type=='complete-curve peak')]
    fig,axes=plt.subplots(1,2,figsize=(11.5,4.7),layout='constrained')
    for ax,col,ylabel in zip(axes,('peak_mae_mw','peak_timing_mae_hours'),('Peak magnitude MAE (MW)','Peak timing MAE (h)')):
        for model in MODELS:
            t=selected[selected.model==model].sort_values('horizon_steps')
            ax.plot(np.arange(3),t[col],color=COLORS[model],ls=LT[model],marker='o',ms=3,lw=1.2)
        ax.set_xticks(range(3),[TITLE[h] for h in HS])
        ax.set_ylabel(ylabel)
    fig_legend(fig); fig.suptitle('Peak error on complete shared forecast curves')
    savefig(fig,'peak_magnitude_timing')
    off=peak[(peak.aggregation=='pooled_points')&(peak.station=='ALL')&(peak.breakdown=='demand_period')]
    fig,axes=plt.subplots(1,3,figsize=(13,4.8),layout='constrained',sharey=True)
    for h,ax in zip(HS,axes):
        t=off[off.horizon_steps==h].pivot(index='model',columns='group',values='mae_mw').reindex(MODELS)
        y=np.arange(len(t))
        ax.barh(y-.18,t['peak'],height=.34,label='Peak 16:00–22:00',color='#9a5738')
        ax.barh(y+.18,t['off_peak'],height=.34,label='Off-peak',color='#41738d')
        ax.set_yticks(y,[LABEL[k] for k in MODELS])
        ax.set(xlabel='MAE (MW)',title=TITLE[h])
    axes[0].invert_yaxis(); axes[-1].legend(frameon=False)
    savefig(fig,'peak_off_peak_mae')
    fig,axes=plt.subplots(1,3,figsize=(12.2,4.6),layout='constrained')
    for h,ax in zip(HS,axes):
        t=dev[dev.horizon_steps==h]
        mx=max(t.development_mae_mw.max(),t.fy2025_mae_mw.max())*1.06
        ax.plot([0,mx],[0,mx],color='#8a9ba6',lw=1,ls=':')
        for row in t.itertuples():
            ax.scatter(row.development_mae_mw,row.fy2025_mae_mw,color=COLORS[row.model],s=27)
        ax.set(xlabel='Development MAE (MW)',ylabel='FY2025 MAE (MW)',title=TITLE[h],xlim=(0,mx),ylim=(0,mx))
    fig_legend(fig)
    savefig(fig,'development_and_heldout')

def sensitivity_fig(mat,sens):
    fig,axes=plt.subplots(1,3,figsize=(13.6,5.3),layout='constrained',sharey=True)
    for h,ax in zip(HS,axes):
        s=sens[(sens.horizon_steps==h)&(sens.scenario!='dirichlet_weight_perturbation')]
        matrix=s.pivot(index='model',columns='scenario',values='conditional_rank').reindex(index=MODELS,columns=list(SCENARIOS))
        im=ax.imshow(matrix,aspect='auto',cmap='viridis_r',vmin=1,vmax=10)
        for i,row in enumerate(matrix.to_numpy()):
            for j,value in enumerate(row):
                ax.text(j,i,str(int(value)),ha='center',va='center',fontsize=7,
                        color='white' if value<4 or value>8 else '#111111')
        ax.set_xticks(range(len(matrix.columns)),[x.replace('_',' ') for x in matrix.columns],rotation=64,ha='right',fontsize=7)
        ax.set_yticks(range(10),[LABEL[k] for k in MODELS])
        ax.set_title(TITLE[h]); ax.grid(False)
    fig.colorbar(im,ax=axes,label='Rank conditional on measured criteria',shrink=.7)
    fig.suptitle('Exploratory weights only · deployment suitability awaits engineering assessment')
    savefig(fig,'decision_weight_sensitivity')

def md(frame):
    x=frame.copy()
    for col in x.select_dtypes(include='number'):
        x[col]=x[col].map(lambda v:f'{v:,.3f}' if pd.notna(v) else '—')
    return '\n'.join(['| '+' | '.join(x.columns.astype(str))+' |','| '+' | '.join(['---']*len(x.columns))+' |',
                       *['| '+' | '.join(map(str,o))+' |' for o in x.itertuples(index=False,name=None)] ])

def write_report(run,effects,significance,mat,sens,dev,station,month,peak,coverage):
    env=json.loads((OUT/'runtime_environment.json').read_text())
    primary=significance[significance.primary].merge(effects,on=['horizon_steps','model_a','model_b','units','loss'])
    primary['adjusted_detection']=primary.p_holm<.05
    primary['practical_and_detected']=primary.adjusted_detection & primary.engineering_flag.str.contains('more than',na=False)
    discoveries=primary.groupby(['horizon_steps','loss'],as_index=False).agg(pairs=('model_a','size'),
      holm_detections=('adjusted_detection','sum'),both_practical_and_detected=('practical_and_detected','sum'))
    support=effects.groupby('horizon_steps',as_index=False)[['common_points','issue_clusters','contributing_issue_clusters']].first()
    benchmark=run.pivot(index='family',columns='horizon_steps',values='warm_median_ms').reindex(MODELS)
    benchmark.columns=[f'{TITLE[h]} median (ms)' for h in benchmark.columns]
    benchmark['Warm week P95 (ms)']=run[run.horizon_steps==672].set_index('family').warm_p95_ms
    benchmark['Process peak (MiB)']=run[run.horizon_steps==672].set_index('family').peak_working_set_request_phase_mib
    benchmark=benchmark.rename(index=LABEL).reset_index()
    prespecified=effects[(effects.loss=='absolute_error')&(effects.model_a=='ets')&
                         (effects.model_b=='extra_trees')][['horizon_steps','difference_a_minus_b','difference_pct_of_b',
                                                           'primary_ci95_low','primary_ci95_high']]
    abl=sens[sens.scenario!='dirichlet_weight_perturbation']
    top=abl[abl.conditional_rank==1].groupby('horizon_steps').model.apply(lambda x:', '.join(LABEL[k] for k in dict.fromkeys(x)))
    n_top=abl[abl.conditional_rank==1].groupby('horizon_steps').model.nunique()
    sensitivity=pd.DataFrame({'distinct conditional rank-one families':n_top,'families across weight scenarios':top}).reset_index()
    # Robustness is descriptive; intervals from different block lengths use the same evidence.
    ci=table('confidence_intervals.csv')
    ci=ci[(ci.method=='centered moving-block bootstrap')&(ci.loss=='absolute_error')]
    ci=ci.assign(direction=np.where(ci.ci95_low>0,1,np.where(ci.ci95_high<0,-1,0)))
    changed=ci.groupby(['horizon_steps','model_a','model_b']).direction.nunique().gt(1).groupby('horizon_steps').sum()
    sensitivity_blocks=changed.rename('pairs whose interval conclusion changed').reset_index()
    structural=coverage[(coverage.panel=='individual')&(coverage.station=='ALL')&
                        (coverage.aggregation=='pooled_points')&coverage.model.isin(MODELS)]
    ranges=structural.groupby('horizon_steps',as_index=False).agg(minimum_coverage=('coverage','min'),
         maximum_coverage=('coverage','max'),minimum_target_availability=('target_availability','min'))
    good=', '.join(env['issues'])
    report=f"""# LUMEN comparative engineering analysis

## Evidence and scope

This study compares ten saved model families at the original FY2025 issue times for 31 Ausgrid substations. The comparison uses observed demand on the preserved common mask. Identical station names, issue times and original actual values were checked. Forecast parameters and forecasts are held fixed. Weighting is exploratory because FY2025 results were examined before these criteria were specified.

{md(support)}

For the baseline comparisons in the companion table, use the matched panel that also requires persistence and both seasonal naïve forecasts. The pairwise tests in this report cover the ten families on their shared observed support. They use a single fiscal year and do not establish transfer accuracy for ESCOM.

## Standardised computational benchmark

The benchmark uses the same Windows host and CPU-only interpreter for all families, with one worker operating at a time. Numerical libraries are limited to one thread and the saved estimator parameters are reused. The three scheduled issue timestamps were fixed by schedule index before benchmarking: {good}.

Each warm timing includes AI feature generation or statistical update plus forecasting for all 31 substations. Statistical states are resident at the immediately preceding scheduled issue and replay the same newly available readings on each repeat. Shared input arrays are resident and served without CSV input or network overhead. Cached Prophet objects are deserialized in the model-load phase. Tree and statistical adapters evaluate the requested prefix. LSTM and Transformer execute the fixed 672-step decoder and return the requested prefix. Every returned prefix was checked against the archived FY2025 predictions within the recorded tolerance. Two warm-ups and twelve timed requests at each issue give 36 observations per family and horizon. Horizon order rotates by issue.

The cold benchmark records a fresh process and one 672-step first result per family. For stateful models it catches up from the saved April 2024 endpoint. It includes Python and framework startup and loading the input fixture. Operating-system disk and local compiled-kernel caches were left in their normal state. First artifact loading and five subsequent artifact reads are reported separately. Peak RAM is the Windows process working-set high-water mark through the request phase. It includes resident inputs, imports and allocator overhead and is shared across a family's three horizon rows. CPU is process CPU time divided by wall time, scaled to one logical core. Size includes the supporting saved parameter, metadata and state files required for each family's 31-station deployment. It excludes application and environment binaries.

{md(benchmark)}

![Warm latency](figures/runtime_warm_latency.png)
![Startup and memory](figures/runtime_startup_memory.png)

## Paired error inference

A negative difference means model A has lower loss. Both absolute and squared losses are reported, alongside relative loss change and, for squared loss, the corresponding RMSE difference. For each issue, the analysis retains the paired loss sums and the number of comparable points across every station and lead. Ratios of summed losses to total comparable points reproduce pooled MAE and MSE from the shared table. Millions of scored cells are represented by 359 to 366 issue clusters. Resampling an issue jointly retains cross-station dependence and within-path structure. The unit is the issued forecast; a target shared by different forecasts may recur on different issues.

The primary 95% confidence interval and two-sided p-value use 19,999 noncircular moving-block resamples of 14 consecutive issues. Seven and 28 issues are sensitivity settings. At approximately daily spacing, 14 issues span two weeks and exceed typical week-forecast overlap. Spacing varies due to the rotating issue hours, and the first anchor creates an extra issue. The blocks operate on issue order rather than a uniform time grid. Both the error-sum numerator and the point-count denominator are resampled together. The bootstrap distribution is centred to reduce finite-sample edge weighting. These are pointwise intervals. Holm p-values control the family of 270 tests across 45 model pairs, three horizons, and two losses for each method and setting. Only the 14-issue bootstrap is designated primary.

A secondary Diebold–Mariano-style test reports asymptotic normal inference using Bartlett HAC on the pooled ratio influence series. Lags are 7, 14, or 28 issue positions. The calculation assumes approximate stability and weak dependence of the loss differential. It is a sensitivity analysis because the schedule has variable time gaps and each response combines leads. A fixed-step small-sample correction tied to a single forecast lead is not applied. Any degenerate variance produces an unavailable result. Regime shifts, finite effective block counts, and forecast overlap beyond a selected block can affect both methods.

{md(discoveries)}

The descriptive 0.10 MW band represents the same absolute per-point MAE change for every family and horizon. It is an illustrative engineering reference, not an accepted operating tolerance, and is applied only to the absolute-loss interval. A Holm detection and a pointwise interval lying wholly beyond the band are reported separately. The percentages relative to comparator MAE and mean absolute demand support application-specific interpretation. For example, the table below fixes ETS and Extra Trees as reference families and shows their actual contrast.

{md(prespecified)}

{md(sensitivity_blocks)}

![Paired MAE differences](figures/paired_mae_matrix.png)
![Issue-block intervals](figures/paired_confidence_intervals.png)

## Engineering consistency

The station table includes each station's MAE rank and rank after scaling by its development mean absolute demand. Within a station that scaling is the same for all models. Monthly metrics use issue month. Peak and off-peak point metrics use target time in the source convention, with 16:00 to before 22:00 treated as peak. Peak magnitude and timing use complete curves in the common panel. Lead profiles compare the same held-out lead targets for all models. Coverage stays visible for each model and each shared horizon.

{md(ranges)}

Development errors pool the scored original issue points. The hour and day each have three scoreable development origins because the June targets are unavailable, while the week has four. This is a small and differently distributed reference sample. The development-to-FY2025 gap is a descriptive transfer diagnostic, not evidence of a causal change or a precise out-of-year generalisation estimate.

![Station ranks](figures/station_mae_rank.png)
![Monthly MAE](figures/monthly_mae.png)
![Lead MAE](figures/lead_time_mae.png)
![Peak timing and magnitude](figures/peak_magnitude_timing.png)
![Peak and off-peak](figures/peak_off_peak_mae.png)
![Development and FY2025](figures/development_and_heldout.png)

## Exploratory engineering decision matrix

Raw measured inputs, metric directions, normalised values and scores per criterion are in the matrix. Linear min–max normalisation across ten models within each horizon gives 100 to the best observed component and 0 to the lowest. Identical component values receive 50. This is a relative scoring scale whose sensitivity depends on participating models and outliers.

- **Forecasting accuracy, 30%.** Equal mean of normalised shared MAE and RMSE.
- **Reliability and coverage, 15%.** Equal mean of observed-target coverage and availability over potential forecast cells.
- **Station consistency, 15%.** Equal mean of the station P90 and IQR of MAE scaled by the station's fixed mean absolute development demand.
- **Peak performance, 10%.** Equal mean of peak magnitude MAE and peak timing MAE on complete curves.
- **Temporal consistency, 10%.** Equal mean of monthly MAE P90 and monthly MAE IQR divided by its median. At least seven scheduled issues are required for a month to contribute. All months remain in the evidence table.
- **Computational efficiency, 10%.** Equal mean of warm P95 latency, process peak RAM, size and median subsequent artifact loading time.
- **Generalisation, 5%.** Positive relative MAE increase from the scoreable development origins to FY2025. Improvement is given the same floor as zero increase. This sparse reference proxy is omitted in one sensitivity scenario.
- **Deployment suitability, 5%.** Requires human engineering assessment. The column is blank. Integration, observability, maintainability, platform and dependency support, operational thresholds, and acceptance of the Prophet and state-update backends need review.

Conditional scores divide by the included weight rather than assigning a deployment score. The matrix gives the full proposed-score interval if that missing judgement lies anywhere from 0 to 100. Seven fixed scenarios and 2,000 Dirichlet weight draws per horizon explore the impact of different priorities. Rank frequencies reflect only those settings and observed metrics. Accuracy contributes to several criteria, so correlated criteria can amplify the same property. Scenario ranks are not a final decision.

{md(sensitivity)}

![Exploratory weight sensitivity](figures/decision_weight_sensitivity.png)

## Reproduction and interpretation limits

Run the benchmark first and avoid running other analyses during it. Then run the paired analysis, engineering tables and report. All computation reads fixed model artifacts and preserved forecast evidence. See README.md and the SHA-256 verification manifest for evidence provenance. The study measures this host, workload and Ausgrid period. The warm benchmark excludes ingestion I/O, dashboard communication and concurrent external workloads. Peak monitoring and acceptable effect thresholds are engineering judgements for a later phase.

## Statistical references

- [Diebold and Mariano, Comparing Predictive Accuracy (1995)](https://doi.org/10.1080/07350015.1995.10524599)
- [Diebold, Comparing Predictive Accuracy Twenty Years Later (2012 working paper)](https://www.nber.org/papers/w18391)
- [Künsch, The Jackknife and the Bootstrap for General Stationary Observations (1989)](https://doi.org/10.1214/aos/1176347265)
- [Holm, A Simple Sequentially Rejective Multiple Test Procedure (1979)](https://www.jstor.org/stable/4615733)
"""
    (ROOT/'comparative_engineering_report.md').write_text(report,encoding='utf8')

def main():
    run=table('standardised_runtime_benchmark.csv')
    effects=table('paired_error_comparison.csv')
    sig=table('statistical_significance_results.csv')
    station=table('station_consistency.csv')
    month=table('monthly_consistency.csv')
    peak=table('peak_demand_analysis.csv')
    leads=table('lead_time_analysis.csv')
    dev=table('development_vs_independent.csv')
    cov=table('forecast_coverage.csv')
    mat=table('engineering_decision_matrix.csv')
    sens=table('decision_matrix_sensitivity.csv')
    runtime_plot(run)
    paired_plot(effects,sig)
    consistency_figs(station,month,leads,peak,dev,cov)
    sensitivity_fig(mat,sens)
    write_report(run,effects,sig,mat,sens,dev,station,month,peak,cov)
    print('Figures and comparative report saved',flush=True)
if __name__=='__main__':
    main()

