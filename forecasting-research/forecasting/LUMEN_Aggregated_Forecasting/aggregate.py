"""Reproduce bottom-up evaluation from original FY2025 and development arrays."""
from agg_common import *
import argparse

PANELS=('matched_all_13','matched_ten_families')
MASK_KEYS=('all_families_plus_baselines__observed_points','all_ten_families__observed_points')

def providers():
    files={}
    for name in MODELS:
        base=STAT if name in MODELS[:5] else AI
        files[name]=(base/'results/independent_test'/f'{name}.npz','predicted')
    for name in BASE:
        files[name]=(STAT/'results/independent_test/references.npz',name)
    return files

def audit_inputs(paths):
    check_sources=[(AI/'comparison/evidence_manifest.json',PROJECT),
                   (STAT/'comparison/evidence_inventory.json',STAT)]
    hashes={}
    for manifest,root in check_sources:
        rows=json.loads(load_json(manifest))['artifacts']
        hashes.update({(root/r['path']).resolve():r['sha256'] for r in rows})
    records=[]
    for p in sorted({x.resolve() for x in paths}):
        observed=digest(p)
        expected=hashes.get(p)
        if expected is not None and expected!=observed:
            raise ValueError(f'Evidence hash changed: {p}')
        records.append(dict(path=str(p),sha256=observed,source_manifest_match=observed==expected if expected else None))
    (OUT/'input_integrity.json').write_text(json.dumps(records,indent=2),encoding='utf8')

def candidates(raw,accepted,dates,names,n):
    ref_files=[AI/'comparison/alignment/manifest.json',STAT/'comparison/alignment_verification.json']
    alignment=json.loads(load_json(ref_files[0]))['horizons']
    assert {r['horizon']:r['origins'] for r in alignment}==EXPECTED
    checks=json.loads(load_json(ref_files[1]))['horizons']
    assert {r['horizon_steps']:r['origins'] for r in checks}==EXPECTED
    scales_rows=[]
    ih={}
    touched=set(ref_files+[DEV,TEST,REG,CMP/'comparative_engineering_report.md'])
    aggregate_accepted=complete_total(accepted)
    fy_scale=scales(aggregate_accepted[:n])
    scales_rows.append(dict(stage='FY2025',fold='',training_end=str(dates[n-1]),**fy_scale))
    for h in H:
        path=STAT/'comparison/fy2025'/f'masks_h{h}.npz'
        source=AI/'comparison/alignment'/f'axes_masks_h{h}.npz'
        touched.update([path,source])
        source_hash=next(r['alignment_sha256'] for r in checks if r['horizon_steps']==h)
        exact(digest(source),source_hash,f'original AI alignment hash {h}')
        with np.load(path,allow_pickle=False) as z,np.load(source,allow_pickle=False) as q:
            for field in ('origins','stations','actual','target_timestamp','lead_quarters'):
                exact(z[field],q[field],f'{h}: {field}')
            exact(z['stations'],names,f'{h} station mapping')
            exact(z['lead_quarters'],np.arange(1,h+1),'lead cadence')
            o=z['origins']; t=z['target_timestamp']; actual=z['actual']
            cut=dates.get_indexer(pd.to_datetime(o.tolist()))
            assert len(o)==EXPECTED[h] and np.all(cut>=n-1)
            idx=cut[:,None]+np.arange(1,h+1)
            exact(t,dates.to_numpy(dtype='datetime64[m]')[idx],f'h{h} target timestamp grid')
            exact(actual,raw[idx],f'h{h} canonical actuals')
            complete=np.isfinite(actual).all(axis=2)
            masks={p:z[k].all(axis=2) for p,k in zip(PANELS,MASK_KEYS)}
        ih[h]=dict(actual=actual,total=complete_total(actual),complete=complete,origins=o,target_time=t,
                   panel=masks,ref=fy_scale,h=h)
    development={}
    for label in FOLDS:
        cut=int(dates.get_indexer([pd.Timestamp(label+' 23:45')])[0])
        ds=scales(aggregate_accepted[:cut+1])
        scales_rows.append(dict(stage='development',fold=label,training_end=str(dates[cut]),**ds))
        for h in H:
            path=STAT/'comparison/validation'/label/f'h{h}.npz'
            touched.add(path)
            with np.load(path,allow_pickle=False) as z:
                exact(z['stations'],names,'development station order')
                exact(z['lead_quarters'],np.arange(1,h+1),'development lead cadence')
                actual=z['actual']; times=z['target_timestamp']; origins=z['origins']
                exact(pd.Timestamp(str(origins[0])),dates[cut],'development issue')
                exact(times,dates.to_numpy(dtype='datetime64[m]')[(cut+np.arange(1,h+1))[None]],'development target time')
                exact(actual,raw[(cut+np.arange(1,h+1))[None]],'development original target values')
                masks={p:z[k].all(axis=2) for p,k in zip(PANELS,('all_families_plus_baselines','all_ten_families'))}
            development[(label,h)]=dict(path=path,actual=actual,total=complete_total(actual),complete=np.isfinite(actual).all(axis=2),
                 origins=origins,target_time=times,panel=masks,ref=ds,h=h)
    pd.DataFrame(scales_rows).to_csv(OUT/'aggregate_development_scales.csv',index=False)
    return ih,development,touched

def process(case,arr,model,stage,fold,acc,include_details=True):
    h=case['h']; y=case['total']; p=complete_total(arr); fit=case['ref']
    valid=np.isfinite(p); target=case['complete']; own=valid&target
    case.setdefault('pred',{})[model]=p
    case.setdefault('available',{})[model]=valid
    possible=target.size
    count_base=int(target.sum())
    coverage=dict(stage=stage,fold=fold,model=model,horizon_steps=h,scheduled_origins=len(case['origins']),possible_points=possible,
        eligible_actual_points=count_base,forecast_all31_points=int(valid.sum()),both_full_points=int(own.sum()),
        missing_actual_only=int((~target&valid).sum()),missing_forecast_only=int((target&~valid).sum()),
        missing_both=int((~target&~valid).sum()),missing_observation_cells=int((~np.isfinite(case['actual'])).sum()),
        target_availability_pct=100*ratio(count_base,possible),forecast_availability_pct=100*ratio(int(valid.sum()),possible),
        own_scoring_coverage_pct=100*ratio(int(own.sum()),count_base),
        matched_13_scored_points=int(case['panel']['matched_all_13'].sum()),
        matched_ten_scored_points=int(case['panel']['matched_ten_families'].sum()))
    acc['coverage'].append(coverage)
    for panel,mask in case['panel'].items():
        if panel=='matched_ten_families' and model in BASE:
            continue
        assert not (mask&~own).any()
        common=dict(stage=stage,fold=fold,panel=panel,model=model,horizon_steps=h)
        row=dict(**common,eligible_actual_points=count_base,scheduled_origins=len(y),
                 forecast_coverage_pct=coverage['own_scoring_coverage_pct'],common_scoring_coverage_pct=100*ratio(int(mask.sum()),count_base))
        row.update(score(y,p,mask,fit),**peaks(y,p,mask))
        acc['scores'].append(row)
        if not include_details or panel!='matched_all_13':
            continue
        acc['peak'].append(dict(common,**{k:v for k,v in row.items() if k.startswith('peak_') or k in
                                          ('complete_peak_curves','mean_shortfall_when_under_mw','actual_peak_time_shortfall_mw')}))
        used,i,j,a,f,at=peak_arrays(y,p,mask)
        for origin,ai,pi,am,pm,ap in zip(case['origins'][used],i,j,a,f,at):
            acc['events'].append(dict(**common,origin=str(origin),actual_peak_mw=am,predicted_peak_mw=pm,
                 magnitude_error_mw=pm-am,actual_peak_lead=int(ai+1),predicted_peak_lead=int(pi+1),
                 peak_time_error_minutes=int((pi-ai)*15),underprediction_mw=max(0,am-pm),under_at_actual_peak_mw=max(0,am-ap)))
        month=pd.to_datetime(case['origins'].tolist()).strftime('%Y-%m').to_numpy()
        for mo in np.unique(month):
            take=month==mo
            m=mask[take]
            acc['monthly'].append(dict(**common,issue_month=mo,scheduled_origins=int(take.sum()),
                eligible_actual_points=int(target[take].sum()),**score(y[take],p[take],m,fit),**peaks(y[take],p[take],m)))
        orig=case['actual'][mask]
        e=arr[mask].astype(float)-orig
        ind=float(np.abs(e).sum())
        agg=float(np.abs(p[mask]-y[mask]).sum())
        agg_abs_actual=float(np.abs(y[mask]).sum())
        denominator=float(np.abs(orig).sum())
        ind_w=100*ratio(ind,denominator)
        agg_w=100*ratio(agg,agg_abs_actual)
        cancel=1-ratio(agg,ind)
        if len(e)>1:
            with np.errstate(divide='ignore',invalid='ignore'):
                corr=np.corrcoef(e,rowvar=False)
            upper=corr[np.triu_indices(31,1)]
        else:
            corr=np.full((31,31),np.nan)
            upper=np.array([])
        acc['corr'][(h,model)]=corr
        signed=p[mask]-y[mask]
        acc['cancel'].append(dict(**common,scored_aggregate_points=len(e),individual_station_points=len(e)*31,
            sum_station_absolute_errors_mw=ind,sum_absolute_aggregate_errors_mw=agg,
            cancellation_ratio=cancel,error_retained_ratio=ratio(agg,ind),
            station_actual_absolute_total_mw=denominator,aggregate_actual_absolute_total_mw=agg_abs_actual,
            individual_pooled_wape_pct=ind_w,aggregate_wape_pct=agg_w,wape_change_percentage_points=agg_w-ind_w,
            mean_pairwise_station_error_correlation=float(upper[np.isfinite(upper)].mean()) if np.isfinite(upper).any() else np.nan,
            median_pairwise_station_error_correlation=float(np.median(upper[np.isfinite(upper)])) if np.isfinite(upper).any() else np.nan,
            pairs_with_defined_correlations=int(np.isfinite(upper).sum()),
            aggregate_overprediction_pct=100*ratio(int((signed>0).sum()),len(signed)),
            aggregate_underprediction_pct=100*ratio(int((signed<0).sum()),len(signed)),
            aggregate_overprediction_total_mw=float(signed[signed>0].sum()),
            aggregate_underprediction_total_mw=float(-signed[signed<0].sum()),aggregate_bias_mw=row['bias_mw']))

def verify_case(case):
    for panel,names in zip(PANELS,(ALL,MODELS)):
        projected=case['complete']&np.logical_and.reduce([case['available'][k] for k in names])
        exact(projected,case['panel'][panel],f'{panel}: recomputed aggregate support')

def improvements(df):
    keys=['stage','fold','panel','horizon_steps']
    extra=['issue_month'] if 'issue_month' in df else []
    keys+=extra
    for baseline in BASE:
        reference=df[df.model==baseline].set_index(keys).mae_mw
        ref=pd.MultiIndex.from_frame(df[keys]).map(reference)
        df[f'{baseline}_mae_improvement_pct']=np.where(ref>EPS,100*(1-df.mae_mw/ref),np.nan)
    return df

def pack_cases(ih,development,names,out):
    arrays=dict(stations=names,models=np.asarray(ALL),horizons=np.asarray(H),stage=np.array('bottom-up; MW'))
    for label,case in [(f'fy2025_h{h}',c) for h,c in ih.items()]+[(f'dev_{f}_h{h}',c) for (f,h),c in development.items()]:
        fields=dict(actual_mw=case['total'],predicted_mw=np.stack([case['pred'][k] for k in ALL]),
             origins=case['origins'],target_timestamp=case['target_time'],actual_all31=case['complete'],
             forecast_all31=np.stack([case['available'][k] for k in ALL]),lead_quarters=np.arange(1,case['h']+1),
             **case['panel'])
        fields['error_mw']=fields['predicted_mw']-fields['actual_mw']
        for key,val in fields.items():
            arrays[f'{label}__{key}']=val
    np.savez_compressed(out,**arrays)

def main():
    raw,accepted,dates,names,n,metadata=data()
    ih,dev,paths=candidates(raw,accepted,dates,names,n)
    paths.update(f for f,k in providers().values())
    audit_inputs(paths)
    acc={k:[] for k in ('scores','coverage','peak','events','monthly','cancel')}
    acc['corr']={}
    # The notebook example is an exact full 96-step issue on the primary original archive.
    ix=np.flatnonzero(ih[96]['panel']['matched_all_13'].all(axis=1))[0]
    compact={}
    for name,(file,key) in providers().items():
        with np.load(file,allow_pickle=False) as z:
            exact(z['stations'],names,f'{name} registry')
            exact(z['lead_quarters'],np.arange(1,673),f'{name} native paths')
            arr=z[key]
            original=z['actual']
            origins=z['origins']
        for h,case in ih.items():
            count=len(case['origins'])
            exact(origins[:count],case['origins'],f'{name} origin')
            exact(original[:count,:h],case['actual'].astype(original.dtype),f'{name} official observations')
            process(case,arr[:count,:h],name,'FY2025','',acc)
        compact[name]=arr[ix,:96]
        print('Aggregated FY2025',name,flush=True)
    for (label,h),case in dev.items():
        with np.load(case['path'],allow_pickle=False) as z:
            for name in ALL:
                process(case,z[name],name,'development',label,acc,include_details=False)
    for case in [*ih.values(),*dev.values()]:
        verify_case(case)
    scores=improvements(pd.DataFrame(acc['scores']))
    scores.to_csv(OUT/'aggregated_model_metrics.csv',index=False)
    ranked=scores[(scores.stage=='FY2025')&(scores.panel=='matched_all_13')].copy()
    ranked['retrospective_mae_rank_within_ten']=np.nan
    is_model=ranked.model.isin(MODELS)
    ranked.loc[is_model,'retrospective_mae_rank_within_ten']=ranked[is_model].groupby('horizon_steps').mae_mw.rank(method='min')
    ranked.to_csv(OUT/'aggregated_horizon_metrics.csv',index=False)
    monthly=improvements(pd.DataFrame(acc['monthly']))
    monthly.to_csv(OUT/'aggregated_monthly_metrics.csv',index=False)
    pd.DataFrame(acc['coverage']).to_csv(OUT/'aggregated_coverage_report.csv',index=False)
    pd.DataFrame(acc['peak']).to_csv(OUT/'aggregated_peak_demand_metrics.csv',index=False)
    pd.DataFrame(acc['events']).to_csv(OUT/'aggregate_peak_events.csv',index=False)
    cancel=pd.DataFrame(acc['cancel'])
    cancel.to_csv(OUT/'error_cancellation_analysis.csv',index=False)
    paired=cancel[['horizon_steps','model','scored_aggregate_points','individual_station_points','individual_pooled_wape_pct','aggregate_wape_pct','wape_change_percentage_points','cancellation_ratio']].copy()
    for col,rank in [('individual_pooled_wape_pct','retrospective_individual_rank_within_ten'),('aggregate_wape_pct','retrospective_aggregate_rank_within_ten')]:
        keep=paired.model.isin(MODELS)
        paired.loc[keep,rank]=paired[keep].groupby('horizon_steps')[col].rank(method='min')
    paired.to_csv(OUT/'individual_vs_aggregate_comparison.csv',index=False)
    np.savez_compressed(OUT/'error_correlations.npz',stations=names,
                         **{f'h{h}__{m}':c for (h,m),c in acc['corr'].items()})
    rows=[]
    for (h,model),corr in acc['corr'].items():
        rows.extend(dict(horizon_steps=h,model=model,station_a=names[i],station_b=names[j],pearson_r=corr[i,j])
                    for i in range(31) for j in range(i+1,31))
    pd.DataFrame(rows).to_csv(OUT/'station_error_correlations.csv',index=False)
    pack_cases(ih,dev,names,ROOT/'aggregated_forecast_predictions.npz')
    np.savez_compressed(OUT/'saved_issue_notebook_fixture.npz',stations=names,origins=ih[96]['origins'][[ix]],
         lead_quarters=np.arange(1,97),target_timestamp=ih[96]['target_time'][ix],actual=ih[96]['actual'][ix],
         scale_mean_absolute=ih[96]['ref']['mean_absolute_training_mw'],scale_mase=ih[96]['ref']['mase_lag96_scale_mw'],
         source=np.array('Original FY2025 saved h96 issue, earliest complete matched curve'),**compact)
    observed=complete_total(raw)
    trace=pd.DataFrame(dict(timestamp=dates,observed_aggregate_mw=observed,
         eligible_development_aggregate_mw=np.where(np.arange(len(raw))<n,complete_total(accepted),np.nan),
         original_station_count=np.isfinite(raw).sum(axis=1)))
    trace.to_csv(WORK/'aggregate_history.csv',index=False)
    table=pd.DataFrame(dict(station_id=[f'S{j+1:02d}' for j in range(31)],original_station_name=names,
         voltage_suffix=[str(n).split()[-1] for n in names]))
    table.to_csv(OUT/'station_scope.csv',index=False)
    (OUT/'aggregation_manifest.json').write_text(json.dumps(dict(stations=names.tolist(),origins=EXPECTED,models=MODELS,baselines=BASE,
        primary_panel='matched_all_13',secondary_panel='matched_ten_families',target='Combined recorded demand, fixed 31 selected Ausgrid zone substations',
        registered_masks=MASK_KEYS,scope_limits='Historical meter topology and switching maps were not established',
        no_retraining=True,canonical_metadata=metadata,notebook_issue=str(ih[96]['origins'][ix])),indent=2),encoding='utf8')
    print('Aggregate tables and forecast arrays saved',flush=True)
if __name__=='__main__':
    main()

