"""Pilot station-specific comparison and forecast-time causality checks."""
import json
from pathlib import Path

import experiment as e
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesRegressor

from runner import origin_index, predict, score

R=e.ROOT

def main():
    raw,clean,dates,names,_=e.read()
    root=R/'results/pilot'
    label=e.FOLDS[1]
    stamp=origin_index(dates,label)
    rng=np.random.default_rng(e.SEED)
    pilot_names=json.loads((root/'stations.json').read_text())
    scale=e.station_scale(clean[:stamp+1])
    f=e.Features(clean[:stamp+1],dates[:stamp+1],scale)
    sample=clean[stamp-e.H:stamp+1].copy()
    times=dates[stamp-e.H:stamp+1]
    short=e.Features(sample,times,scale)
    changed=e.Features(np.vstack([sample,np.full((e.H,31),1e9)]),
        times.append(pd.date_range(times[-1]+pd.Timedelta(minutes=15),periods=e.H,freq='15min')),scale)
    lead=np.array([1,4,96,97,671,672])
    origin=np.full(len(lead),e.H)
    stations=np.arange(len(lead))
    np.testing.assert_allclose(short.tree(origin,stations,lead),changed.tree(origin,stations,lead),
                               rtol=0,atol=0)
    for ctx in (96,672):
        for left,right in zip(short.neural(origin,stations,ctx),changed.neural(origin,stations,ctx)):
            np.testing.assert_array_equal(left,right)
    actual=e.actual_paths(raw,np.array([stamp]))[0]
    with np.load(root/label[:10]/'extra_trees_0.npz') as z:
        global_pred=z['predicted'][0]
    rows=[]
    for j,name in enumerate(pilot_names):
        s=names.index(name)
        x,y=e.tree_rows(f,*e.training_pairs(f,0,stamp,300,[s],rng),e.SEED+s)
        config=e.CFG['extra_trees'][0]
        model=ExtraTreesRegressor(**config,n_jobs=1,random_state=e.SEED+s)
        model.fit(x,y)
        local=predict(model,'extra_trees',f,np.array([stamp]),[s],config,'cpu')[0,:,0]
        for h in e.HORIZONS:
            a=actual[:h,s]
            p=global_pred[:h,j]
            q=local[:h]
            mask=np.isfinite(a)&np.isfinite(p)&np.isfinite(q)
            rows.append(dict(station=name,horizon=h,matched_points=int(mask.sum()),local_training_rows=len(y),
                             global_mae_mw=score(a,p,mask)['mae'],local_mae_mw=score(a,q,mask)['mae']))
    pd.DataFrame(rows).to_csv(root/'station_specific_comparison.csv',index=False)
    e.save(root/'integrity_checks.json',dict(status='passed',future_demand_perturbation='Tree and neural features unchanged',
        note='Synthetic post-issue demand was changed to one billion MW. Calibration and scaling were held fixed.'))
    print('Pilot diagnostics completed')

if __name__=='__main__':
    main()

