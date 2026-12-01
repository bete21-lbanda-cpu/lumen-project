"""Package the fitted final models with the inputs needed for endpoint inference."""
from pathlib import Path
import json,hashlib,zipfile
from final_refit_core import ROOT,RUN,SOURCE_CACHE,REGISTRY,source_fingerprint

def main():
 v=json.loads((RUN/'verification_report.json').read_text());assert v['status']=='passed' and v['source_fingerprint']==source_fingerprint()
 qa=json.loads((RUN/'pdf_visual_review.json').read_text());pdf=ROOT/'output/pdf/Final_Development_Models_and_Forecasts.pdf'
 assert qa['status']=='passed' and qa['pdf_sha256']==hashlib.sha256(pdf.read_bytes()).hexdigest()
 portable=json.loads((RUN/'portable_inference_check.json').read_text());manifest=json.loads((RUN/'manifest.json').read_text())
 assert portable['status']=='passed' and portable['source_fingerprint']==source_fingerprint()
 assert portable['reproduced_forecast_values']==47740 and portable['exact_forecast_arrays_match']
 assert portable['tested_model_files']==manifest['model_files']
 files=sorted(p for p in RUN.rglob('*') if p.is_file())
 code=['final_refit_core.py','run_final_refit.py','forecast_final.py','test_final_refit.py','verify_final_refit.py','make_final_refit_report.py','package_final_models.py','check_final_model_bundle.py','CURRENT_STAGE.md',
 'FINAL_REFIT_WORKFLOW.md','requirements-final-runtime.txt','requirements.lock.txt','peak_weighting_core.py','run_peak_weighting.py','station_peak_metrics.py','tuning_core.py','run_tuning.py',
 'data_pipeline.py','quality_pipeline.py','run_models.py','run_quality_models.py','run_quality_cv.py','run_cross_validation.py','build_canonical_sources.py']
 files.extend(ROOT/n for n in code);files.extend([SOURCE_CACHE,REGISTRY,pdf])
 spec=json.loads((RUN/'specification.json').read_text());files.extend(ROOT/item['path'] for item in spec['evidence_files'])
 files=list(dict.fromkeys(files))
 meta={'files':[{'path':p.relative_to(ROOT).as_posix(),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]}
 note="""# Final development models and endpoint forecasts

Start with output/pdf/Final_Development_Models_and_Forecasts.pdf and runs/final_refit_v1/MODEL_CARD.md.

This archive includes fitted model files, station references, canonical development observations,
frozen quality labels, code, checks and five demonstration forecast CSVs. The forecasts are issued
at 2024-04-30 23:45 and cover the next hour, day and week. Future actuals are not loaded or scored.
FY2025 remains reserved. This is historical endpoint inference, not a current live feed.

Use Python 3.12 with the exact versions in requirements-final-runtime.txt. In the archive root:

    python forecast_final.py --output-name endpoint_repeat
    python verify_final_refit.py

The original project .venv can also run these commands from a separately extracted folder.
The current adapter supports the development endpoint only; rolling final evaluation needs a
prefix-only history adapter with frozen model scales. Read FINAL_REFIT_WORKFLOW.md before extending it.

Normal and peak-emphasis curves are separate point forecasts and can cross. The peak alternative
is not a prediction interval or guaranteed upper bound. Raw publisher archives and the complete earlier
CV forecast arrays remain in the full project, rather than this model handover package.

The included evidence files preserve the final candidate decision. All file checksums are listed
in model_bundle_manifest.json and the written archive is checked against them.
"""
 archive=ROOT/'final_refit_v1_model_bundle.zip'
 with zipfile.ZipFile(archive,'w') as z:
  for p,item in zip(files,meta['files']):
   method=zipfile.ZIP_STORED if p.suffix.lower() in ['.joblib','.npz','.png','.pdf'] else zipfile.ZIP_DEFLATED
   z.write(p,item['path'],compress_type=method,compresslevel=None if method==zipfile.ZIP_STORED else 6)
  z.writestr('MODEL_BUNDLE_README.md',note,compress_type=zipfile.ZIP_DEFLATED)
  z.writestr('model_bundle_manifest.json',json.dumps(meta,indent=2),compress_type=zipfile.ZIP_DEFLATED)
 with zipfile.ZipFile(archive) as z:
  assert z.testzip() is None
  for item in meta['files']:
   data=z.read(item['path']);assert len(data)==item['bytes'] and hashlib.sha256(data).hexdigest()==item['sha256']
 meta.update(archive_path=str(archive),archive_bytes=archive.stat().st_size,archive_sha256=hashlib.sha256(archive.read_bytes()).hexdigest(),archive_verification='passed')
 (ROOT/'final_refit_v1_model_bundle_manifest.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
 print('FINAL MODEL BUNDLE VERIFIED',len(files),'files',archive.stat().st_size,'bytes',flush=True)

if __name__=='__main__':main()
