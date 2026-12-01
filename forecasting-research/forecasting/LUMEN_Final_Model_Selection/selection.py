"""Produce the approval-stage selection evidence without editing any source artifact."""
from pathlib import Path
import os,json,hashlib,zipfile,itertools
ROOT=Path(__file__).resolve().parent
P=ROOT.parent
AI=P/'LUMEN_AI_Forecasting'; ST=P/'LUMEN_Statistical_Forecasting'
CO=P/'LUMEN_Model_Comparison'; AG=P/'LUMEN_Aggregated_Forecasting'
AR=AG/'tables'; CR=CO/'tables'
FIG=ROOT/'figures'; FIG.mkdir(exist_ok=True)
os.environ['MPLCONFIGDIR']=str(ROOT/'work'); (ROOT/'work').mkdir(exist_ok=True)
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'): os.environ[key]='1'
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

H=(4,96,672)
MODELS=('ets','arima','sarima','sarimax','prophet','extra_trees','random_forest','xgboost','lstm','transformer')
BASE=('persistence','daily_naive','weekly_naive')
LABEL=dict(zip(MODELS+BASE,('ETS','ARIMA','SARIMA','SARIMAX','Prophet','Extra Trees','Random Forest','XGBoost','LSTM','Transformer','Persistence','Daily seasonal naive','Weekly seasonal naive')))
HL={4:'next hour',96:'next day',672:'next week'}
REC={4:('sarimax','ets'),96:('xgboost','random_forest'),672:('xgboost','extra_trees')}
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def js(p,x): p.write_text(json.dumps(x,indent=2,allow_nan=False),encoding='utf8')
def csv(p): return pd.read_csv(p,low_memory=False)
def sha(p):
 with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def fmt(x,n=3): return f'{x:,.{n}f}'
def md(d):
 q=d.copy()
 for c in q.select_dtypes(include='number'):
  q[c]=q[c].map(lambda x:fmt(x) if pd.notna(x) else '—')
 return '\n'.join(['| '+' | '.join(map(str,q.columns))+' |','| '+' | '.join(['---']*len(q.columns))+' |',*['| '+' | '.join(map(str,x))+' |' for x in q.itertuples(index=False,name=None)]])

def aggregate_tests(path):
 rows=[]
 with np.load(path,allow_pickle=False) as z:
  names=z['models'].tolist(); assert set(names)==set(MODELS+BASE)
  for h in H:
   k=f'fy2025_h{h}__'
   y=z[k+'actual_mw']; pred=z[k+'predicted_mw']; m=z[k+'matched_all_13']
   assert (np.isfinite(y)&np.isfinite(pred).all(axis=0) == m).all()
   weights=m.sum(1); n=len(weights)
   sums=np.abs(np.where(m[None],pred-y[None],0)).sum(axis=2).T
   means=sums.sum(0)/weights.sum()
   prefix=np.vstack((np.zeros(len(names)+1),np.column_stack((weights,sums)).cumsum(0)))
   for L in (7,14,28):
    rng=np.random.default_rng(40428+h+L)
    starts=rng.integers(0,n-L+1,(19999,n//L))
    boot=(prefix[starts+L]-prefix[starts]).sum(1)
    if n%L:
     starts=rng.integers(0,n-L+1,len(boot))
     boot+=prefix[starts+n%L]-prefix[starts]
    boot=boot[:,1:]/boot[:,[0]]
    for i,j in itertools.combinations(range(len(names)),2):
     delta=means[i]-means[j]
     d=boot[:,i]-boot[:,j]; d-=d.mean()
     lo,hi=np.quantile(d,[.025,.975])
     rows.append(dict(horizon_steps=h,model_a=names[i],model_b=names[j],issue_clusters=n,points=int(weights.sum()),
          block_length_issues=L,mae_difference_a_minus_b_mw=delta,ci95_low=delta-hi,ci95_high=delta-lo,
          p_raw=(1+(abs(d)>=abs(delta)).sum())/(len(d)+1)))
 out=pd.DataFrame(rows)
 for _,p in out.groupby('block_length_issues'):
  ix=p.p_raw.sort_values().index
  out.loc[ix,'p_holm']=np.minimum(1,np.maximum.accumulate(out.loc[ix,'p_raw'].to_numpy()*np.arange(len(ix),0,-1)))
 out.to_csv(ROOT/'aggregate_paired_uncertainty.csv',index=False)
 return out

def lookup(frame,a,b,h,delta,low,high):
 q=frame[(frame.horizon_steps==h)&(((frame.model_a==a)&(frame.model_b==b))|((frame.model_a==b)&(frame.model_b==a)))].iloc[0]
 if q.model_a==a: return float(q[delta]),float(q[low]),float(q[high]),float(q.p_holm)
 return -float(q[delta]),-float(q[high]),-float(q[low]),float(q.p_holm)

def support_packet():
 verify=read(AR/'aggregate_verification.json')
 assert set(verify['fy2025_alignment_and_scores'])=={'4','96','672'}
 assert all(x['checked']==x['matched'] for x in verify['source_preservation'].values())
 assert sha(AG/'aggregated_forecast_predictions.npz')==verify['full_aggregate_archive']['sha256']
 raw=csv(ST/'comparison/fy2025/shared_metrics.csv')
 base=raw.query('cohort=="observed_points" and breakdown=="all" and station=="ALL" and aggregation=="pooled_points"')
 ind=base[base.panel=='all_ten_families'].copy()
 cov=base[base.panel=='individual'][['model','horizon_steps','coverage','target_availability','unavailable_forecast_rate']].rename(columns={'coverage':'own_coverage'})
 rt=csv(CR/'standardised_runtime_benchmark.csv').rename(columns={'family':'model'})
 dv=csv(CR/'development_vs_independent.csv')
 mat=csv(CR/'engineering_decision_matrix.csv')
 syn=csv(CR/'decision_matrix_sensitivity.csv')
 p=csv(CR/'statistical_significance_results.csv').query('primary and loss=="absolute_error"')
 eff=csv(CR/'paired_error_comparison.csv').query('loss=="absolute_error"')
 ipair=eff.merge(p[['horizon_steps','model_a','model_b','p_holm']],on=['horizon_steps','model_a','model_b'],validate='one_to_one')
 benchmarks=rt[['model','horizon_steps','warm_median_ms','warm_p95_ms','model_size_bytes','peak_working_set_request_phase_mib']]
 keys=['model','horizon_steps']
 plus=base[base.panel=='all_families_plus_baselines'].copy()
 plus[['model','horizon_steps','scored_points','mae_mw','rmse_mw','wape_pct',*[f'{b}_improvement_pct' for b in BASE]]].to_csv(ROOT/'individual_baseline_matched_panel.csv',index=False)
 ind=ind.merge(cov,on=keys,suffixes=('','_own')).merge(benchmarks,on=keys).merge(
      dv[keys+['development_mae_mw','scored_development_origins','relative_mae_increase_pct']],on=keys).merge(
      mat[keys+['proposed_conditional_score','proposed_full_score_lower_if_human_0','proposed_full_score_upper_if_human_100']],on=keys)
 ind=ind.merge(plus[keys+['scored_points','mae_mw',*[f'{b}_improvement_pct' for b in BASE]]].rename(columns={'scored_points':'baseline_matched_points','mae_mw':'baseline_matched_mae_mw'}),on=keys)
 ind['retrospective_mae_rank']=ind.groupby('horizon_steps').mae_mw.rank(method='min')
 ind.to_csv(ROOT/'individual_forecasting_comparison.csv',index=False)
 agg=csv(AR/'aggregated_horizon_metrics.csv')
 cx=csv(AR/'error_cancellation_analysis.csv')
 agg=agg.merge(cx[keys+['cancellation_ratio','individual_pooled_wape_pct','mean_pairwise_station_error_correlation','aggregate_overprediction_pct','aggregate_underprediction_pct']],on=keys).merge(benchmarks,on=keys,how='left')
 agg['compute_note']=np.where(agg.model.isin(MODELS),'Measured 31-station inference; sum of outputs not timed separately','Reference method; no saved model benchmark')
 agg.to_csv(ROOT/'aggregated_forecasting_comparison.csv',index=False)
 return verify,ind,agg,rt,dv,mat,syn,ipair

def operational(rt):
 names=['sarimax','ets','xgboost','random_forest','extra_trees']
 stats_req={'sarimax':5376,'ets':2688}
 records={}; rows=[]
 env=read(CR/'runtime_environment.json')
 pinned=env['versions']
 framework=read(ST/'configs/environment_hardware.json')['versions']
 for model in names:
  stat=model in stats_req
  home=ST if stat else AI
  folder=home/'models'/model
  inf=home/('src/inference.py' if stat else 'inference.py')
  fit=read(folder/('s00.json' if stat else 'metadata.json'))
  features=fit.get('features')
  if model=='sarimax':
   features=['demand state and residual lags 1, 96 and 97','intercept','weekend indicator','two daily and two weekly sine/cosine harmonic pairs']
  elif model=='ets':
   features=['demand history; additive level, damped trend, and 96-quarter-hour additive seasonal state']
  config=fit['config']
  samples={'training_origin_station_pairs':fit.get('training_origins_and_stations'),'observed_sampled_targets':fit.get('observed_training_targets')} if not stat else {'experimental_min_observed_values':stats_req[model],'minimum_history_days':stats_req[model]//96,'weekly_phase_requirement':'At least two observations per weekly phase' if model=='sarimax' else None}
  records[model]=dict(family=model,artifacts=str(folder),verified_inference_source=str(inf),configuration=config,
      fitted_order=fit.get('order'),fitted_seasonal_order=fit.get('seasonal_order'),features=features,
      nominal_recent_coverage_window_quarter_hours=672,minimum_observations_in_recent_window=168,
      minimum_runtime_grid_rows=673 if not stat else None,
      verified_history_requirement='673 consecutive 15-minute grid rows ending at issue; exact fitted 31 columns. Empty MW entries are allowed.' if not stat else 'Saved station endpoint state with trailing validity, plus all contiguous 15-minute grid rows from the next tick through the issue. No fixed 673-row raw CSV minimum for the state-based API.',
      verified_state_update='Uses resident saved parameters and warm station state; sequentially advances through newly available ticks without re-estimation.' if stat else 'Rebuilds lag, rolling and calendar features from the input window; no persistent model state to update.',
      observed_fit_scope=samples,verified_missing_behavior='Propagates predictive state through gaps; rejects a station issue below the 168-of-672 gate.' if stat else 'Masked features and historical statistics on observed readings; returns unavailable station outputs below the 168-of-672 gate.',
      input_grid_cadence_minutes=15,trained_through='2024-04-30 23:45:00',
      benchmark_python=env['python'],
      verified_software={k:(pinned[k] if k in pinned else framework[k]) for k in
                        (['numpy','pandas','numba','llvmlite','scipy','statsmodels'] if stat else ['numpy','pandas','scikit-learn','joblib']+(['xgboost'] if model=='xgboost' else []))},
      ram_requirement_note='No minimum system RAM was established. The exported peak is a measured per-process working set, not a guaranteed capacity or concurrency limit.',
      benchmark_device='CPU; one numerical thread, 31 station request',measured_runtime=rt[rt.model==model][['horizon_steps','warm_median_ms','warm_p95_ms','peak_working_set_request_phase_mib','model_size_bytes']].to_dict('records'),
      proposed_schedule='Run after accepted 15-minute readings arrive; publish issue time and data freshness. Derive the shorter requested prefixes in the same batch.',
      parameter_retraining='No fit is needed for saved-model use on the validated Ausgrid station identities. ESCOM transfer and new station use require separately prepared, fitted and verified artifacts. Retraining triggers and review intervals remain operational decisions.',
      newly_introduced_substations='No fitted state or parameters exist for a new station.' if stat else 'The model contract has 31 fixed station IDs, one-hot features and station scales. Substitution or unseen-station forecasts are unsupported.',
      evidence_scope='Historical Ausgrid. Live pipeline behavior, concurrency budgets, retraining governance and ESCOM suitability await acceptance testing.')
  r=rt[rt.model==model].iloc[0]
  rows.append(dict(model=LABEL[model],verification='Saved artifacts and standalone inference verified on Ausgrid',
     recent_gate='168 of 672 accepted readings for each station',history='States plus contiguous post-state history' if stat else '673 aligned quarters, fixed fitted columns',
     input_features='Daily additive trend and seasonal state' if model=='ets' else ('Daily seasonal AR residual plus daily and weekly Fourier features and weekend flag' if stat else 'Lagged MW, rolling summaries, missing indicators, station ID, lead and calendar features'),
     state_maintenance='Update and checkpoint state, handle backfill and restart' if stat else 'Maintain aligned trailing window and feature parity',
     missing_behavior=records[model]['verified_missing_behavior'],
     maintenance='Station-specific state/artifact versioning' if stat else 'One shared estimator with exact schema and scaler versioning',
     peak_process_MiB=r.peak_working_set_request_phase_mib,artifacts_bytes=r.model_size_bytes,
     live_status='Proposed; awaiting dashboard and source acceptance tests',supports_new_station='No',escom_status='Local historical fitting and fresh verification required'))
 js(ROOT/'operational_model_requirements.json',dict(models=records,aggregation='Sum only all 31 aligned numeric forecasts of one approved family. A missing station makes the total unavailable; label any whole-family fallback explicitly.',currency='All times are in the canonical source wall-clock grid; a separate mapping is required for future ESCOM inputs.'))
 pd.DataFrame(rows).to_csv(ROOT/'deployment_suitability_assessment.csv',index=False)

def plots(ind,agg,rt):
 colors={'sarimax':'#167b83','ets':'#81a3ab','xgboost':'#8b4c81','random_forest':'#d07a40','extra_trees':'#496ca8'}
 candidates=list(colors)
 plt.rcParams.update({'savefig.dpi':245,'axes.spines.top':False,'axes.spines.right':False,'axes.grid':True,'grid.alpha':.22,'font.size':9})
 def save(fig,k):
  for ext in ('png','svg'): fig.savefig(FIG/f'{k}.{ext}',bbox_inches='tight',facecolor='white')
  plt.close(fig)
 for src,suffix in [(ind,'individual'),(agg,'aggregate')]:
  fig,axes=plt.subplots(1,3,figsize=(11.2,3.5),sharey=True,layout='constrained')
  for h,ax in zip(H,axes):
   d=src[src.horizon_steps==h].set_index('model').loc[candidates]
   y=np.arange(len(d))
   ax.barh(y,d.mae_mw,color=[colors[m] for m in candidates],height=.65)
   ax.set_yticks(y,[LABEL[m] for m in candidates]);ax.set_title(HL[h].title());ax.set_xlabel('MAE (MW)')
  axes[0].invert_yaxis()
  fig.suptitle(f'FY2025 {suffix} forecast errors on common support · shortlisted families')
  save(fig,'shortlist_'+suffix+'_mae')
 fig,axes=plt.subplots(1,2,figsize=(10,4),layout='constrained')
 d=agg[(agg.horizon_steps==672)&agg.model.isin(candidates)].set_index('model').loc[candidates]
 x=np.arange(len(d))
 axes[0].bar(x,d.peak_magnitude_mae_mw,color=[colors[m] for m in candidates]); axes[0].set_ylabel('Peak magnitude MAE (MW)')
 axes[1].bar(x,d.peak_timing_mae_hours,color=[colors[m] for m in candidates]); axes[1].set_ylabel('Peak timing MAE (hours)')
 for ax in axes: ax.set_xticks(x,[LABEL[m] for m in candidates],rotation=30,ha='right')
 fig.suptitle('Weekly coincident peak on 94 complete aggregate curves')
 save(fig,'aggregate_weekly_peak_limits')

def main():
 verify,ind,agg,rt,dv,mat,syn,ip=support_packet()
 ap=aggregate_tests(AG/'aggregated_forecast_predictions.npz')
 operational(rt)
 def row(t,h,m): return t[(t.horizon_steps==h)&(t.model==m)].iloc[0]
 def I(h,a,b): return lookup(ip,a,b,h,'difference_a_minus_b','primary_ci95_low','primary_ci95_high')
 def A(h,a,b): return lookup(ap[ap.block_length_issues==14],a,b,h,'mae_difference_a_minus_b_mw','ci95_low','ci95_high')
 def pair_text(x): return f'Δ MAE {x[0]:+.3f} MW; 95% interval [{x[1]:.3f}, {x[2]:.3f}]; Holm p={x[3]:.4g}'
 rows=[]
 for scope in ('Individual','Aggregate'):
  frame,comp=(ind,I) if scope=='Individual' else (agg,A)
  for h,(a,b) in REC.items():
   aa,bb=row(frame,h,a),row(frame,h,b)
   util=row(rt,h,a); bu=row(rt,h,b)
   best=frame[(frame.horizon_steps==h)&frame.model.isin(MODELS)].sort_values('mae_mw').iloc[0]
   reason=f'MAE {aa.mae_mw:.3f} vs {bb.mae_mw:.3f} MW on matched points; {pair_text(comp(h,a,b))}. '
   if scope=='Individual':
    if h==4: reason+='SARIMAX leads held-out accuracy and peak magnitude; ETS is much faster and led sparse development.'
    elif h==96: reason+='Random Forest has the lowest point MAE and led XGBoost in development; the held-out gap is small. XGBoost has a smaller artifact and supports the aggregate primary.'
    else: reason+='Extra Trees has lower point MAE and led development. XGBoost cuts artifact size, lowers peak magnitude error and shares the aggregate implementation.'
   elif h==4: reason+='SARIMAX has the lowest MAE and smaller peak magnitude error. ETS is the lower-latency alternative.'
   elif h==96: reason+='XGBoost has the lowest model MAE and peak magnitude error among the two; Random Forest is close and has slightly lower peak timing error.'
   else: reason+='Extra Trees has the lowest point MAE, while XGBoost has lower peak magnitude error and a smaller artifact. Weekly peak timing remains unsuitable as an operational promise.'
   rows.append(dict(forecasting_task=f'{scope} {HL[h]}',horizon_steps=h,primary_model=LABEL[a],alternative_model=LABEL[b],
        lowest_mae_model=LABEL[best.model],lowest_mae_mw=best.mae_mw,primary_mae_mw=aa.mae_mw,alternative_mae_mw=bb.mae_mw,
        primary_p95_ms_all_31=util.warm_p95_ms,alternative_p95_ms_all_31=bu.warm_p95_ms,engineering_justification=reason))
 selection=pd.DataFrame(rows)
 selection.to_csv(ROOT/'final_model_selection.csv',index=False)
 js(ROOT/'proposed_model_assignments.json',dict(status='pending_user_approval',integration_package_created=False,model_training_performed=False,
     aggregate_scope='Combined recorded demand of the fixed 31 selected Ausgrid zone substations',
     proposed=[dict(scope=s.lower(),horizon_steps=h,primary=a,alternative=b) for s in ('Individual','Aggregate') for h,(a,b) in REC.items()],
     deployment_decision='Proposed for approval. Confirm on fresh unseen data and local ESCOM measurements before operational deployment.'))
 plots(ind,agg,rt)
 compact=selection[['forecasting_task','primary_model','alternative_model','lowest_mae_model','primary_mae_mw','alternative_mae_mw']]
 intr=[]
 for h,(a,b) in REC.items():
  rr=row(agg,h,a); alt=row(agg,h,b); d1=row(dv,h,a); d2=row(dv,h,b)
  x=I(h,a,b); y=A(h,a,b)
  winners=syn[(syn.horizon_steps==h)&(syn.scenario!='dirichlet_weight_perturbation')&(syn.conditional_rank==1)].model.map(LABEL).value_counts()
  intr.append(f'- **{HL[h].capitalize()}.** Individual {LABEL[a]} minus {LABEL[b]}: {pair_text(x)}. Development MAE {d1.development_mae_mw:.3f} vs {d2.development_mae_mw:.3f} MW. Conditional weight-scenario first places: '+', '.join(f'{k} {v}' for k,v in winners.items())+f'. Aggregate: {pair_text(y)}. Peak magnitude MAE {rr.peak_magnitude_mae_mw:.3f} vs {alt.peak_magnitude_mae_mw:.3f} MW, timing MAE {rr.peak_timing_mae_hours:.2f} vs {alt.peak_timing_mae_hours:.2f} h.')
 agg_h=agg[agg.model.isin([x[0] for x in REC.values()]) & agg.apply(lambda r:r.model==REC[r.horizon_steps][0],axis=1)].copy()
 agg_h=agg_h[['horizon_steps','model','mae_mw','rmse_mw','wape_pct','mape_pct','mase','nrmse_pct','bias_mw',
       'peak_magnitude_mae_mw','peak_timing_mae_hours','forecast_coverage_pct','common_scoring_coverage_pct']]
 b=agg[agg.apply(lambda r:r.model==REC[r.horizon_steps][0],axis=1)][['horizon_steps',*[f'{x}_mae_improvement_pct' for x in BASE],'cancellation_ratio','peak_underprediction_pct']]
 b['cancellation_ratio']*=100
 counts=pd.DataFrame([dict(horizon=h,**verify['fy2025_alignment_and_scores'][str(h)]) for h in H])
 text=f"""# LUMEN final model selection assessment
Status: **Proposals for approval**. This package is an engineering assessment; dashboard integration is a separate action.

## Evidence and scope
The AI and statistical workspaces contain all fitted families. The individual comparison contains the standardised single-thread CPU benchmark, paired tests and exploratory decision matrix. The bottom-up aggregate experiment is **complete**. Its aggregate array hash and verification record were checked; its separate Monday example is excluded here. The aggregate is the combined recorded demand of the **fixed 31 selected Ausgrid substations**. The available evidence cannot establish a non-overlapping electrical boundary or full-network demand.

{md(counts)}

Individual point errors use the ten-family common observed mask. Individual baseline improvements are labelled as a separate matched-baseline panel. Aggregate primary results require all 31 actuals and all 13 forecasts at each issue and lead. Missing observations never become zero. Forecast coverage is shown both before and after the common-mask intersection. Full tables cover all ten families and, for the aggregate, the three baselines. Forecast ranks and weight-scenario scores are retrospective.

## Six proposed assignments
{md(compact)}

The provisional individual assignments remain technically justified, subject to fresh validation. The lowest-error individual day model was Random Forest and the lowest-error week model was Extra Trees. Choosing XGBoost for those two horizons reflects the small observed point-error trade-off, its weekly peak magnitude results and compact footprint, and a single implementation for both views. It is not an accuracy-first choice for every horizon. A peak-first weekly objective would require further evidence and a separate review of alternatives.

{chr(10).join(intr)}

Individual uncertainty is reused from the study's 14-issue moving-block analysis with its original Holm correction. Aggregate uncertainty is calculated separately on the 13-member complete-aggregate mask. It uses 19,999 whole-issue moving-block resamples with 14 issues primary and 7/28 as sensitivity. Holm adjustment covers 78 pairs × three horizons per block setting. Intervals are pointwise; absence of adjusted significance is not equivalence. Forecast overlaps and a single fiscal year limit generalisability. Development origins are sparse and differently distributed, with June hour/day actuals unavailable. The performance reversal for hourly SARIMAX versus ETS deserves a fresh holdout check.

## Aggregate support and performance
{md(agg_h)}

The baseline columns below are relative MAE improvement percentages calculated on identical aggregate support. Cancellation is the percentage reduction from the sum of station absolute errors to the absolute error of the total.

{md(b.rename(columns={'cancellation_ratio':'cancelled_station_absolute_error_pct'}))}

Aggregated errors can offset and still leave large common shocks. Aggregate WAPE and station-pooled WAPE use the same matched rows and their corresponding absolute-demand denominators; cancellation has no demand denominator. Sign, over/underprediction frequency and pairwise station correlation are in the full aggregate evidence. Aggregate MASE and NRMSE use complete, quality-accepted aggregate development history. Peaks use the maxima of the summed curves and only complete matched paths. Weekly peak results are based on 94 complete curves. XGBoost still underpredicts most peaks and has timing MAE around two days. The weekly seasonal baseline had lower peak magnitude MAE ({row(agg,672,'weekly_naive').peak_magnitude_mae_mw:.2f} MW), even though its overall curve MAE was higher ({row(agg,672,'weekly_naive').mae_mw:.2f} MW). The weekly assignment is for planning curves. Precise weekly peak timing and capacity alerts require separate validation.

## Operational readiness
The verified capabilities and proposed operations are distinct in the suitability CSV and JSON. SARIMAX and ETS use station-specific state; supply every post-state quarter-hour interval and restart from a compatible saved checkpoint. The verified SARIMAX candidate is a two-stage conditional estimate with seasonal residual dynamics and timestamp-only exogenous variables. Trees use a shared fixed-ID 31-column array, at least 673 aligned rows, training scales, lag and rolling statistics, calendar and lead. Both paths use a station availability gate of 168 of the latest 672 readings. A baseline or alternate family may also be unavailable when history is sparse.

One family should generate both outputs for each horizon: serve the per-station curve, then sum the same 31 output values at each lead. This is an arithmetic projection of the evaluated forecasts, so it requires no second model fit. The benchmark measures 31-station prediction and feature preparation or state update; it did not time the extra summation, ingestion, transport or dashboard rendering. Keep source timestamps, lead labels and artifact versions. Default no-output behavior when any aggregate station is missing. If an alternative is invoked, serve a coherent whole-family result and label it; a mixed-model partial sum was not evaluated.

The benchmark records warm median and P95, process peak RAM, artifact size and CPU under the measured single-thread host conditions. These are planning measurements, not service guarantees. Run ingestion, concurrency, backfill, restart, and missing-reading scenarios before committing to service targets. A 15-minute issue frequency after data acceptance is proposed; the retrospective schedule was less frequent. Refit frequency and drift thresholds need local evidence, and fixed saved parameters require no retraining for this assessment.

None of these fitted artifacts supports out-of-roster stations. ESCOM differs in station identities, scaling, demand patterns and data quality. Rebuild station mapping and scales, fit with adequate local history and compare on a truly unseen local period before operational use. FY2025-informed proposals also need independent confirmation on fresh unseen observations, even for Ausgrid. Obtain approval of these six assignments before generating any integration package.

## Supplementary evidence
- Individual and aggregate comparison CSVs include errors, peaks, coverage and compute; the matched baseline and aggregate paired tables document their own supports.
- [Individual error figure](figures/shortlist_individual_mae.png), [aggregate error figure](figures/shortlist_aggregate_mae.png), [weekly peak limits](figures/aggregate_weekly_peak_limits.png).
"""
 (ROOT/'final_model_selection_report.md').write_text(text,encoding='utf8')
 inputs=[AR/'aggregate_verification.json',AR/'aggregated_horizon_metrics.csv',AR/'error_cancellation_analysis.csv',AG/'aggregated_forecast_predictions.npz',
         ST/'comparison/fy2025/shared_metrics.csv',*[CR/x for x in ['paired_error_comparison.csv','statistical_significance_results.csv','standardised_runtime_benchmark.csv','development_vs_independent.csv','engineering_decision_matrix.csv','decision_matrix_sensitivity.csv']]]
 js(ROOT/'assessment_source_hashes.json',{str(p):sha(p) for p in inputs})
 files=sorted([*ROOT.glob('*.csv'),*ROOT.glob('*.json'),*ROOT.glob('*.md'),*ROOT.glob('*.py'),*FIG.glob('*')])
 zip_path=ROOT/'LUMEN_Final_Model_Selection.zip'
 with zipfile.ZipFile(zip_path,'w',zipfile.ZIP_DEFLATED) as z:
  for f in files: z.write(f,f.relative_to(ROOT).as_posix())
 with zipfile.ZipFile(zip_path) as z:
  assert z.testzip() is None and len(z.namelist())==len(files)
  for f in files:
   assert hashlib.sha256(z.read(f.relative_to(ROOT).as_posix())).hexdigest()==sha(f)
 print(zip_path,zip_path.stat().st_size,'bytes',len(files),'entries',flush=True)

if __name__=='__main__': main()

