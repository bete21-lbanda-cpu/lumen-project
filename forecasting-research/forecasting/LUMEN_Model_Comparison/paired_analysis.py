"""Paired FY2025 tests using one panel-weighted cluster per forecast origin."""
from common import *
import itertools
import json
import numpy as np
import pandas as pd
from scipy.stats import norm

LENGTHS=(7,14,28)
PRIMARY=14
DRAWS=19999
SEED=57209
PRACTICAL_MW=.10

def holm(values):
    values=np.asarray(values,float)
    valid=np.flatnonzero(np.isfinite(values))
    ids=valid[np.argsort(values[valid],kind='stable')]
    result=np.full(len(values),np.nan)
    result[ids]=np.minimum(1,np.maximum.accumulate(values[ids]*(len(ids)-np.arange(len(ids)))))
    return result

def block_means(count,sums,length,random):
    n=len(count)
    units=np.column_stack([count,sums])
    prefix=np.vstack([np.zeros(units.shape[1]),units.cumsum(axis=0)])
    chunks,last=divmod(n,length)
    result=[]
    for start in range(0,DRAWS,500):
        m=min(DRAWS-start,500)
        indices=random.integers(0,n-length+1,size=(m,chunks))
        accum=(prefix[indices+length]-prefix[indices]).sum(axis=1)
        if last:
            # Truncate the final full sampled block to reach the issue count.
            ones=random.integers(0,n-length+1,size=m)
            accum+=prefix[ones+last]-prefix[ones]
        result.append(accum[:,1:]/accum[:,[0]])
    return np.vstack(result)

def hac(difference,counts,bandwidth):
    n=len(counts)
    delta=difference.sum()/counts.sum()
    influence=(difference-delta*counts)/counts.mean()
    variance=(influence@influence)/n
    for lag in range(1,bandwidth+1):
        variance+=2*(1-lag/(bandwidth+1))*(influence[lag:]@influence[:-lag])/n
    if not np.isfinite(variance) or variance<=0:
        return np.nan,np.nan,np.nan
    se=np.sqrt(variance/n)
    z=delta/se
    return se,z,2*norm.sf(abs(z))

def evidence(h):
    with np.load(SHARED/f'masks_h{h}.npz',allow_pickle=False) as z:
        mask=z['all_ten_families__observed_points']
        actual=z['actual']; stations=z['stations']; origins=z['origins']
    n=len(origins)
    counts=mask.sum(axis=(1,2))
    ae=[]; se=[]
    for model in MODELS:
        root=STAT if model in STATS else AI
        with np.load(root/'results/independent_test'/f'{model}.npz',allow_pickle=False) as z:
            assert np.array_equal(z['origins'][:n],origins) and np.array_equal(z['stations'],stations)
            pred=z['predicted'][:n,:h]
            assert not np.any(mask&~np.isfinite(pred))
            z_actual=z['actual'][:n,:h]
            assert np.array_equal(z_actual,actual.astype(z_actual.dtype),equal_nan=True)
            err=np.where(mask,pred-actual,0.)
        ae.append(np.abs(err).sum(axis=(1,2)))
        se.append(np.square(err).sum(axis=(1,2)))
    summed=np.column_stack(ae+se)
    assert int(counts.sum())>0
    observed_average=float(np.abs(actual[mask]).mean())
    return counts,summed,origins,observed_average

def classify(low,high,band=PRACTICAL_MW):
    if high < -band:
        return 'model A lower by more than exploratory band'
    if low > band:
        return 'model B lower by more than exploratory band'
    if low>=-band and high<=band:
        return 'interval within exploratory band'
    return 'inconclusive relative to exploratory band'

def main():
    effects=[]; tests=[]; cis=[]; losses=[]
    cross=pd.read_csv(SHARED/'shared_metrics.csv',usecols=['model','horizon_steps','panel','cohort','station','aggregation','breakdown','mae_mw','rmse_mw','scored_points'])
    cross=cross[(cross.panel=='all_ten_families')&(cross.cohort=='observed_points')&(cross.station=='ALL')&
                (cross.aggregation=='pooled_points')&(cross.breakdown=='all')].set_index(['model','horizon_steps'])
    for h in HS:
        counts,values,origins,avg=evidence(h)
        n=len(counts); total=counts.sum()
        means=values.sum(axis=0)/total
        for k,model in enumerate(MODELS):
            original=cross.loc[(model,h)]
            np.testing.assert_allclose([means[k],means[k+len(MODELS)]],[original.mae_mw,original.rmse_mw**2],
                                      rtol=1e-10,atol=1e-10)
            assert original.scored_points==total
            losses.extend(dict(horizon_steps=h,origin=str(o),model=model,common_points=int(c),
                               summed_absolute_error_mw=float(a),summed_squared_error_mw2=float(b))
                          for o,c,a,b in zip(origins,counts,values[:,k],values[:,k+len(MODELS)]))
        bootstrap={length:block_means(counts,values,length,np.random.default_rng(SEED+h*31+length)) for length in LENGTHS}
        for metric,offset,units in [('absolute_error',0,'MW'),('squared_error',len(MODELS),'MW²')]:
            for i,j in itertools.combinations(range(len(MODELS)),2):
                pair=dict(horizon_steps=h,loss=metric,units=units,model_a=MODELS[i],model_b=MODELS[j])
                k,l=i+offset,j+offset
                a,b=means[k],means[l]
                delta=a-b
                row=dict(**pair,common_points=int(total),issue_clusters=n,contributing_issue_clusters=int((counts>0).sum()),
                         mean_loss_a=a,mean_loss_b=b,difference_a_minus_b=delta,
                         difference_pct_of_b=100*delta/b if b>1e-12 else np.nan,
                         rmse_difference_mw=np.sqrt(a)-np.sqrt(b) if offset else np.nan,
                         mean_abs_actual_mw=avg,
                         delta_pct_of_mean_demand=100*delta/avg if not offset and avg>1e-12 else np.nan)
                for length,draws in bootstrap.items():
                    boot=draws[:,k]-draws[:,l]
                    centered=boot-boot.mean()
                    qlo,qhi=np.quantile(centered,[.025,.975])
                    low,high=delta-qhi,delta-qlo
                    # Centering removes the bootstrap's edge-weight bias under the null.
                    p=(np.count_nonzero(abs(centered)>=abs(delta))+1)/(DRAWS+1)
                    tail=classify(low,high) if not offset else ''
                    cis.append(dict(**pair,method='centered moving-block bootstrap',block_or_bandwidth_issues=length,
                                    issue_clusters=n,point_estimate=delta,ci95_low=low,ci95_high=high,
                                    practical_reference_band_mw=PRACTICAL_MW if not offset else np.nan,
                                    engineering_flag=tail,bootstrap_draws=DRAWS))
                    tests.append(dict(**pair,method='centered moving-block bootstrap',block_or_bandwidth_issues=length,
                                       primary=length==PRIMARY,statistic=np.nan,p_raw=p,
                                       approximation='finite number of issue clusters; treats one fiscal year as weakly dependent'))
                    if length==PRIMARY:
                        row.update(primary_ci95_low=low,primary_ci95_high=high,engineering_flag=tail)
                        if not offset:
                            row['engineering_flag_band_0p05_mw']=classify(low,high,.05)
                            row['engineering_flag_band_0p20_mw']=classify(low,high,.20)
                    se,z,p=hac(values[:,k]-values[:,l],counts,length)
                    cis.append(dict(**pair,method='DM-style Bartlett HAC, ratio influence',
                                    block_or_bandwidth_issues=length,issue_clusters=n,point_estimate=delta,
                                    ci95_low=delta-1.95996398454*se,ci95_high=delta+1.95996398454*se))
                    tests.append(dict(**pair,method='DM-style Bartlett HAC, ratio influence',
                                      block_or_bandwidth_issues=length,primary=False,statistic=z,p_raw=p,
                                      approximation='asymptotic normal; descriptive sensitivity'))
                effects.append(row)
        print('Paired analyses',h,'issues',n,'points',int(total),flush=True)
    test=pd.DataFrame(tests)
    test['p_holm']=np.nan
    test['correction_family']=''
    # Adjust all pairs, horizons and both losses jointly within each method and setting.
    for (method,length),rows in test.groupby(['method','block_or_bandwidth_issues']):
        ix=rows.index
        test.loc[ix,'p_holm']=holm(rows.p_raw)
        test.loc[ix,'correction_family']=f'{method}; {length} issues; 45 pairs × 3 horizons × 2 losses'
    test['reject_holm_005']=pd.array(test.p_holm.lt(.05).where(test.p_holm.notna()),dtype='boolean')
    pd.DataFrame(losses).to_csv(OUT/'origin_loss_sufficient_statistics.csv',index=False)
    pd.DataFrame(effects).to_csv(OUT/'paired_error_comparison.csv',index=False)
    test.to_csv(OUT/'statistical_significance_results.csv',index=False)
    pd.DataFrame(cis).to_csv(OUT/'confidence_intervals.csv',index=False)
    (OUT/'paired_inference_settings.json').write_text(json.dumps(dict(bootstrap_lengths=LENGTHS,primary_length=PRIMARY,
        bootstrap_replicates=DRAWS,moving_blocks='noncircular; truncate last sampled block',seed=SEED,
        effect_sign='loss of A minus loss of B',hypotheses_primary=270,practical_reference_band_mw=PRACTICAL_MW),indent=2))

if __name__=='__main__':
    main()

