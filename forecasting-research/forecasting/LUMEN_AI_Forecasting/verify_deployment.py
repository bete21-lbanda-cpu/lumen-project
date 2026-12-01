"""Verify public inference against the recorded forecast at the development endpoint."""
import json
import numpy as np

import experiment as e
from inference import forecast

def main():
    _,clean,dates,names,cut=e.read()
    folder=e.ROOT/'results/independent_test'
    checks={}
    for name in e.NAMES:
        end=cut-1
        history=clean[end-e.H:end+1,::-1]
        frame=forecast(history,dates[end-e.H:end+1],names[::-1],name)
        with np.load(folder/(name+'.npz'),allow_pickle=False) as z:
            expected=z['predicted'][0]
            if z['origins'][0]!=str(dates[end]):
                raise AssertionError('First independent prediction has an unexpected issue time')
        observed=frame.to_numpy()
        np.testing.assert_allclose(observed,expected,rtol=2e-6,atol=2e-5,equal_nan=True)
        if frame.shape!=(672,31) or list(frame.columns)!=names:
            raise AssertionError('Public inference returned the wrong shape or station identities')
        checks[name]={'shape':list(frame.shape),'max_absolute_difference_mw':float(np.nanmax(abs(observed-expected))),
                      'station_order_normalized':True}
    e.save(e.ROOT/'results/deployment_verification.json',checks)
    raw,_,test_dates,_,split=e.read(True)
    origins=e.schedule(test_dates,split)
    schedule={}
    for horizon in e.HORIZONS:
        existing=e.SOURCE/f'runs/final_test_v1/curves_h{horizon}.npz'
        proposed=origins[origins+horizon<len(raw)]
        if not existing.exists():
            schedule[str(horizon)]={'saved_statistical_origins_available':False,'ai_origins':len(proposed)}
            continue
        with np.load(existing,allow_pickle=False) as z:
            matched=np.array_equal(z['origins'],proposed)
        schedule[str(horizon)]={'saved_statistical_origins_available':True,'ai_origins':len(proposed),
                                'exact_origin_match':bool(matched)}
    e.save(e.ROOT/'results/independent_test/statistical_schedule_check.json',schedule)
    print(json.dumps(checks,indent=2))

if __name__=='__main__':
    main()

