"""Verify the aggregate artifacts and package portable evidence without full raw forecasts."""
from agg_common import *
import shutil
import subprocess
import sys
import zipfile

def verify_scores():
    metrics=pd.read_csv(OUT/'aggregated_horizon_metrics.csv')
    scaled=pd.read_csv(OUT/'aggregate_development_scales.csv').iloc[0].to_dict()
    coverage=pd.read_csv(OUT/'aggregated_coverage_report.csv')
    relative=pd.read_csv(OUT/'individual_vs_aggregate_comparison.csv')
    result={}
    archive=ROOT/'aggregated_forecast_predictions.npz'
    with np.load(archive,allow_pickle=False) as z:
        assert len(z['stations'])==31 and z['models'].tolist()==list(ALL)
        for h in H:
            key=f'fy2025_h{h}__'
            y=z[key+'actual_mw']; p=z[key+'predicted_mw']; mask=z[key+'matched_all_13']
            paired=z[key+'matched_ten_families']
            actual_valid=z[key+'actual_all31']; available=z[key+'forecast_all31']
            assert y.shape==(EXPECTED[h],h) and p.shape==(len(ALL),*y.shape)
            exact(actual_valid,np.isfinite(y),f'output h{h} observed totals')
            exact(available,np.isfinite(p),f'output h{h} forecast totals')
            exact(mask,actual_valid&available.all(axis=0),f'output h{h} primary mask')
            exact(paired,actual_valid&available[:10].all(axis=0),f'output h{h} ten mask')
            for k,m in enumerate(ALL):
                row=metrics[(metrics.model==m)&(metrics.horizon_steps==h)].iloc[0]
                vals=score(y,p[k],mask,scaled)
                for field,v in vals.items():
                    np.testing.assert_allclose(v,row[field],rtol=1e-10,atol=1e-10,equal_nan=True)
                for field,v in peaks(y,p[k],mask).items():
                    np.testing.assert_allclose(v,row[field],rtol=1e-10,atol=1e-10,equal_nan=True)
            result[str(h)]=dict(origins=len(y),possible_points=y.size,eligible_actuals=int(actual_valid.sum()),
                shared_points=int(mask.sum()),shared_complete_curves=int(mask.all(axis=1).sum()))
        for fold in FOLDS:
            for h in H:
                assert len(z[f'dev_{fold}_h{h}__origins'])==1
    assert len(metrics)==len(ALL)*len(H)==len(relative)
    assert relative.cancellation_ratio.between(0,1).all()
    original=coverage[coverage.stage=='FY2025']
    exact(original.possible_points,original.both_full_points+original.missing_actual_only+
        original.missing_forecast_only+original.missing_both,'coverage reasons exhaust possible points')
    monday=pd.read_csv(OUT/'monday_demonstration_predictions.csv')
    monday_index=pd.to_datetime(monday.timestamp)
    manifest=json.loads(load_json(OUT/'monday_manifest.json'))
    assert len(monday)==96 and monday_index.dt.dayofweek.eq(0).all()
    assert monday_index[0]==pd.Timestamp(manifest['issue'])+pd.Timedelta(minutes=15)
    assert monday_index[0].strftime('%H:%M')=='00:00' and monday_index.iloc[-1].strftime('%H:%M')=='23:45'
    assert all(monday[m].notna().all() for m in ALL)
    return result

def notebook_smoke():
    # Verify a run with only the files inside the ZIP, no source experiment paths.
    cwd=WORK/'notebook_portability_check'
    cwd.mkdir(exist_ok=True)
    (cwd/'tables').mkdir(exist_ok=True)
    name='LUMEN_Aggregated_Demand_Forecasting.ipynb'
    shutil.copy2(ROOT/name,cwd/name)
    shutil.copy2(ROOT/'agg_common.py',cwd/'agg_common.py')
    for p in ('saved_issue_notebook_fixture.npz','aggregated_horizon_metrics.csv','monday_demonstration_metrics.csv'):
        shutil.copy2(OUT/p,cwd/'tables'/p)
    source=r'''
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import json
from pathlib import Path
space={'display':lambda data:print(data.shape)}
source=json.loads(Path('LUMEN_Aggregated_Demand_Forecasting.ipynb').read_text(encoding='utf8'))
for cell in source['cells']:
    if cell['cell_type']=='code':
        exec(compile(''.join(cell['source']),cell['id'],'exec'),space)
plt.close('all')
print('Completed',sum(c['cell_type']=='code' for c in source['cells']),'portable executable cells')
'''
    run=subprocess.run([sys.executable,'-B','-c',source],cwd=cwd,capture_output=True,text=True)
    (ROOT/'logs/notebook_execution_check.log').write_text(run.stdout+run.stderr,encoding='utf8')
    if run.returncode!=0:
        raise ValueError('Portable notebook failed: '+run.stderr)
    return run.stdout.splitlines()[-1]

def preservation():
    catalogs=[('AI',PROJECT,AI/'comparison/evidence_manifest.json','artifacts'),
               ('Statistical',STAT,STAT/'comparison/evidence_inventory.json','artifacts'),
               ('Model comparison',CMP,CMP/'tables/package_manifest.json','files')]
    result={}
    for label,base,manifest,key in catalogs:
        files=json.loads(load_json(manifest))[key]
        changes=[]
        for f in files:
            path=base/f['path']
            if not path.is_file() or digest(path)!=f['sha256']:
                changes.append(str(path))
        result[label]=dict(checked=len(files),matched=len(files)-len(changes),missing_or_changed=changes)
        if changes:
            raise ValueError(f'Original {label} evidence differs from its preserved manifest: {changes}')
    return result

def main():
    horizons=verify_scores()
    note=notebook_smoke()
    checks=preservation()
    f_count=len(list(FIG.glob('*.png')))
    assert f_count==len(list(FIG.glob('*.svg'))) and f_count>=16
    archive=ROOT/'aggregated_forecast_predictions.npz'
    info=dict(fy2025_alignment_and_scores=horizons,notebook_smoke=note,source_preservation=checks,
              figure_pairs=f_count,full_aggregate_archive=dict(path=archive.name,bytes=archive.stat().st_size,sha256=digest(archive)))
    (OUT/'aggregate_verification.json').write_text(json.dumps(info,indent=2),encoding='utf8')
    portable=[*OUT.glob('*'),*FIG.glob('*'),*ROOT.glob('*.py'),*ROOT.glob('*.ipynb'),ROOT/'README.md',
              ROOT/'aggregated_forecasting_report.md']
    portable=sorted(p for p in portable if p.is_file())
    zip_path=ROOT/'LUMEN_Aggregated_Forecasting_Evidence.zip'
    with zipfile.ZipFile(zip_path,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for path in portable:
            z.write(path,path.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(zip_path) as z:
        assert z.testzip() is None and len(z.namelist())==len(portable)
        for p in portable:
            with z.open(p.relative_to(ROOT).as_posix()) as f:
                assert hashlib.file_digest(f,'sha256').hexdigest()==digest(p)
    print(json.dumps(dict(archive=str(zip_path),size_bytes=zip_path.stat().st_size,entries=len(portable),
                          figures=f_count,evidence=checks,verified_notebook=note),indent=2))
if __name__=='__main__':
    main()

