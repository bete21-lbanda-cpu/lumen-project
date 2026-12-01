"""Run audit, preparation, pilot, validation, final fit, independent testing and report."""
from . import experiment as e
import argparse
import json
import os
import time
import traceback
import tracemalloc
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

R=e.ROOT
EXT={'extra_trees':'joblib','random_forest':'joblib','xgboost':'ubj','lstm':'pt','transformer':'pt'}

def prepare():
    raw, fit, dates, names, _=e.read()
    audit=R/'results/data_quality/audit.json'
    if not audit.exists():
        raise ValueError('Run audit first')
    e.save(R/'data/development_manifest.json',dict(files=json.loads(audit.read_text())['sha256'],
        station_names=names, development_grid=[str(dates[0]),str(dates[-1])],
        usable_training_cells=np.isfinite(fit).sum(axis=0).tolist(),
        source_metadata=str(np.load(e.source_paths()[0],allow_pickle=False)['source_metadata_json']),
        data_storage='Use canonical archives in place. Quality registry masks unverified repeat blocks.'))
    versions=e.hardware()['versions']
    (R/'requirements.txt').write_text('\n'.join(f'{k}=={v}' for k,v in versions.items() if v)+'\n',encoding='utf-8')

def device_for(name):
    if name in ('lstm','transformer'):
        import torch
        return 'cuda' if torch.cuda.is_available() else 'cpu'
    if name=='xgboost':
        # CPU PyTorch build reports CUDA unavailable on the inspected host.
        import torch
        return 'cuda' if torch.cuda.is_available() else 'cpu'
    return 'cpu'

def predict(model,name,f,origins,stations,config,device):
    grid_o,grid_s=np.meshgrid(origins,stations,indexing='ij')
    o,s=grid_o.ravel(),grid_s.ravel()
    good=f.eligible[o,s]
    values=np.full((len(o),e.H),np.nan,dtype='float32')
    if good.any():
        if name in ('lstm','transformer'):
            from .neural import predict as calculate
            values[good]=calculate(model,f,o[good],s[good],config['context'],device)*f.scale[s[good],None]
        else:
            active=np.flatnonzero(good)
            leads=np.arange(1,e.H+1,dtype=int)
            for first in range(0,len(active),48):
                ids=active[first:first+48]
                x=f.tree(np.repeat(o[ids],e.H),np.repeat(s[ids],e.H),np.tile(leads,len(ids)))
                values[ids]=model.predict(x).reshape(-1,e.H)*f.scale[s[ids],None]
    return values.reshape(len(origins),len(stations),e.H).transpose(0,2,1)

def load_model(path,name,config,device):
    if name in ('lstm','transformer'):
        import torch
        from .neural import Network
        torch.set_num_threads(2)
        model=Network(name,config,31).to(device)
        model.load_state_dict(torch.load(path,map_location=device,weights_only=True))
        return model.eval()
    if name=='xgboost':
        from xgboost import XGBRegressor
        model=XGBRegressor(device=device,n_jobs=2)
        model.load_model(path)
        return model
    return joblib.load(path)

def store_model(path,name,model):
    path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name('pending'+path.suffix)
    if name in ('lstm','transformer'):
        import torch
        torch.save({k:v.detach().cpu() for k,v in model.state_dict().items()},tmp)
    elif name=='xgboost':
        model.save_model(tmp)
    else:
        joblib.dump(model,tmp,compress=3)
    tmp.replace(path)

def process_peak_mb():
    if os.name!='nt':
        return None
    import ctypes
    class Counters(ctypes.Structure):
        _fields_=[('size',ctypes.c_uint32),('faults',ctypes.c_uint32)]+[(key,ctypes.c_size_t) for key in
                  ('peak','working','peak_paged','paged','peak_nonpaged','nonpaged','pagefile','peak_pagefile')]
    current=Counters()
    current.size=ctypes.sizeof(current)
    kernel=ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype=ctypes.c_void_p
    if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(kernel.GetCurrentProcess()),ctypes.byref(current),current.size):
        return current.peak/2**20
    return None

def fit(name,config,f,cutoff,stations,stage,seed,final_rounds=None):
    rng=np.random.default_rng(seed)
    inner=cutoff-35*96
    count={'pilot':1200,'validation':4200,'final':9000}[stage]
    needs_inner=name in ('xgboost','lstm','transformer') and stage!='final'
    train=e.training_pairs(f,0,inner if needs_inner else cutoff,count,stations,rng)
    val=e.training_pairs(f,inner+1,cutoff,600,stations,rng) if needs_inner else None
    device=device_for(name)
    runtime=time.perf_counter()
    loss=[]
    metadata={}
    train_points=int(f.good[train[0][:,None]+np.arange(1,e.H+1),train[1][:,None]].sum())
    config=config.copy()
    if final_rounds is not None:
        config['epochs' if name in ('lstm','transformer') else 'n_estimators']=final_rounds
    if name in ('lstm','transformer'):
        from .neural import fit as train_neural
        model,loss,rounds=train_neural(f,name,config,train,val,seed,device)
    else:
        x,y=e.tree_rows(f,*train,seed)
        train_points=len(y)
        if name=='xgboost':
            from xgboost import XGBRegressor
            kwargs={}
            if needs_inner:
                xv,yv=e.tree_rows(f,*val,seed+1)
                kwargs={'eval_set':[(xv,yv)],'verbose':False}
            model=XGBRegressor(**config,n_jobs=2,random_state=seed,tree_method='hist',
                               device=device,early_stopping_rounds=12 if needs_inner else None)
            model.fit(x,y,**kwargs)
            rounds=model.best_iteration+1 if needs_inner else config['n_estimators']
            if needs_inner:
                metadata['inner_rmse']=model.evals_result()['validation_0']['rmse']
        else:
            from sklearn.ensemble import ExtraTreesRegressor,RandomForestRegressor
            constructor=ExtraTreesRegressor if name=='extra_trees' else RandomForestRegressor
            model=constructor(**config,n_jobs=2,random_state=seed)
            model.fit(x,y)
            rounds=config['n_estimators']
    metadata.update(name=name,config=config,training_origins_and_stations=len(train[0]),
        observed_training_targets=train_points,inner_validation_pairs=len(val[0]) if val else 0,
        inner_validation_from=str(f.dates[inner+1]) if val else None,
        training_seconds=time.perf_counter()-runtime, process_peak_rss_mb=process_peak_mb(),
        device=device,rounds=rounds,loss=loss,fit_through=str(f.dates[cutoff]))
    return model,metadata

def score(y,p,eligible):
    ok=eligible&np.isfinite(y)&np.isfinite(p)
    a=y[ok].astype('float64')
    err=p[ok].astype('float64')-a
    positive=a>e.EPS
    den=np.abs(a).sum()
    return dict(eligible_actuals=int((eligible&np.isfinite(y)).sum()),valid_predictions=int(ok.sum()),
       mae=np.abs(err).mean() if len(err) else np.nan,rmse=np.sqrt(np.mean(err**2)) if len(err) else np.nan,
       wape=100*np.abs(err).sum()/den if den>e.EPS else np.nan,
       mape=100*np.mean(np.abs(err[positive])/a[positive]) if positive.any() else np.nan,
       mape_actuals=int(positive.sum()),bias=err.mean() if len(err) else np.nan)

def metric_table(actual,predictions,origins,dates,names,test=False):
    rows=[]
    for h in e.HORIZONS:
        use=origins+h<len(dates)
        if not use.any():
            continue
        a=actual[use,:h]
        curves={k:p[use,:h] for k,p in predictions.items()}
        masks={'own':np.ones(a.shape,dtype=bool),'common':np.logical_and.reduce([np.isfinite(p) for p in curves.values()]),
               'ai_common':np.logical_and.reduce([np.isfinite(p) for k,p in curves.items() if k not in e.BASE])}
        months=dates[origins[use]].strftime('%Y-%m').to_numpy()
        groups=[('all',np.ones(len(a),bool))]
        if test:
            groups += [(m,months==m) for m in sorted(set(months))]
        for group,ix in groups:
            for col in [None,*range(len(names))]:
                jj=slice(None) if col is None else col
                y=a[ix,:,jj]
                for mask_name,mask in masks.items():
                    for name,p in curves.items():
                        p=p[ix,:,jj]
                        metric=score(y,p,mask[ix,:,jj])
                        observed=int(np.isfinite(y).sum())
                        metric.update(model=name,horizon=h,station='ALL' if col is None else names[col],
                                      month=group,cohort=mask_name,
                                      coverage=metric['valid_predictions']/observed if observed else np.nan,
                                      observed_actuals=observed)
                        if col is None and group=='all':
                            valid=np.isfinite(y).all(axis=1)&np.isfinite(p).all(axis=1)&mask[ix,:,jj].all(axis=1)
                            yy=y.transpose(0,2,1)[valid]
                            pp=p.transpose(0,2,1)[valid]
                            metric['complete_peak_curves']=len(yy)
                            if len(yy):
                                metric['peak_mae']=np.abs(yy.max(axis=1)-pp.max(axis=1)).mean()
                                metric['peak_underforecast']=np.maximum(yy.max(axis=1)-pp.max(axis=1),0).mean()
                                metric['peak_timing_hours']=np.abs(yy.argmax(axis=1)-pp.argmax(axis=1)).mean()/4
                        rows.append(metric)
    return pd.DataFrame(rows)

def origin_index(dates,label):
    idx=int(dates.get_indexer([pd.Timestamp(label)])[0])
    if idx<0:
        raise ValueError(f'Missing required origin {label}')
    return idx

def screening():
    """Select the fastest first-fold configuration within 5% of the best mean MAE."""
    root=R/'results/validation'/e.FOLDS[0][:10]
    table=pd.read_csv(root/'metrics.csv')
    common=table[(table.station=='ALL')&(table.cohort=='ai_common')]
    choices={}
    for family in e.NAMES:
        scores=common[common.model.str.startswith(family+'_')].groupby('model').mae.mean()
        if len(scores)!=2 or not np.isfinite(scores).all():
            raise ValueError(f'Incomplete first-fold screen for {family}')
        rows=[]
        for key,error in scores.items():
            runtime=json.loads((root/(key+'.json')).read_text())['training_seconds']
            rows.append(dict(candidate=int(key.rsplit('_',1)[1]),mean_mae_mw=float(error),fit_seconds=runtime))
        eligible=[row for row in rows if row['mean_mae_mw']<=1.05*scores.min()]
        choices[family]={'selected':min(eligible,key=lambda row: row['fit_seconds'])['candidate'],'candidates':rows}
    e.save(R/'configs/screening.json',dict(origin=e.FOLDS[0],rule='Fastest fit within 5% of the lowest mean MAE across horizon prefixes',models=choices))
    return choices

def development(pilot=False):
    raw,clean,dates,names,_=e.read()
    stage='pilot' if pilot else 'validation'
    root=R/'results'/stage
    root.mkdir(parents=True,exist_ok=True)
    if pilot:
        order=np.argsort(np.isfinite(raw[:origin_index(dates,e.FOLDS[1])+1]).mean(axis=0))
        stations=list(dict.fromkeys([int(order[-1]),int(order[len(order)//2]),
                       next(i for i,n in enumerate(names) if n.startswith('Narrabeen')),
                       next(i for i,n in enumerate(names) if n.startswith('Strathfield South'))]))
        save_stations=[names[i] for i in stations]
        e.save(root/'stations.json',save_stations)
    else:
        stations=list(range(31))
    if not pilot and not (R/'results/pilot/metrics.csv').exists():
        raise ValueError('Run diagnostic pilot first')
    all_rows=[]
    for label in (e.FOLDS[1],) if pilot else e.FOLDS:
        origin=origin_index(dates,label)
        folder=root/label[:10]
        folder.mkdir(exist_ok=True)
        f=e.Features(clean[:origin+1],dates[:origin+1],e.station_scale(clean[:origin+1]))
        actual=e.actual_paths(raw,np.array([origin]))[:,:,stations]
        preds={n:p[:,:,stations] for n,p in zip(e.BASE,e.references(f,np.array([origin])))}
        choices=screening() if not pilot and label!=e.FOLDS[0] else None
        for name in e.NAMES:
            indices=([0] if pilot else [choices[name]['selected']] if choices else range(len(e.CFG[name])))
            for candidate in indices:
                config=e.CFG[name][candidate]
                key=f'{name}_{candidate}'
                result=folder/(key+'.npz')
                status=folder/(key+'.json')
                if result.exists() and status.exists():
                    with np.load(result) as z:
                        preds[key]=z['predicted']
                    continue
                path=R/'checkpoints'/stage/label[:10]/f'{key}.{EXT[name]}'
                try:
                    model,meta=fit(name,config,f,origin,stations,stage,e.SEED+origin)
                    store_model(path,name,model)
                    begin=time.perf_counter()
                    pred=predict(model,name,f,np.array([origin]),stations,config,meta['device'])
                    meta.update(inference_seconds=time.perf_counter()-begin,model_bytes=path.stat().st_size,
                                station_names=[names[s] for s in stations],scale_mw=f.scale.tolist())
                    if pred.shape!=actual.shape:
                        raise ValueError('Invalid development forecast')
                    np.savez_compressed(result,predicted=pred,actual=actual,origin=label,
                                        station_names=[names[s] for s in stations])
                    e.save(status,meta)
                    preds[key]=pred
                    print(stage,label,key,round(meta['training_seconds'],2),flush=True)
                except Exception:
                    e.save(folder/(key+'.failure.json'),{'traceback':traceback.format_exc()})
                    raise
        table=metric_table(actual,preds,np.array([origin]),dates,[names[s] for s in stations])
        table['origin']=label
        all_rows.append(table)
        table.to_csv(folder/'metrics.csv',index=False)
    pd.concat(all_rows).to_csv(root/'metrics.csv',index=False)

def freeze():
    path=R/'configs/frozen.json'
    if path.exists():
        return json.loads(path.read_text())
    table=pd.read_csv(R/'results/validation/metrics.csv')
    common=table[(table.station=='ALL')&(table.cohort=='ai_common')]
    selected={}
    choices=screening()
    for name in e.NAMES:
        candidate=choices[name]['selected']
        key=f'{name}_{candidate}'
        rows=common.loc[common.model==key]
        usable=rows[rows.observed_actuals>0]
        scores=usable.mae
        if (len(rows)!=len(e.FOLDS)*len(e.HORIZONS) or set(usable.horizon)!=set(e.HORIZONS)
                or not np.isfinite(scores).all()):
            raise ValueError(f'Incomplete four-fold development comparison for {name}')
        rounds=[json.loads((R/'results/validation'/label[:10]/(key+'.json')).read_text())['rounds'] for label in e.FOLDS]
        selected[name]=dict(candidate=candidate,config=e.CFG[name][candidate],rounds=int(round(np.median(rounds))),
                            mean_validation_mae=float(scores.mean()),scored_fold_horizon_cells=len(scores))
    selected_keys=[f"{n}_{selected[n]['candidate']}" for n in e.NAMES]
    horizons={str(h):common[(common.horizon==h)&common.model.isin(selected_keys)].groupby('model').mae.mean().idxmin().rsplit('_',1)[0] for h in e.HORIZONS}
    spec=dict(models=selected,recommended_by_horizon=horizons,rule='First-fold runtime/MAE candidate screen and four-fold mean common AI MAE for horizon recommendations',
              horizons=e.HORIZONS,validation_origins=e.FOLDS,quality='Development repeat quarantine; raw observed evaluation targets; no filling',
              mape_min_positive_mw=e.EPS,test_origin_schedule='FY2025 rotating daily hour (5*day+5)%24 plus development endpoint; horizon-specific endpoint trim',
              fingerprints={p.name:e.digest(p) for p in [R/'experiment.py',R/'runner.py',R/'neural.py',*e.source_paths()]})
    e.save(path,spec)
    return spec

def final():
    spec=freeze()
    raw,clean,dates,names,cut=e.read()
    f=e.Features(clean,dates,e.station_scale(clean))
    for name,selection in spec['models'].items():
        folder=R/'models'/name
        path=folder/('model.'+EXT[name])
        meta_path=folder/'metadata.json'
        if path.exists() and meta_path.exists():
            continue
        model,meta=fit(name,selection['config'],f,cut-1,list(range(31)),'final',e.SEED,selection['rounds'])
        store_model(path,name,model)
        origin=np.array([cut-1])
        pred=predict(model,name,f,origin,list(range(31)),meta['config'],meta['device'])
        loaded=load_model(path,name,meta['config'],meta['device'])
        again=predict(loaded,name,f,origin,list(range(31)),meta['config'],meta['device'])
        np.testing.assert_allclose(pred,again,rtol=1e-6,atol=1e-6,equal_nan=True)
        meta.update(reload_parity=True,model_sha256=e.digest(path),model_bytes=path.stat().st_size,
            station_names=names,scale_mw=f.scale.tolist(),training_from=str(dates[0]),horizons=e.HORIZONS,
            inputs='31 ordered station columns in MW; 15-minute aligned data; at least 673 timestamp rows',
            output='672 quarter-hour predictions per eligible station in MW; prefixes of 4 and 96 for short horizons',
            station_eligibility='At least 168 observed inputs in the trailing 672 quarter-hour readings',
            features=e.TREE_FEATURES if name not in ('lstm','transformer') else
              ['8 normalized history readings, 8 masks and 4 time encodings per token','10 future calendar features',
               'historical weekly or daily seasonal level with trailing day mean fallback','station embedding','forecast lead'],
            strategy='direct 672-step residual path' if name in ('lstm','transformer') else 'lead-conditioned direct',
            gap_policy='No filling of demand; missing values represented with indicators',versions=e.hardware()['versions'])
        e.save(meta_path,meta)
        print('final',name,round(meta['training_seconds'],2),flush=True)

def independent():
    spec=json.loads((R/'configs/frozen.json').read_text())
    for name,digest in spec['fingerprints'].items():
        path=R/name if (R/name).exists() else next(p for p in e.source_paths() if p.name==name)
        if e.digest(path)!=digest:
            raise ValueError(f'Frozen input/code changed: {name}')
    raw,clean,dates,names,cut=e.read(True)
    scale=e.station_scale(clean[:cut])
    f=e.Features(clean,dates,scale)
    origins=e.schedule(dates,cut)
    actual=e.actual_paths(raw,origins)
    root=R/'results/independent_test'
    root.mkdir(parents=True,exist_ok=True)
    predictions=dict(zip(e.BASE,e.references(f,origins)))
    for name in e.NAMES:
        target=root/(name+'.npz')
        info=root/(name+'.json')
        if target.exists() and info.exists():
            with np.load(target) as z:
                predictions[name]=z['predicted']
            continue
        folder=R/'models'/name
        meta=json.loads((folder/'metadata.json').read_text())
        model=load_model(folder/('model.'+EXT[name]),name,meta['config'],meta['device'])
        np.testing.assert_allclose(meta['scale_mw'],scale)
        started=time.perf_counter()
        pred=predict(model,name,f,origins,list(range(31)),meta['config'],meta['device'])
        elapsed=time.perf_counter()-started
        eligibility=np.isfinite(actual)&np.isfinite(pred)
        np.savez_compressed(target,model=np.array(name),origins=dates[origins].astype(str).to_numpy(dtype=str),
             stations=np.array(names),lead_quarters=np.arange(1,673),
             actual=actual,predicted=pred,error=np.where(eligibility,pred-actual,np.nan),eligible=eligibility)
        e.save(info,dict(inference_seconds=elapsed,seconds_per_origin=elapsed/len(origins),origins=len(origins),
                         peak_process_rss_mb=process_peak_mb()))
        predictions[name]=pred
        print('independent',name,round(elapsed,2),flush=True)
    # Store aligned paths; target timestamp is issue timestamp + 15 minutes times lead.
    np.savez_compressed(root/'references.npz',origins=dates[origins].astype(str).to_numpy(dtype=str),
                        stations=np.array(names),lead_quarters=np.arange(1,673),actual=actual,**{k:predictions[k] for k in e.BASE})
    table=metric_table(actual,predictions,origins,dates,names,True)
    base=table.loc[(table.cohort=='common')&table.model.isin(e.BASE)]
    for name in e.BASE:
        ref=base.loc[base.model==name,['horizon','station','month','mae']].rename(columns={'mae':name+'_mae'})
        table=table.merge(ref,on=['horizon','station','month'],how='left')
        denominator=table.pop(name+'_mae')
        table[name+'_improvement_pct']=np.where((table.cohort=='common')&(denominator>0),100*(1-table.mae/denominator),np.nan)
    table.to_csv(root/'metrics.csv',index=False)
    e.save(root/'schedule.json',dict(issued=len(origins),scored_origins={str(h):int((origins+h<len(dates)).sum()) for h in e.HORIZONS},
           evaluated_through=str(dates[-1]),origin_source='reserved_test_core.schedule',test_archive_sha256=e.digest(e.source_paths(True)[-1])))
    e.audit(True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['audit','prepare','pilot','validate','final','test','report','all'])
    action=parser.parse_args().stage
    if action in ('audit','all'):
        e.audit(False)
    if action in ('prepare','all'):
        prepare()
    if action in ('pilot','all'):
        development(True)
    if action in ('validate','all'):
        development()
    if action in ('final','all'):
        final()
    if action in ('test','all'):
        independent()
    if action in ('report','all'):
        from report import generate
        generate()

if __name__=='__main__':
    main()

