"""Align saved forecasts and generate common-support scores without fitting models."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from experiment import BASE, EPS, HORIZONS, NAMES, ROOT, SOURCE, digest, save

STATS = ('ets', 'arima', 'sarima', 'sarimax', 'prophet')
AI = ROOT/'results/independent_test'
LEGACY = SOURCE/'runs/final_test_v1'
EXPORT = ROOT/'comparison'
METHODS = ('observed_points', 'complete_observed_curves', 'complete_quality_curves')

def require_same(actual, expected, label):
    if not np.array_equal(actual, expected, equal_nan=actual.dtype.kind in 'fc'):
        raise ValueError(f'Alignment differs for {label}')

def metrics(y, p):
    if not len(y):
        return dict(mae_mw=np.nan,rmse_mw=np.nan,wape_pct=np.nan,mape_pct=np.nan,
                    bias_mw=np.nan,absolute_actual_mw=0,mape_positive_points=0)
    y=y.astype('float64')
    error=p.astype('float64')-y
    positive=y>EPS
    total=np.abs(y).sum()
    return dict(mae_mw=np.abs(error).mean(),rmse_mw=np.sqrt(np.square(error).mean()),
                wape_pct=100*np.abs(error).sum()/total if total>EPS else np.nan,
                mape_pct=100*(np.abs(error[positive])/y[positive]).mean() if positive.any() else np.nan,
                bias_mw=error.mean(),absolute_actual_mw=total,mape_positive_points=int(positive.sum()))

def peak_metrics(y, pred, mask):
    if y.ndim==3:
        y,pred,mask=(a.swapaxes(1,2) for a in (y,pred,mask))
    full=mask.all(axis=-1)
    if not full.any():
        return dict(complete_peak_curves=0,peak_mae_mw=np.nan,peak_underforecast_mw=np.nan,
                    peak_timing_mae_hours=np.nan)
    y,pred=y[full],pred[full]
    delta=pred.max(axis=-1)-y.max(axis=-1)
    return dict(complete_peak_curves=int(full.sum()),peak_mae_mw=np.abs(delta).mean(),
                peak_underforecast_mw=np.maximum(-delta,0).mean(),
                peak_timing_mae_hours=np.abs(pred.argmax(axis=-1)-y.argmax(axis=-1)).mean()/4)

def score_rows(name, y, pred, masks, stations, origins, horizon):
    rows=[]
    months=pd.DatetimeIndex(pd.to_datetime(origins.astype(str))).strftime('%Y-%m').to_numpy()
    groups=[('all',slice(None)),*((m,months==m) for m in np.unique(months))]
    for month,select in groups:
        for cohort,target_mask,common in masks:
            for j,station in [(slice(None),'ALL'),*enumerate(stations)]:
                target=target_mask[select,:,j]
                available=target&np.isfinite(pred[select,:,j])
                mask=common[select,:,j]
                a,p=y[select,:,j],pred[select,:,j]
                count=int(mask.sum())
                rows.append(dict(model=name,horizon_steps=horizon,cohort=cohort,month=month,
                    station=station,aggregation='pooled_points',eligible_targets=int(target.sum()),
                    individually_available=int(available.sum()),scored_points=count,**metrics(a[mask],p[mask]),
                    **peak_metrics(a,p,mask)))
    station_rows=pd.DataFrame(rows)
    by_station=station_rows[station_rows.station!='ALL']
    cols=['mae_mw','rmse_mw','wape_pct','mape_pct','bias_mw','peak_mae_mw',
          'peak_underforecast_mw','peak_timing_mae_hours']
    means=by_station.groupby(['model','horizon_steps','cohort','month'],as_index=False)[cols].mean()
    means['station']='ALL'
    means['aggregation']='equal_station_mean'
    means['stations_with_points']=by_station.assign(scored=lambda x:x.scored_points>0).groupby(
        ['model','horizon_steps','cohort','month']).scored.sum().reindex(
        pd.MultiIndex.from_frame(means[['model','horizon_steps','cohort','month']])).to_numpy()
    return pd.concat([station_rows,means],ignore_index=True)

def statistical_file(path, orig, stations, actual):
    with np.load(path,allow_pickle=False) as z:
        for key,value in [('origins',orig),('stations',stations),('actual',actual)]:
            require_same(z[key],value,f'{path.name}/{key}')
        if set(z.files)!={'origins','stations','actual',*STATS}:
            raise ValueError(f'{path.name} requires the five declared statistical prediction arrays')
        for name in STATS:
            pred=z[name]
            if pred.shape!=actual.shape or np.isinf(pred).any() or not np.isfinite(pred).any():
                raise ValueError(f'{path.name}/{name} has invalid dimensions or no usable forecasts')

def build(horizon, stat_dir, dest):
    dest.mkdir(parents=True,exist_ok=True)
    with np.load(LEGACY/f'curves_h{horizon}.npz',allow_pickle=False) as z:
        dates=pd.to_datetime(z['forecast_origins'].tolist()).strftime('%Y-%m-%d %H:%M:%S').to_numpy(dtype=str)
        stations=z['station_names']
        actual=z['actual']
        history=z['history_eligible']
        observed=z['observed_targets']
        quality=z['quality_targets']
        source_indices=z['origins']
    n=len(dates)
    point=np.isfinite(actual)
    require_same(observed,point.all(axis=1),f'h{horizon}/observed completeness')
    if (quality&~observed).any():
        raise ValueError('Quality mask includes an incomplete target curve')
    joint=np.ones(actual.shape,bool)
    for model in NAMES:
        with np.load(AI/f'{model}.npz',allow_pickle=False) as z:
            require_same(z['origins'][:n],dates,f'{model}/origins')
            require_same(z['stations'],stations,f'{model}/stations')
            require_same(z['lead_quarters'],np.arange(1,673),f'{model}/leads')
            stored_actual=z['actual'][:n,:horizon]
            require_same(stored_actual,actual.astype(stored_actual.dtype),f'{model}/actual')
            pred=z['predicted'][:n,:horizon]
            finite=np.isfinite(pred)
            require_same(z['eligible'][:n,:horizon],finite&point,f'{model}/original eligibility')
            require_same(z['error'][:n,:horizon],np.where(finite&point,pred-stored_actual,np.nan),f'{model}/error')
            joint &= finite
    stat_path=stat_dir/f'h{horizon}.npz' if stat_dir else None
    if stat_path:
        statistical_file(stat_path,dates,stations,actual)
        with np.load(stat_path,allow_pickle=False) as z:
            for name in STATS:
                joint &= np.isfinite(z[name])
    leads=np.arange(1,horizon+1)
    target=pd.to_datetime(dates.tolist()).to_numpy(dtype='datetime64[m]')[:,None]+leads.astype('timedelta64[m]')*15
    observed_curves=np.broadcast_to(observed[:,None,:],actual.shape)
    quality_curves=np.broadcast_to(quality[:,None,:],actual.shape)
    # Complete-curve cohorts must have a full forecast from every included model.
    full=joint.all(axis=1)[:,None,:]
    masks=[(METHODS[0],point,point&joint),
           (METHODS[1],observed_curves,observed_curves&full),
           (METHODS[2],quality_curves,quality_curves&full)]
    path=dest/f'axes_masks_h{horizon}.npz'
    np.savez_compressed(path,origins=dates,stations=stations,origin_source_indices=source_indices,
        lead_quarters=leads,target_timestamp=target,actual=actual,
        legacy_history_eligible=history,finite_actual=point,observed_complete=observed,quality_complete=quality,
        **{f'common_{key}':mask for key,_,mask in masks})
    if not stat_path:
        return dict(horizon=horizon,origins=n,shape=list(actual.shape),mask_file=path.name,
                    ai_only_common_counts={key:int(mask.sum()) for key,_,mask in masks})
    if not any(mask.any() for _,_,mask in masks):
        raise ValueError(f'No shared scoring points at horizon {horizon}')
    parts=[]
    for name in NAMES:
        with np.load(AI/f'{name}.npz',allow_pickle=False) as z:
            parts.append(score_rows(name,actual,z['predicted'][:n,:horizon],masks,stations,dates,horizon))
    with np.load(stat_path,allow_pickle=False) as z:
        for name in STATS:
            parts.append(score_rows(name,actual,z[name],masks,stations,dates,horizon))
    # Baselines receive their own explicit all-family-plus-baseline joint mask.
    with np.load(AI/'references.npz',allow_pickle=False) as z:
        require_same(z['origins'][:n],dates,'baseline/origins')
        require_same(z['stations'],stations,'baseline/stations')
        stored_actual=z['actual'][:n,:horizon]
        require_same(stored_actual,actual.astype(stored_actual.dtype),'baseline/actual')
        predicates={name:np.isfinite(z[name][:n,:horizon]) for name in BASE}
        baseline_joint=np.logical_and.reduce(list(predicates.values()))
        secondary=[(key,target_mask,common&(baseline_joint if key==METHODS[0] else baseline_joint.all(axis=1)[:,None,:]))
                   for key,target_mask,common in masks]
        for name in BASE:
            parts.append(score_rows(name,actual,z[name][:n,:horizon],secondary,stations,dates,horizon).assign(panel='all_families_plus_baselines'))
    for name in (*NAMES,*STATS):
        file=AI/f'{name}.npz' if name in NAMES else stat_path
        with np.load(file,allow_pickle=False) as z:
            pred=z['predicted'][:n,:horizon] if name in NAMES else z[name]
            parts.append(score_rows(name,actual,pred,secondary,stations,dates,horizon).assign(panel='all_families_plus_baselines'))
    np.savez_compressed(dest/f'baseline_panel_masks_h{horizon}.npz',**{key:mask for key,_,mask in secondary})
    pd.concat(parts,ignore_index=True).fillna({'panel':'all_ten_families'}).to_csv(dest/f'common_metrics_h{horizon}.csv',index=False)
    return dict(horizon=horizon,origins=n,shape=list(actual.shape),mask_file=path.name,
                statistical_input=str(stat_path.resolve()),statistical_input_sha256=digest(stat_path),
                ten_family_common_counts={key:int(mask.sum()) for key,_,mask in masks})

def manifest():
    groups=['models','results','configs','data','checkpoints','figures','reports','logs','output/pdf']
    files=[p for group in groups for p in (ROOT/group).rglob('*') if p.is_file()]
    files += [p for p in ROOT.iterdir() if p.is_file()]
    files += [p for p in EXPORT.rglob('*') if p.is_file() and p.name!='evidence_manifest.json']
    files += [LEGACY/f'curves_h{h}.npz' for h in HORIZONS]
    for name in ('manifest.json','specification.json','summary.csv','station_metrics.csv','monthly_metrics.csv','coverage.csv'):
        if (LEGACY/name).exists():
            files.append(LEGACY/name)
    from experiment import source_paths
    files.extend(source_paths(True))
    files.extend(sorted((SOURCE/'source_reference').glob('Ausgrid_FY20*_original.zip')))
    rows=[dict(path=str(p.relative_to(SOURCE)),size_bytes=p.stat().st_size,sha256=digest(p))
          for p in sorted(set(files))]
    for family in NAMES:
        folder=ROOT/'models'/family
        info=json.loads((folder/'metadata.json').read_text())
        artifact=next(folder.glob('model.*'))
        if digest(artifact)!=info['model_sha256']:
            raise ValueError(f'Final model checksum mismatch for {family}')
    save(EXPORT/'evidence_manifest.json',dict(path_base=str(SOURCE),artifacts=rows,
        evidence_scope='AI study and available legacy reserved comparator, including canonical inputs',
        final_models_retained=list(NAMES)))
    print('Checksummed',len(rows),'evidence files',flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--statistical-dir',type=Path)
    parser.add_argument('--manifest-only',action='store_true')
    args=parser.parse_args()
    if not args.manifest_only:
        if args.statistical_dir:
            for h in HORIZONS:
                path=args.statistical_dir/f'h{h}.npz'
                if not path.is_file():
                    parser.error(f'Missing statistical input {path}')
        dest=EXPORT/('ten_family' if args.statistical_dir else 'alignment')
        rows=[build(h,args.statistical_dir,dest) for h in HORIZONS]
        save(dest/'manifest.json',dict(horizons=rows,ai_families=NAMES,statistical_families=STATS,
             status='ten_family_scores_exported' if args.statistical_dir else 'aligned_ai_evidence_awaiting_five_statistical_paths'))
        print(json.dumps(rows,indent=2))
    else:
        manifest()

if __name__=='__main__':
    main()

