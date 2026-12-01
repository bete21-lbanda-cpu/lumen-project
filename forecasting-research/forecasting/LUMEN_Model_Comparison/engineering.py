"""Consolidate the established scoring panels and explore engineering weights."""
from common import *
import json
import numpy as np
import pandas as pd

CRIT=('accuracy','reliability_coverage','station_consistency','peak_demand','temporal_consistency',
      'computational_efficiency','generalisation','deployment_suitability')
WEIGHTS=np.array([30,15,15,10,10,10,5,5],dtype=float)
SCENARIOS={
    'proposed_weights':WEIGHTS,
    'accuracy_emphasis':[45,12,10,8,8,7,5,5],
    'peak_emphasis':[23,14,12,27,9,6,4,5],
    'compute_emphasis':[23,12,12,8,10,25,5,5],
    'reliability_consistency':[22,30,18,8,10,5,2,5],
    'equal_weights':[12.5]*8,
    'omit_generalisation_proxy':[35,15,15,10,10,10,0,5],
}

def pooled(frame):
    return frame[frame.aggregation=='pooled_points']

def ten(frame):
    return frame[(frame.panel=='all_ten_families')&(frame.cohort=='observed_points')]

def select(frame,breakdown,station='ALL'):
    return frame[(frame.breakdown==breakdown)&(frame.station==station)]

def normalized(values,prefer_high=False):
    v=values.astype(float)
    finite=v[np.isfinite(v)]
    if len(finite)!=len(v):
        return pd.Series(np.nan,index=v.index)
    lo,hi=finite.min(),finite.max()
    if np.isclose(hi,lo,rtol=1e-10,atol=1e-12):
        return pd.Series(50.,index=v.index)
    result=100*(v-lo)/(hi-lo)
    return result if prefer_high else 100-result

def month_counts(h):
    with np.load(SHARED/f'masks_h{h}.npz',allow_pickle=False) as z:
        dates=pd.to_datetime(z['origins'].tolist())
    return pd.Series(dates.strftime('%Y-%m')).value_counts()

def dev_vs_test(overall):
    dev=pd.read_csv(STAT/'results/validation/shared_validation_metrics.csv')
    d=select(pooled(ten(dev)),'all')
    d=d[d.model.isin(MODELS)]
    rows=[]
    for (h,model),part in d.groupby(['horizon_steps','model']):
        scored=part[(part.scored_points>0)&part.mae_mw.notna()]
        # Use the actual number of scored pairs, like the held-out pooled estimator.
        dev_mae=np.average(scored.mae_mw,weights=scored.scored_points)
        dev_rmse=np.sqrt(np.average(np.square(scored.rmse_mw),weights=scored.scored_points))
        test=overall.loc[(h,model)]
        growth=100*(test.mae_mw-dev_mae)/dev_mae if dev_mae>0 else np.nan
        rows.append(dict(model=model,horizon_steps=h,planned_development_origins=part.validation_origin.nunique(),
            scored_development_origins=scored.validation_origin.nunique(),development_points=int(scored.scored_points.sum()),
            development_mae_mw=dev_mae,development_rmse_mw=dev_rmse,fy2025_points=int(test.scored_points),
            fy2025_mae_mw=test.mae_mw,fy2025_rmse_mw=test.rmse_mw,
            mae_increase_mw=test.mae_mw-dev_mae,relative_mae_increase_pct=growth,
            generalisation_proxy_loss_pct=max(0.,growth) if np.isfinite(growth) else np.nan))
    result=pd.DataFrame(rows)
    result.to_csv(OUT/'development_vs_independent.csv',index=False)
    return result.set_index(['horizon_steps','model'])

def summary():
    raw=pd.read_csv(SHARED/'shared_metrics.csv')
    ten_frame=ten(raw)
    common=pooled(ten_frame)
    models=common[common.model.isin(MODELS)]
    basic=select(models,'all').set_index(['horizon_steps','model'])
    scales=pd.read_csv(STAT/'comparison/development_metric_scales.csv').set_index('station')
    station=models[(models.breakdown=='all')&(models.station!='ALL')].copy()
    station['mae_pct_of_development_mean_load']=100*station.mae_mw/station.station.map(scales.mean_absolute_development_mw)
    station['station_rank_mae']=station.groupby(['horizon_steps','station']).mae_mw.rank(method='min')
    station['station_rank_relative_mae']=station.groupby(['horizon_steps','station']).mae_pct_of_development_mean_load.rank(method='min')
    station.to_csv(OUT/'station_consistency.csv',index=False)
    mon=ten_frame[(ten_frame.breakdown=='issue_month')&(ten_frame.station=='ALL')].copy()
    mon['scheduled_issue_count']=0
    for h in HS:
        idx=mon.horizon_steps==h
        mon.loc[idx,'scheduled_issue_count']=mon.loc[idx,'group'].map(month_counts(h))
    mon['used_in_temporal_criterion']=mon.scheduled_issue_count>=7
    mon['within_month_rank_mae']=mon.groupby(['horizon_steps','group','aggregation']).mae_mw.rank(method='min')
    mon.to_csv(OUT/'monthly_consistency.csv',index=False)
    peak=ten_frame[(ten_frame.breakdown.isin(['demand_period','day_type']))|
                    ((ten_frame.breakdown=='all')&(ten_frame.station=='ALL'))].copy()
    peak['analysis_type']=np.where(peak.breakdown=='all','complete-curve peak','time-of-target subgroup')
    peak.to_csv(OUT/'peak_demand_analysis.csv',index=False)
    lead=ten_frame[ten_frame.breakdown=='lead'].copy()
    lead['lead_minutes']=lead.group.astype(int)*15
    lead.to_csv(OUT/'lead_time_analysis.csv',index=False)
    cov=raw[(raw.breakdown=='all')&(raw.cohort=='observed_points')].copy()
    cov.to_csv(OUT/'forecast_coverage.csv',index=False)
    refs=select(raw[(raw.panel=='all_families_plus_baselines')&(raw.cohort=='observed_points')],'all')
    refs.to_csv(OUT/'baseline_comparison.csv',index=False)
    means=dev_vs_test(basic)
    return raw,basic,station,mon,means

def build_matrix(basic,station,mon,means,raw,runtime):
    rows=[]
    individual=select(pooled(raw[(raw.panel=='individual')&(raw.cohort=='observed_points')]),'all').set_index(['horizon_steps','model'])
    runtime=runtime.set_index(['horizon_steps','family'])
    for h in HS:
        for model in MODELS:
            base=basic.loc[(h,model)]
            indiv=individual.loc[(h,model)]
            r=runtime.loc[(h,model)]
            st=station[(station.horizon_steps==h)&(station.model==model)].mae_pct_of_development_mean_load
            month=mon[(mon.horizon_steps==h)&(mon.model==model)&(mon.aggregation=='pooled_points')&
                      mon.used_in_temporal_criterion].mae_mw
            rows.append(dict(horizon_steps=h,model=model,shared_mae_mw=base.mae_mw,shared_rmse_mw=base.rmse_mw,
                individual_target_coverage_pct=100*indiv.coverage,forecast_issue_point_availability_pct=100*(1-indiv.unavailable_forecast_rate),
                station_p90_relative_mae_pct=st.quantile(.9),station_relative_mae_iqr_pct=st.quantile(.75)-st.quantile(.25),
                peak_magnitude_mae_mw=base.peak_mae_mw,peak_timing_mae_hours=base.peak_timing_mae_hours,
                month_p90_mae_mw=month.quantile(.9),month_relative_mae_iqr=(month.quantile(.75)-month.quantile(.25))/month.median(),
                months_in_temporal_score=month.count(),warm_median_ms=r.warm_median_ms,warm_p95_ms=r.warm_p95_ms,
                peak_working_set_mib=r.peak_working_set_request_phase_mib,deployment_artifact_size_bytes=r.model_size_bytes,
                recalled_artifact_loading_median_ms=r.subsequent_load_median_ms,
                generalisation_proxy_loss_pct=means.loc[(h,model),'generalisation_proxy_loss_pct']))
    mat=pd.DataFrame(rows)
    groups=mat.groupby('horizon_steps',sort=False)
    components={
       'accuracy': [('shared_mae_mw',False),('shared_rmse_mw',False)],
       'reliability_coverage':[('individual_target_coverage_pct',True),('forecast_issue_point_availability_pct',True)],
       'station_consistency':[('station_p90_relative_mae_pct',False),('station_relative_mae_iqr_pct',False)],
       'peak_demand':[('peak_magnitude_mae_mw',False),('peak_timing_mae_hours',False)],
       'temporal_consistency':[('month_p90_mae_mw',False),('month_relative_mae_iqr',False)],
       'computational_efficiency':[('warm_p95_ms',False),('peak_working_set_mib',False),
                                   ('deployment_artifact_size_bytes',False),('recalled_artifact_loading_median_ms',False)],
       'generalisation':[('generalisation_proxy_loss_pct',False)]}
    for criterion,spec in components.items():
        names=[]
        for name,high in spec:
            col='normalized_'+name
            mat[col]=groups[name].transform(lambda a:normalized(a,high))
            names.append(col)
        mat[criterion]=mat[names].mean(axis=1,skipna=False)
    mat['deployment_suitability']=np.nan
    mat['deployment_suitability_status']='Human assessment pending'
    for criterion,w in zip(CRIT,WEIGHTS):
        mat['proposed_weight_pct_'+criterion]=w
    fields=list(CRIT[:-1])
    if not mat[fields].notna().all().all():
        raise ValueError('An objective criterion is unavailable across at least one comparison panel')
    mat['measured_proposed_weight_pct']=WEIGHTS[:-1].sum()
    mat['proposed_conditional_score']=mat[fields].to_numpy()@(WEIGHTS[:-1]/WEIGHTS[:-1].sum())
    # Explicitly reflect the unresolved 5% rather than silently scoring it.
    mat['proposed_full_score_lower_if_human_0']=mat.proposed_conditional_score*.95
    mat['proposed_full_score_upper_if_human_100']=mat.proposed_conditional_score*.95+5.
    mat['scenario_status']='Exploratory; omitted human criterion in conditional scores'
    mat.to_csv(OUT/'engineering_decision_matrix.csv',index=False)
    sensitivity=[]
    for h,section in mat.groupby('horizon_steps',sort=True):
        scores=section[fields].to_numpy()
        ids=section.model.to_numpy()
        for name,w in SCENARIOS.items():
            w=np.asarray(w,float)
            assert np.isclose(w.sum(),100)
            active=w[:-1]
            v=scores@(active/active.sum())
            rank=pd.Series(-v).rank(method='min').to_numpy()
            for model,score,r in zip(ids,v,rank):
                sensitivity.append(dict(horizon_steps=h,model=model,scenario=name,conditional_score=score,
                    conditional_rank=r,measured_weight_pct=float(active.sum()),unscored_weight_pct=float(w[-1]),
                    **dict(zip(['weight_pct_'+c for c in CRIT],w))))
        # Concentration 100 perturbs proposed weights without assigning human scores.
        draws=np.random.default_rng(10379+h).dirichlet(WEIGHTS,size=2000)
        v=(draws[:,:-1]/draws[:,:-1].sum(axis=1,keepdims=True))@scores.T
        # Ranks use each draw; exact ties share the lowest tied rank.
        ranks=1+np.sum(v[:,:,None]<v[:,None,:],axis=2)
        for i,model in enumerate(ids):
            sensitivity.append(dict(horizon_steps=h,model=model,scenario='dirichlet_weight_perturbation',
                conditional_score=v[:,i].mean(),conditional_rank=ranks[:,i].mean(),rank_p05=np.quantile(ranks[:,i],.05),
                rank_p95=np.quantile(ranks[:,i],.95),rank_one_fraction=(ranks[:,i]==1).mean(),
                conditional_score_p05=np.quantile(v[:,i],.05),conditional_score_p95=np.quantile(v[:,i],.95),
                measured_weight_pct=100*(1-draws[:,-1].mean()),unscored_weight_pct=100*draws[:,-1].mean(),draws=len(draws),
                **dict(zip(['weight_pct_'+c for c in CRIT],100*draws.mean(axis=0)))))
    pd.DataFrame(sensitivity).to_csv(OUT/'decision_matrix_sensitivity.csv',index=False)
    (OUT/'decision_scoring_rules.json').write_text(json.dumps(dict(
       normalization='within-horizon ten-family linear min–max; tie 50; metric direction declared',
       criteria=components,proposed_weights=dict(zip(CRIT,WEIGHTS.tolist())),
       scenario_weights={k:list(v) for k,v in SCENARIOS.items()},
       deployment_suitability='Unscored; engineer assesses live adapter fit, maintainability, observability, support and operational acceptance.',
       generalisation='Positive relative MAE increase from weighted development scores to FY2025: sparse development and distribution differences limit interpretation.',
       monthly='At least seven scheduled issue times for temporal criterion; CSV retains all months.',
       scenarios='Conditional ranks omit the 5% human criterion and rescale remaining weights. Dirichlet results are scenario frequencies, not probabilities of deployment fitness.',
       guard='No new training. Results examined before weighting. Accuracy, station, peak, temporal and generalisation partly overlap.',
       uncertainty='Conditional inputs use observed estimates. Final full-score intervals allow an unscored human score anywhere on 0–100.'
       ),indent=2),encoding='utf8')

def main():
    raw,basic,station,mon,means=summary()
    runtime=pd.read_csv(OUT/'standardised_runtime_benchmark.csv')
    build_matrix(basic,station,mon,means,raw,runtime)
    print('Saved consistency and exploratory sensitivity tables',flush=True)

if __name__=='__main__':
    main()

