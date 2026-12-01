"""Collect portable comparison documentation and checksum the completed study."""
import shutil
from common import *
from research_report import inventory

def main():
    folder=ROOT/'comparison/statistical_evidence'
    folder.mkdir(parents=True,exist_ok=True)
    paths=[
        *(ROOT/'results').glob('statistical_*.csv'),
        ROOT/'results/validation/shared_validation_metrics.csv',
        ROOT/'results/pilot/pilot_metrics.csv',
        ROOT/'results/data_quality/dataset_hash_manifest.json',
        ROOT/'configs/statistical_model_configurations.json',
        ROOT/'configs/environment_hardware.json',
        ROOT/'configs/screening.json',
        ROOT/'models/model_artifact_manifest.json',
        ROOT/'models/endpoint_state_manifest.json',
        ROOT/'reports/statistical_technical_report.md',
        ROOT/'COMPARISON_PROTOCOL.md',
        ROOT/'requirements.txt',
    ]
    for path in paths:
        shutil.copyfile(path,folder/path.name)
    figures=ROOT/'comparison/figures'
    figures.mkdir(exist_ok=True)
    for path in (ROOT/'figures').iterdir():
        if path.suffix in ('.png','.svg'):
            shutil.copyfile(path,figures/path.name)
    shutil.copyfile(ROOT/'COMPARISON_PROTOCOL.md',ROOT/'comparison/COMPARISON_PROTOCOL.md')
    shutil.copyfile(ROOT/'README.md',ROOT/'comparison/README.md')
    js(ROOT/'comparison/portable_manifest.json',dict(experiment='lumen_statistical_v1',
       evidence_subdirectory=folder.name,files={p.name:sha(p) for p in paths},
       predictions='statistical_inputs/h{steps}.npz',shared_scoring='fy2025/shared_metrics.csv',
       common_masks='fy2025/masks_h{steps}.npz',pairwise_masks='fy2025/pairwise_points_h{steps}.npz',
       origin_validation='validation',artifact_paths_base='statistical project root',figures='figures',
       family_selection_scope='Within-family configurations frozen before FY2025; family ranking deferred'))
    inventory()
    stats=load(ROOT/'comparison/evidence_inventory.json')
    print('Checksummed',len(stats['artifacts']),'statistical evidence files and verified the AI inventory',flush=True)
if __name__=='__main__':
    main()

