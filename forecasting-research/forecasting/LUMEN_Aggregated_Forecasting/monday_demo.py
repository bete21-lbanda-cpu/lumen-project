"""Select a Monday and run a separately labelled frozen-model demonstration if needed."""
from agg_common import *
import sys
import subprocess
import argparse

def choose():
    raw,ready,dates,names,n,_=data()
    totals=complete_total(raw)
    for start in np.flatnonzero((dates.dayofweek==0)&(dates.hour==0)&(dates.minute==0)):
        issue=start-1
        if start<n or start+96>len(raw):
            continue
        # Selection only determines whether all curves can be displayed and scored.
        if not np.isfinite(totals[start-672:start+96]).all():
            continue
        if np.min(np.isfinite(ready[start-673:start]).sum(axis=0))<168:
            continue
        if not np.isfinite(ready[start-672:start]).all():
            continue
        with np.load(STAT/'comparison/fy2025/masks_h96.npz',allow_pickle=False) as z:
            schedules=pd.to_datetime(z['origins'].tolist())
            indices=np.flatnonzero(schedules==dates[issue])
        scales_fit=scales(complete_total(ready[:n]))
        recent=ready[start-673:start]
        post=ready[n:start]
        np.savez_compressed(WORK/'monday_inputs.npz',stations=names,recent=recent,post=post,
              recent_dates=dates[start-673:start].to_numpy(dtype='datetime64[ns]'),
              post_dates=dates[n:start].to_numpy(dtype='datetime64[ns]'),target_dates=dates[start:start+96].to_numpy(dtype='datetime64[ns]'),
              actual=raw[start:start+96],history=totals[start-672:start],
              history_dates=dates[start-672:start].to_numpy(dtype='datetime64[ns]'),
              refs=np.stack([np.repeat(ready[issue:issue+1],96,axis=0),ready[start-96:start],ready[start-672:start-576]]),
              scale_level=scales_fit['mean_absolute_training_mw'],scale_mase=scales_fit['mase_lag96_scale_mw'])
        return int(indices[0]) if len(indices) else None,str(dates[issue]),str(dates[start])

def worker(family):
    with np.load(WORK/'monday_inputs.npz',allow_pickle=False) as z:
        stations=z['stations']; recent=z['recent']; recdates=z['recent_dates']
        post=z['post']; postdates=z['post_dates']; target=z['target_dates']
    if family in MODELS[:5]:
        sys.path.insert(0,str(STAT/'src'))
        sys.path.append(str(STAT/'.venv/Lib/site-packages'))
        from inference import forecast
        folder=STAT/'models'/family
        cols=[]
        for j in range(31):
            p=folder/f's{j:02d}.json'
            m=json.loads(load_json(p))
            state=json.loads(load_json(p.with_suffix('.state.json')))
            assert m['station']==state['station']==stations[j]
            result=forecast(m,state,post[:,j],postdates)
            exact(result.index[:96].to_numpy(dtype='datetime64[ns]'),target,'frozen statistical Monday target')
            cols.append(result.to_numpy()[:96])
        pred=np.column_stack(cols)
    else:
        sys.path.insert(0,str(AI))
        from inference import forecast
        result=forecast(recent,recdates,stations,family)
        exact(result.columns.to_numpy(dtype=str),stations,'frozen AI Monday station order')
        exact(result.index[:96].to_numpy(dtype='datetime64[ns]'),target,'frozen AI Monday target')
        pred=result.to_numpy()[:96]
    assert pred.shape==(96,31) and np.isfinite(pred).all()
    np.save(WORK/f'monday_{family}.npy',pred,allow_pickle=False)
    print('Saved Monday',family,flush=True)

def main():
    index,issue,target=choose()
    mode='archived_original_issue' if index is not None else 'additional_frozen_model_inference'
    if index is None:
        for family in MODELS:
            with (ROOT/'logs'/f'monday_{family}.log').open('w',encoding='utf8') as f:
                subprocess.run([sys.executable,'-B',__file__,'--family',family],cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,check=True)
                print('Monday forecast',family,flush=True)
    with np.load(WORK/'monday_inputs.npz',allow_pickle=False) as z:
        y=complete_total(z['actual']); target_times=z['target_dates']; history=z['history']; past=z['history_dates']
        ref=dict(mean_absolute_training_mw=float(z['scale_level']),mase_lag96_scale_mw=float(z['scale_mase']))
        reference=z['refs']
    output={}
    for n,family in enumerate(ALL):
        if family in BASE:
            output[family]=complete_total(reference[n-len(MODELS)])
        elif index is None:
            output[family]=complete_total(np.load(WORK/f'monday_{family}.npy',allow_pickle=False))
        else:
            base=STAT if family in MODELS[:5] else AI
            with np.load(base/'results/independent_test'/f'{family}.npz',allow_pickle=False) as z:
                assert pd.Timestamp(str(z['origins'][index]))==pd.Timestamp(issue)
                output[family]=complete_total(z['predicted'][index,:96])
    pd.DataFrame(dict(timestamp=target_times,actual_mw=y,**output)).to_csv(OUT/'monday_demonstration_predictions.csv',index=False)
    pd.DataFrame(dict(timestamp=past,historical_actual_mw=history)).to_csv(OUT/'monday_demonstration_history.csv',index=False)
    common=np.isfinite(y)&np.logical_and.reduce([np.isfinite(p) for p in output.values()])
    assert common.sum()==96
    rows=[]
    for model,p in output.items():
        rows.append(dict(model=model,demonstration_mode=mode,issue=issue,**score(y,p,common,ref),
                         **peaks(y[None],p[None],common[None])))
    pd.DataFrame(rows).to_csv(OUT/'monday_demonstration_metrics.csv',index=False)
    (OUT/'monday_manifest.json').write_text(json.dumps(dict(issue=issue,target_start=target,target_end=str(pd.Timestamp(target_times[-1])),
        mode=mode,common_points=96,history_points=len(history),technical_note='Only accepted observations up to the Sunday 23:45 issue entered inference.',
        selection='Earliest Monday with a fully displayable observed history and complete 31-station actuals for the 96 Monday points. No forecast-error selection.',
        main_fy2025_scores_include_demonstration=False if index is None else True),indent=2),encoding='utf8')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--family',choices=MODELS)
    a=p.parse_args()
    worker(a.family) if a.family else main()

