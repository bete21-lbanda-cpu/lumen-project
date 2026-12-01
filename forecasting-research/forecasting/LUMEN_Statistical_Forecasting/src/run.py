"""Master runner for the station-specific statistical experiment."""
import argparse
import logging
import traceback
from common import *
from stat_models import fit_station,predict_saved
logging.getLogger('cmdstanpy').setLevel(logging.WARNING)

def atomic_npz(path,**arrays):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.stem+'.tmp.npz')
    np.savez_compressed(tmp,**arrays)
    tmp.replace(path)

def stage_folder(stage,origin,family,candidate):
    if stage=='final':
        return ROOT/'models'/family
    return ROOT/'checkpoints'/stage/origin[:10]/family/f'candidate_{candidate}'

def config_json():
    return ROOT/'configs/statistical_model_configurations.json'

def model_fit(stage,family,candidate,origin,idx,station,cut,clean,dates,retry=False):
    folder=stage_folder(stage,origin,family,candidate)
    path=folder/f's{idx:02d}.json'
    status=folder/f's{idx:02d}.status.json'
    config=GRID[family][candidate]
    if status.exists() and not retry:
        previous=load(status)
        if previous['status']!='ok':
            return None,previous
        if sha(path)==previous['artifact_sha256']:
            return load(path),previous
        raise ValueError(f'Artifact checksum mismatch: {path}')
    started=time.perf_counter(); cpu=time.process_time()
    try:
        info,attempts=fit_station(family,config,clean[:cut+1,idx],dates[:cut+1])
        seconds=time.perf_counter()-started
        fit_cpu=time.process_time()-cpu
        info.update(experiment='lumen_statistical_v1',station=str(station),station_index=idx,
                    frequency_minutes=15,history_rule='Reapply development quarantine. Preserve missing grid ticks and replay only through issue.',
                    state_update='Deterministic predict-then-observe conditional recursion with fixed parameters' if family!='prophet' else 'Fixed fitted trend and seasonality; calendar projection',
                    training_source_sha256=load(ROOT/'results/data_quality/dataset_hash_manifest.json')['sha256'][DEV.relative_to(PARENT).as_posix()])
        instant=np.array([cut])
        began=time.perf_counter()
        pred=predict_saved(info,clean[:cut+1,idx],dates[:cut+1],instant)
        inference=time.perf_counter()-began
        info['reference_forecast_mw']=pred[0].tolist()
        js(path,info)
        loaded=load(path)
        check=predict_saved(loaded,clean[:cut+1,idx],dates[:cut+1],instant)
        np.testing.assert_allclose(pred,check,rtol=1e-9,atol=1e-8)
        record=dict(stage=stage,family=family,candidate=candidate,origin=origin,station=str(station),station_index=idx,
                    status='ok',converged=True,attempts=attempts,fitting_seconds=seconds,fit_process_cpu_seconds=fit_cpu,
                    single_issue_inference_seconds=inference,peak_process_rss_mb=peak_ram(),model_bytes=path.stat().st_size,
                    artifact=str(path.relative_to(ROOT)),artifact_sha256=sha(path),reload_max_abs_mw=float(np.max(abs(check-pred))),
                    training_start=info['training_start'],training_end=info['training_end'],observed=info['observed'],
                    span_steps=info['span_steps'],fit_tuples=info.get('fit_tuples'),config=config)
        js(status,record)
        return loaded,record
    except Exception as ex:
        record=dict(stage=stage,family=family,candidate=candidate,origin=origin,station=str(station),station_index=idx,
                    status='failure',converged=False,fitting_seconds=time.perf_counter()-started,
                    fit_process_cpu_seconds=time.process_time()-cpu,config=config,
                    attempts=getattr(ex,'attempts',[]),failure=str(ex),traceback=traceback.format_exc())
        if status.exists() and retry:
            js(status.with_name(status.stem+f'.previous_{time.time_ns()}.json'),load(status))
        js(status,record)
        print('FAILURE',family,station,str(ex),flush=True)
        return None,record

def issue_eligible(clean,origins):
    present=np.isfinite(clean)
    prefix=np.vstack([np.zeros((1,clean.shape[1]),dtype='int32'),np.cumsum(present,axis=0,dtype='int32')])
    return (prefix[origins+1]-prefix[np.maximum(0,origins+1-H)])>=168

def forecast_stage(stage,raw,clean,dates,names,labels,selected=None,retry=False):
    origins=dates.get_indexer([pd.Timestamp(stamp) for stamp in labels])
    if np.any(origins<0):
        raise ValueError('Missing approved development issue')
    axes=origins if stage!='final' else np.array([len(raw)-1])
    root=ROOT/'results'/('validation' if stage=='final' else stage)
    if stage=='pilot':
        stations=[str(n) for n in load(AI/'results/pilot/stations.json')]
        idx=[names.tolist().index(n) for n in stations]
    else:
        stations=names.tolist()
        idx=list(range(len(names)))
    for label,cut in zip(labels,axes):
        for family in FAMILIES:
            candidates=range(len(GRID[family])) if stage=='pilot' else [selected[family]]
            for candidate in candidates:
                metrics=[]
                out=np.full((1,H,len(idx)),np.nan,dtype=float)
                elig=issue_eligible(clean,np.array([cut]))[0,idx]
                for j,station_idx in enumerate(idx):
                    info,status=model_fit(stage,family,candidate,label,station_idx,names[station_idx],cut,clean,dates,retry)
                    metrics.append(status)
                    if info and elig[j]:
                        out[0,:,j]=info['reference_forecast_mw']
                count=sum(row['status']=='ok' for row in metrics)
                if stage!='final':
                    actual=actual_grid(raw,np.array([cut]))[:,:,idx]
                    filename=root/label[:10]/f'{family}_{candidate}.npz'
                    atomic_npz(filename,origins=np.array([str(dates[cut])]),stations=np.asarray(stations),
                               lead_quarters=np.arange(1,H+1),actual=actual,predicted=out,
                               error=out-actual,target_valid=np.isfinite(actual),forecast_valid=np.isfinite(out),
                               history_eligible=elig[None],family=np.array(family),candidate=np.array(candidate),
                               configuration_serialized=np.array(json.dumps(GRID[family][candidate])))
                print(stage,label,family,candidate,'fit',count,'/',len(idx),flush=True)

def pilot_native():
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    y=np.sin(np.arange(160)/9.)
    y[48:54]=np.nan
    model=SARIMAX(y,order=(1,0,1),enforce_stationarity=True)
    fit=model.fit(disp=False,maxiter=35)
    pred=np.asarray(fit.forecast(H))
    assert len(model.endog)==160 and np.isnan(model.endog[48:54]).all() and np.isfinite(pred).all()
    js(ROOT/'results/pilot/statsmodels_missing_diagnostic.json',
       dict(order=[1,0,1],kept_original_grid=True,internal_missing=6,forecast_points=len(pred),
            finite=bool(np.isfinite(pred).all()),converged=bool(fit.mle_retvals.get('converged',False)),
            note='Native state space diagnostic on synthetic data. Candidate screen uses conditional variants for bounded cost.'))

def choose_within_family():
    root=ROOT/'results/pilot'/FOLDS[1][:10]
    screen={}
    for family in FAMILIES:
        trajectories=[]
        for candidate in range(len(GRID[family])):
            with np.load(root/f'{family}_{candidate}.npz') as z:
                trajectories.append((z['actual'],z['predicted']))
        actual=trajectories[0][0]
        valid=[np.isfinite(x[1]) for x in trajectories]
        joint=np.isfinite(actual)&np.logical_and.reduce(valid)
        use_common=joint.any()
        rows=[]
        for k,(_,p) in enumerate(trajectories):
            mask=joint if use_common else np.isfinite(actual)&np.isfinite(p)
            per_h={str(h):float(np.abs(actual[:,:h]-p[:,:h])[mask[:,:h]].mean()) if mask[:,:h].any() else None for h in HS}
            available=[v for v in per_h.values() if v is not None]
            rows.append(dict(candidate=k,config=GRID[family][k],mae_mw=per_h,scored_points=int(mask.sum()),
                             mean_available_mae=float(np.mean(available)) if available else None))
        usable=[r for r in rows if r['mean_available_mae'] is not None]
        selection=min(usable,key=lambda r:r['mean_available_mae'])['candidate'] if usable else 0
        screen[family]=dict(selected_candidate=selection,variants=rows,used_common_points=bool(use_common),
                           default_due_to_no_comparable_pilot_scores=not bool(usable))
    js(ROOT/'configs/screening.json',dict(origin=FOLDS[1],families=screen))
    return {k:v['selected_candidate'] for k,v in screen.items()}

def freeze(selected):
    path=config_json()
    config=dict(families={k:dict(candidate=v,config=GRID[k][v]) for k,v in selected.items()},
                fixed_through='2024-04-30 23:45:00',scope='Within-family settings fixed on development only',
                state_update='Fixed coefficients. Replay only readings available by issue. No FY2025 parameter updates.',
                issue_schedule_source='AI alignment manifests and NPZ axes',cutoff='2024-05-01 00:00:00 exclusive',
                issue_history_threshold='At least 168 observations in trailing 672 steps',
                source_fingerprints={str(p.relative_to(ROOT)):sha(p) for p in (ROOT/'src').glob('*.py') if p.name in ('common.py','stat_models.py','run.py')})
    if path.exists():
        if config!=load(path):
            raise ValueError('Frozen study specification differs; retain the old result in a separate run')
    else:
        js(path,config)

def final_inventory():
    rows=[]
    for family in FAMILIES:
        for file in sorted((ROOT/'models'/family).glob('*.status.json')):
            record=load(file)
            if record['status']=='ok':
                if sha(ROOT/record['artifact'])!=record['artifact_sha256']:
                    raise ValueError('Fitted artifact changed')
            rows.append(record)
    js(ROOT/'models/model_artifact_manifest.json',dict(station_artifacts=rows,
        fitted_by_family={k:sum(r['family']==k and r['status']=='ok' for r in rows) for k in FAMILIES}))
    return rows

def independent(raw,clean,ticks,dates,names):
    frozen=load(config_json())
    for name,hash_value in frozen['source_fingerprints'].items():
        if sha(ROOT/name)!=hash_value:
            raise ValueError(f'Frozen fit or state update code changed: {name}')
    models=final_inventory()
    if len(models)!=len(names)*len(FAMILIES):
        raise ValueError('Final fitting must finish before opening FY2025')
    development_end=len(raw)
    test,test_ticks=read_test(names,ticks)
    ticks=np.r_[ticks,test_ticks]; dates=dates_for(ticks)
    historical=np.vstack([clean,test])
    raw=np.vstack([raw,test])
    independent_root=ROOT/'results/independent_test'
    origin_map={}
    alignment=[]
    for h in HS:
        file=AI/'comparison/alignment'/f'axes_masks_h{h}.npz'
        with np.load(file,allow_pickle=False) as z:
            exact(names,z['stations'],f'FY2025 h{h} station order')
            t=z['origin_source_indices']
            exact(dates[t].strftime('%Y-%m-%d %H:%M:%S').to_numpy(dtype=str),z['origins'],f'h{h} issues')
            exact(actual_grid(raw,t)[:,:h],z['actual'],f'h{h} original actuals')
            exact(np.isfinite(z['actual']),z['finite_actual'],f'h{h} target validity')
            exact(dates.to_numpy(dtype='datetime64[m]')[t[:,None]+np.arange(1,h+1)],z['target_timestamp'],f'h{h} target timestamps')
            origin_map[h]=t
        alignment.append(dict(horizon_steps=h,origins=len(t),station_count=len(names),alignment_sha256=sha(file)))
    origins=origin_map[4]
    actual=actual_grid(raw,origins)
    issue=issue_eligible(historical,origins)
    forecast_dates=dates[origins].strftime('%Y-%m-%d %H:%M:%S').to_numpy(dtype=str)
    for family in FAMILIES:
        folder=independent_root/family; folder.mkdir(parents=True,exist_ok=True)
        forecast=np.full(actual.shape,np.nan)
        for j,station in enumerate(names):
            record=next(row for row in models if row['family']==family and row['station_index']==j)
            checkpoint=folder/f's{j:02d}.npz'; meta=folder/f's{j:02d}.json'
            if checkpoint.exists() and meta.exists():
                with np.load(checkpoint) as z:
                    forecast[:,:,j]=z['forecast']
                continue
            active=np.flatnonzero(issue[:,j])
            reason=np.where(issue[:,j],'available','insufficient_recent_history').astype('U32')
            elapsed=None
            error=None
            if record['status']!='ok':
                reason[:]='fit_failed'
            elif len(active):
                try:
                    started=time.perf_counter()
                    info=load(ROOT/record['artifact'])
                    # A single chronological replay stores paths at the declared origins.
                    forecast[active,:,j]=predict_saved(info,historical[:,j],dates,origins[active])
                    elapsed=time.perf_counter()-started
                except Exception as ex:
                    reason[active]='forecast_failed'
                    error=str(ex)
            atomic_npz(checkpoint,forecast=forecast[:,:,j],reason=reason)
            js(meta,dict(station=station,state_update_and_inference_seconds=elapsed,fit_seconds=record['fitting_seconds'],
                         issued_curves=int(np.isfinite(forecast[:,:,j]).all(axis=1).sum()),issues=len(origins),
                         peak_process_rss_mb=peak_ram(),failure=error))
        atomic_npz(independent_root/f'{family}.npz',experiment=np.array('lumen_statistical_v1'),
                   family=np.array(family),config_json=np.array(json.dumps(frozen['families'][family])),
                   origins=forecast_dates,stations=names,lead_quarters=np.arange(1,H+1),actual=actual,
                   predicted=forecast,error=forecast-actual,target_valid=np.isfinite(actual),forecast_valid=np.isfinite(forecast))
        print('Independent paths',family,int(np.isfinite(forecast).all(axis=1).sum()),flush=True)
    # Score original baseline inputs and verify exact agreement with the archived AI reference values at their stored precision.
    baselines=baseline_grid(historical,origins)
    with np.load(AI/'results/independent_test/references.npz',allow_pickle=False) as z:
        exact(z['origins'],forecast_dates,'baseline origins')
        exact(z['stations'],names,'baseline stations')
        for n,p in baselines.items():
            old=z[n]
            exact(old,p.astype(old.dtype),f'original baseline {n}')
    atomic_npz(independent_root/'references.npz',actual=actual,origins=forecast_dates,stations=names,
               lead_quarters=np.arange(1,H+1),**baselines)
    stored=ROOT/'results/data_quality/dataset_hash_manifest.json'
    audit=load(stored)
    audit['FY2025']=audit_array(test,test_ticks,names,'FY2025')
    js(stored,audit)
    js(ROOT/'comparison/alignment_verification.json',dict(horizons=alignment,baseline_values_match=True,
        actual_and_missing_masks_match=True,parameter_updates_during_test=False))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['verify','prepare','diagnostic','pilot','validate','final','test','metrics','figures','export','report','all'])
    parser.add_argument('--retry-failures',action='store_true')
    args=parser.parse_args()
    stage=args.stage
    if stage in ('verify','prepare','all'):
        verify_sources()
        if stage=='verify':
            verify_ai()
    if stage in ('diagnostic','all'):
        pilot_native()
    if stage in ('pilot','validate','final','test','all'):
        raw,clean,ticks,dates,names,_=read_dev()
    if stage in ('pilot','all'):
        forecast_stage('pilot',raw,clean,dates,names,[FOLDS[1]],retry=args.retry_failures)
        choose_within_family()
    if stage in ('validate','final','all'):
        selected=choose_within_family()
        if stage in ('validate','all'):
            forecast_stage('validation',raw,clean,dates,names,FOLDS,selected,args.retry_failures)
    if stage in ('final','all'):
        if len(list((ROOT/'results/validation').glob('*/*.npz')))<len(FOLDS)*len(FAMILIES):
            raise ValueError('Complete fixed development validation before fitting final artifacts')
        freeze(selected)
        forecast_stage('final',raw,clean,dates,names,[str(dates[-1])],selected,args.retry_failures)
        final_inventory()
    if stage in ('test','all'):
        independent(raw,clean,ticks,dates,names)
    if stage in ('metrics','figures','export','report','all'):
        from evidence import run_evidence
        run_evidence(stage)

if __name__=='__main__':
    main()

