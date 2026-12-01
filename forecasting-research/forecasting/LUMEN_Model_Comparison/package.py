"""Verify preserved inputs and package new engineering evidence only."""
from common import *
import hashlib
import json
import zipfile
import numpy as np
import pandas as pd

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def records_for(folder, manifest, parent):
    record=json.loads(manifest.read_text(encoding='utf-8-sig'))
    rows=[]
    for item in record['artifacts']:
        path=parent/item['path']
        found=digest(path) if path.is_file() else None
        rows.append(dict(path=str(path),expected_sha256=item['sha256'],actual_sha256=found,
                         matches=found==item['sha256']))
    return rows

def validate():
    run=pd.read_csv(OUT/'standardised_runtime_benchmark.csv')
    paired=pd.read_csv(OUT/'paired_error_comparison.csv')
    intervals=pd.read_csv(OUT/'confidence_intervals.csv')
    p=pd.read_csv(OUT/'statistical_significance_results.csv')
    matrix=pd.read_csv(OUT/'engineering_decision_matrix.csv')
    sens=pd.read_csv(OUT/'decision_matrix_sensitivity.csv')
    assert len(run)==30 and set(run.family)==set(MODELS) and set(run.horizon_steps)==set(HS)
    assert run.warm_repetitions.eq(36).all() and np.isfinite(run.warm_p95_ms).all() and (run.warm_p95_ms>=run.warm_median_ms).all()
    env=json.loads((OUT/'runtime_environment.json').read_text())
    assert all(r['num_threads']==1 for backend in env['backends'].values() for r in backend)
    assert len(paired)==270 and len(intervals)==1620 and len(p)==1620 and p['primary'].sum()==270
    assert p.p_holm.between(0,1).all()
    assert len(matrix)==30 and matrix.deployment_suitability.isna().all()
    assert len(sens)==240 and len(sens.horizon_steps.unique())==3
    for name in ['station_consistency.csv','monthly_consistency.csv','peak_demand_analysis.csv','lead_time_analysis.csv']:
        assert (OUT/name).is_file() and (OUT/name).stat().st_size>100
    assert (ROOT/'comparative_engineering_report.md').stat().st_size>5000
    for ext in ('png','svg'):
        assert len(list(FIG.glob(f'*.{ext}')))>=10
    rows=dict(ai=records_for(AI,AI/'comparison/evidence_manifest.json',PROJECT),
              statistical=records_for(STAT,STAT/'comparison/evidence_inventory.json',STAT))
    mismatches=[r for group in rows.values() for r in group if not r['matches']]
    result=dict(source_inventory_counts={k:len(v) for k,v in rows.items()},
        all_source_inventory_items_match=not mismatches,source_checks=rows,
        checked_runtime_cells=len(run),paired_contrasts=len(paired),intervals=len(intervals),
        tests=len(p),objective_model_horizon_rows=len(matrix),sensitivity_rows=len(sens))
    (OUT/'preservation_and_validation.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    if mismatches:
        raise ValueError(f'Source checksum differences to investigate: {[(x["path"],x["actual_sha256"]) for x in mismatches]}')
    return result

def main():
    verify=validate()
    paths=[*OUT.glob('*'),*FIG.glob('*'),*ROOT.glob('*.py'),ROOT/'README.md',ROOT/'comparative_engineering_report.md']
    paths=sorted(p for p in paths if p.is_file() and p.name!='package_manifest.json')
    manifest=OUT/'package_manifest.json'
    manifest.write_text(json.dumps({'files':[{ 'path':p.relative_to(ROOT).as_posix(),
                         'bytes':p.stat().st_size,'sha256':digest(p)} for p in paths]},indent=2),encoding='utf8')
    paths.append(manifest)
    target=ROOT/'LUMEN_Final_Comparison_Evidence.zip'
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for f in paths:
            z.write(f,f.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None and len(z.namelist())==len(paths)
        for path in paths:
            with z.open(path.relative_to(ROOT).as_posix()) as f:
                assert hashlib.file_digest(f,'sha256').hexdigest()==digest(path)
    print(json.dumps(dict(zip=str(target),size_bytes=target.stat().st_size,archive_entries=len(paths),
        sources_verified=verify['source_inventory_counts']),indent=2))
if __name__=='__main__':
    main()

