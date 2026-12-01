"""Verify state export, one rolled issue per family and shared comparison masks."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from common import *
from inference import forecast

def main():
    _,clean,dev_ticks,dates,names,_=read_dev()
    test,test_ticks=read_test(names,dev_ticks)
    grid=dates_for(np.r_[dev_ticks,test_ticks])
    rows=[]
    for family in FAMILIES:
        file=ROOT/'models'/family/'s00.json'
        info=load(file); state=load(file.with_suffix('.state.json'))
        with np.load(ROOT/'results/independent_test'/f'{family}.npz') as z:
            indices=np.flatnonzero(np.isfinite(z['predicted'][:,:,0]).all(axis=1))
            i=indices[len(indices)//2]
            issue=int(grid.get_indexer([pd.Timestamp(str(z['origins'][i]))])[0])
            pred=forecast(info,state,test[:issue-len(dates)+1,0],grid[len(dates):issue+1]).to_numpy()
            np.testing.assert_allclose(pred,z['predicted'][i,:,0],atol=1e-8,rtol=1e-9)
            rows.append(dict(family=family,station=names[0],issue=str(grid[issue]),
                             max_absolute_difference_mw=float(np.max(abs(pred-z['predicted'][i,:,0])))))
    masks={}
    for h in HS:
        root=ROOT/'comparison/fy2025'
        with np.load(root/f'masks_h{h}.npz') as z, np.load(root/f'pairwise_points_h{h}.npz') as pairs:
            valid=z['finite_actual']
            for key in pairs.files:
                if key=='shape':
                    continue
                a,b=key.split('__')
                pair=np.unpackbits(pairs[key],count=valid.size).reshape(valid.shape).astype(bool)
                exact(pair,valid&z[f'{a}_available']&z[f'{b}_available'],key)
            common=valid&np.logical_and.reduce([z[f'{f}_available'] for f in (*FAMILIES,*AI_FAMILIES)])
            exact(common,z['all_ten_families__observed_points'],'ten family observed points')
            masks[str(h)]={'pairwise_masks_verified':len(pairs.files)-1,'ten_family_points':int(common.sum())}
    js(ROOT/'comparison/final_verification.json',dict(rolling_state_checks=rows,mask_checks=masks))
    print('Rolling state and shared mask checks passed')
if __name__=='__main__':
    main()

