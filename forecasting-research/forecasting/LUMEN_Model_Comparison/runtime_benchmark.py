"""Read-only fixed-parameter latency benchmark for 31-station issue requests."""
from common import *
import argparse
import ctypes
import hashlib
import importlib.metadata as md
import json
import math
import subprocess
import sys
import time
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits,threadpool_info
REPS=12
WARMUPS=2
ISSUES=(30,180,330)

def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def rss():
    class Counters(ctypes.Structure):
        _fields_=[('cb',ctypes.c_uint32),('faults',ctypes.c_uint32)]+[(f'x{i}',ctypes.c_size_t) for i in range(8)]
    obj=Counters(); obj.cb=ctypes.sizeof(obj)
    k=ctypes.windll.kernel32
    k.GetCurrentProcess.restype=ctypes.c_void_p
    if not ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(k.GetCurrentProcess()),ctypes.byref(obj),obj.cb):
        raise OSError('GetProcessMemoryInfo failed')
    return obj.x1/2**20,obj.x0/2**20

def fixture():
    with np.load(PROJECT/'canonical_data_v3/prepared_data_cache.npz',allow_pickle=False) as a, \
         np.load(PROJECT/'reserved_fy2025_v1/observations.npz',allow_pickle=False) as b, \
         np.load(PROJECT/'quality_policy_v3/quality_registry.npz',allow_pickle=False) as q, \
         np.load(SHARED/'masks_h672.npz',allow_pickle=False) as z:
        raw=a['demand_mw']; names=a['stations']; ticks=a['timestamp_ticks']
        assert np.array_equal(names,q['station_names']) and np.array_equal(names,z['stations'])
        clean=np.where(q['quarantine'],np.nan,raw)
        names2=b['station_names'].tolist()
        raw_test=b['demand_mw'][:,[names2.index(n) for n in names]]
        grid=np.r_[ticks,b['timestamp_ticks']]
        all_mw=np.vstack([clean,raw_test])
        dates=pd.DatetimeIndex(pd.to_datetime(grid*900,unit='s',origin='1899-12-30'))
        all_origins=dates.get_indexer(pd.to_datetime(z['origins'].tolist()))
        origins=all_origins[list(ISSUES)]
        previous=all_origins[np.array(ISSUES)-1]
        assert np.all(origins>previous)
    start=len(clean)-1-672
    np.savez(ROOT/'work/runtime_fixture.npz',names=names,clean=all_mw[start:origins[-1]+1],
             dates=dates[start:origins[-1]+1].to_numpy(dtype='datetime64[ns]'),
             cutoff=len(clean)-1-start,origins=origins-start,previous=previous-start)
    for family in MODELS:
        base=STAT if family in STATS else AI
        with np.load(base/'results/independent_test'/f'{family}.npz',allow_pickle=False) as f:
            np.savez(ROOT/'work'/f'reference_{family}.npz',predicted=f['predicted'][list(ISSUES)],
                     origins=f['origins'][list(ISSUES)])
    return dates[origins].astype(str).tolist(),(origins-previous).tolist()

def ai_adapter(family,names):
    sys.path.insert(0,str(AI))
    from experiment import Features
    from runner import predict,EXT
    for key in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):
        os.environ[key]='1'
    folder=AI/'models'/family
    meta=folder/'metadata.json'
    binary=folder/('model.'+EXT[family])
    def load():
        info=read_json(meta)
        if info['station_names']!=names.tolist():
            raise ValueError('AI station order differs')
        if family in ('lstm','transformer'):
            import torch
            from neural import Network
            torch.set_num_threads(1)
            if torch.get_num_interop_threads()!=1:
                torch.set_num_interop_threads(1)
            model=Network(family,info['config'],31)
            model.load_state_dict(torch.load(binary,map_location='cpu',weights_only=True))
            model.eval()
        elif family=='xgboost':
            from xgboost import XGBRegressor
            model=XGBRegressor(n_jobs=1,device='cpu')
            model.load_model(binary)
            model.set_params(n_jobs=1,device='cpu')
        else:
            import joblib
            model=joblib.load(binary)
            model.set_params(n_jobs=1)
        return model,info
    def issue(loaded,tail,dates,extra,extra_dates,h):
        model,info=loaded
        f=Features(tail,dates,info['scale_mw'])
        o=len(tail)-1
        if not f.eligible[o].all():
            raise ValueError('The fixed fixture must support all 31 stations')
        if family in ('lstm','transformer'):
            return predict(model,family,f,np.array([o]),list(range(31)),info['config'],'cpu')[0,:h].copy()
        ids=np.arange(31)
        x=f.tree(np.full(31*h,o),np.repeat(ids,h),np.tile(np.arange(1,h+1),31))
        return (model.predict(x).reshape(31,h)*f.scale[:,None]).T.copy()
    return load,issue,None,[meta,binary]

def stat_adapter(family,names):
    sys.path.insert(0,str(STAT/'src'))
    sys.path.append(str(STAT/'.venv/Lib/site-packages'))
    local_common=sys.modules.pop('common')
    try:
        from inference import ets_state,ar_state
        from stat_models import calendar
    finally:
        sys.modules['common']=local_common
    folder=STAT/'models'/family
    pairs=[(folder/f's{j:02d}.json',folder/f's{j:02d}.state.json') for j in range(31)]
    def load():
        models=[]
        for j,(p,s) in enumerate(pairs):
            info,state=read_json(p),read_json(s)
            if info['station']!=names[j] or state['station']!=names[j]:
                raise ValueError('Statistical station order differs')
            beta=np.asarray(info.get('exog_coefficients')) if info.get('exog_coefficients') is not None else None
            obj=None
            if family=='prophet':
                from prophet.serialize import model_from_json
                obj=model_from_json(info['prophet_json'])
            models.append((info,state,beta,obj))
        return models
    def update(loaded,extra,extra_dates):
        output=[]
        for j,(info,state,beta,obj) in enumerate(loaded):
            state=state.copy()
            y=extra[:,j]/info['scale_mw']
            state['recent_observed']=np.r_[state['recent_observed'],np.isfinite(y)][-672:]
            if len(y):
                state['issue']=extra_dates[-1]
            if family=='ets':
                state['state']=ets_state(y,np.asarray(state['state']),np.asarray(info['parameters']),state['next_phase'])
                state['next_phase']=(state['next_phase']+len(y))%96
            elif family!='prophet':
                if beta is not None:
                    y=y-calendar(extra_dates,info['config'])@beta
                state['state'],state['level']=ar_state(y,np.asarray(state['state']),state['level'],np.asarray(info['lags']),
                    np.asarray(info['coef']),info['intercept'],info['integrated'])
            output.append((info,state,beta,obj))
        return output
    def issue(loaded,tail,dates,extra,extra_dates,h):
        active=update(loaded,extra,extra_dates)
        future=pd.date_range(dates[-1]+pd.Timedelta(minutes=15),periods=h,freq='15min')
        out=np.empty((h,31))
        lead=np.arange(1,h+1)
        for j,(info,state,beta,obj) in enumerate(active):
            if np.count_nonzero(state['recent_observed'])<168:
                raise ValueError('The fixed fixture must support all 31 stations')
            if family=='prophet':
                p=obj.predict(pd.DataFrame({'ds':future})).yhat.to_numpy()
            elif family=='ets':
                t=state['state']
                phi=info['parameters'][-1]
                p=t[0]+t[1]*np.cumsum(phi**lead)+t[2+(state['next_phase']+lead-1)%96]
            else:
                lag,coef=np.asarray(info['lags']),np.asarray(info['coef'])
                w=np.r_[state['state'],np.empty(h)]
                n=len(state['state'])
                for i in range(h):
                    w[n+i]=info['intercept']+coef@w[n+i-lag]
                p=w[n:]
                if info['integrated']:
                    p=state['level']+np.cumsum(p)
                if beta is not None:
                    p=p+calendar(future,info['config'])@beta
            out[:,j]=p*info['scale_mw']
        return out
    return load,issue,update,[p for pair in pairs for p in pair]

def measure(fn):
    start=time.perf_counter_ns()
    cpu=time.process_time_ns()
    result=fn()
    cpu=time.process_time_ns()-cpu
    wall=time.perf_counter_ns()-start
    return result,wall/1e6,cpu/1e6

def worker(family,launch):
    with np.load(ROOT/'work/runtime_fixture.npz') as f:
        names,clean,cut,o,prior=[f[k] for k in ('names','clean','cutoff','origins','previous')]
        dates=pd.DatetimeIndex(f['dates'])
    initial_rss,initial_peak=rss()
    setup=time.perf_counter()
    loader,issue,update,paths=stat_adapter(family,names) if family in STATS else ai_adapter(family,names)
    adapter_import_ms=(time.perf_counter()-setup)*1000
    loads=[]
    rows=[]
    with threadpool_limits(limits=1):
        model,ms,cpu=measure(loader)
        limiter=threadpool_limits(limits=1)
        loads.append(dict(family=family,load_kind='first_process_read',rep=0,wall_ms=ms,cpu_ms=cpu))
        idx=o[0]
        params=(clean[idx-672:idx+1],dates[idx-672:idx+1],clean[cut+1:idx+1],dates[cut+1:idx+1],672)
        cold,cold_ms,cold_cpu=measure(lambda:issue(model,*params))
        full_cold_ms=(time.perf_counter()-launch)*1000
        cold_rss,cold_peak=rss()
        cold_note=dict(first_load_ms=ms,first_load_cpu_ms=cpu,first_issue_h672_ms=cold_ms,
             first_issue_h672_cpu_ms=cold_cpu,fresh_process_to_first_output_h672_ms=full_cold_ms,
             initial_working_set_mib=initial_rss,initial_peak_working_set_mib=initial_peak,
             first_output_working_set_mib=cold_rss,first_output_peak_working_set_mib=cold_peak,
             adapter_import_ms=adapter_import_ms,cold_state_ticks=int(idx-cut))
        prefix_error=0.
        with np.load(ROOT/'work'/f'reference_{family}.npz',allow_pickle=False) as f:
            reference=f['predicted']
            expected=f['origins']
        assert all(pd.Timestamp(str(x))==dates[t] for x,t in zip(expected,o))
        np.testing.assert_allclose(cold,reference[0],rtol=4e-6,atol=4e-5)
        for n,(idx,pr) in enumerate(zip(o,prior)):
            cached=update(model,clean[cut+1:pr+1],dates[cut+1:pr+1]) if update else model
            tail=(clean[idx-672:idx+1],dates[idx-672:idx+1])
            new=(clean[pr+1:idx+1],dates[pr+1:idx+1])
            for h in np.roll(np.array(HS),n):
                def once():
                    return issue(cached,*tail,*new,int(h))
                actual=once()
                np.testing.assert_allclose(actual,reference[n,:h],atol=4e-5,rtol=4e-6)
                prefix_error=max(prefix_error,float(np.max(np.abs(actual-reference[n,:h]))))
                for _ in range(WARMUPS):
                    once()
                for rep in range(REPS):
                    _,wall,cpu=measure(once)
                    rows.append(dict(family=family,horizon_steps=int(h),issue_index=ISSUES[n],issue=str(dates[idx]),
                        update_ticks=int(idx-pr) if update else 0,rep=rep,wall_ms=wall,process_cpu_ms=cpu,
                        avg_single_core_util_pct=100*cpu/wall))
        current,peak=rss()
        for rep in range(5):
            another,wall,cpu=measure(loader)
            del another
            loads.append(dict(family=family,load_kind='subsequent_read',rep=rep,wall_ms=wall,cpu_ms=cpu))
        backend_threads=[{k:d[k] for k in ('internal_api','num_threads','prefix')} for d in threadpool_info()]
    summary=dict(family=family,peak_working_set_request_phase_mib=peak,working_set_after_requests_mib=current,
                 model_size_bytes=sum(p.stat().st_size for p in paths),artifact_files=len(paths),
                 max_abs_parity_difference_mw=prefix_error,backend_threads=backend_threads,
                 native_decoder_steps='672 for fixed decoders' if family in ('lstm','transformer') else 'requested prefix',**cold_note)
    (ROOT/'work'/f'runtime_{family}.json').write_text(json.dumps(dict(summary=summary,rows=rows,loads=loads),indent=2),encoding='utf8')

def master(refresh=None):
    if refresh:
        with np.load(ROOT/'work/runtime_fixture.npz') as data:
            issue_dates=pd.DatetimeIndex(data['dates'])[data['origins']].astype(str).tolist()
            delta=(data['origins']-data['previous']).tolist()
        for family in set(MODELS)-set(refresh):
            if not (ROOT/'work'/f'runtime_{family}.json').is_file():
                raise ValueError(f'Cannot refresh a subset before measuring {family}')
    else:
        issue_dates,delta=fixture()
    meta=dict(device='CPU',workers='one family at a time, one logical thread per numerical backend',
         replicates_per_issue_horizon=REPS,warmup_per_issue_horizon=WARMUPS,issues=issue_dates,
         issue_indices=ISSUES,previous_issue_gap_quarter_hours=delta,cold_start='one fresh child per family; OS cache left as-is',
         storage='same machine and disk; input arrays resident for warm requests',
         methodology='Cold h672 includes full replay from saved endpoint for stateful models. Warm requests use a prior-issue resident state and replay the same new readings. All models receive the same available history; unused readings are irrelevant to some algorithms.',
         baseline_host=read_json(STAT/'configs/environment_hardware.json'))
    for family in (refresh or MODELS):
        log=ROOT/'logs'/f'benchmark_{family}.log'
        with log.open('w',encoding='utf8') as f:
            launch=time.perf_counter()
            subprocess.run([sys.executable,'-B',__file__,'--family',family,'--launch',str(launch)],
                           cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,check=True)
        print('Benchmarked',family,flush=True)
    packs=[read_json(ROOT/'work'/f'runtime_{family}.json') for family in MODELS]
    raw=pd.DataFrame([r for pack in packs for r in pack['rows']])
    raw.to_csv(OUT/'runtime_replicates.csv',index=False)
    load=pd.DataFrame([r for pack in packs for r in pack['loads']])
    load.to_csv(OUT/'runtime_load_replicates.csv',index=False)
    lr=load[load.load_kind=='subsequent_read'].groupby('family').wall_ms.median().to_dict()
    rows=[]
    for data in packs:
        s=data['summary']
        for h in HS:
            r=raw[(raw.family==s['family'])&(raw.horizon_steps==h)]
            rows.append(dict(**{k:v for k,v in s.items() if k!='backend_threads'},horizon_steps=h,stations=31,
                       warm_repetitions=len(r),warm_median_ms=r.wall_ms.median(),warm_p95_ms=r.wall_ms.quantile(.95),
                       warm_cpu_median_ms=r.process_cpu_ms.median(),warm_avg_single_core_util_pct=r.avg_single_core_util_pct.mean(),
                       subsequent_load_median_ms=lr[s['family']]))
    pd.DataFrame(rows).to_csv(OUT/'standardised_runtime_benchmark.csv',index=False)
    meta['backends']={p['summary']['family']:p['summary']['backend_threads'] for p in packs}
    meta['python']=sys.version
    sys.path.append(str(STAT/'.venv/Lib/site-packages'))
    meta['versions']={n:md.version(n) for n in ('numpy','pandas','scipy','torch','scikit-learn','xgboost','joblib','statsmodels','numba','prophet','threadpoolctl')}
    (OUT/'runtime_environment.json').write_text(json.dumps(meta,indent=2),encoding='utf8')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--family',choices=MODELS)
    parser.add_argument('--launch',type=float,default=0)
    parser.add_argument('--refresh',nargs='+',choices=MODELS)
    args=parser.parse_args()
    if args.family:
        worker(args.family,args.launch)
    else:
        master(args.refresh)

