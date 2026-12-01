"""Verify a separately extracted model bundle reproduces all endpoint predictions."""
from pathlib import Path
import json,hashlib,zipfile,subprocess,sys
import numpy as np
ROOT=Path(__file__).resolve().parent

def main():
 archive=ROOT/'final_refit_v1_model_bundle.zip';outer=json.loads((ROOT/'final_refit_v1_model_bundle_manifest.json').read_text())
 assert outer['archive_verification']=='passed' and hashlib.sha256(archive.read_bytes()).hexdigest()==outer['archive_sha256']
 deployment=ROOT/'deployment/final_refit_v1_verified'
 if deployment.exists():raise FileExistsError('Separate deployment check folder already exists; preserve it and choose a new version')
 deployment.mkdir(parents=True);resolved=deployment.resolve()
 with zipfile.ZipFile(archive) as z:
  for entry in z.infolist():
   target=(deployment/entry.filename).resolve();assert target.is_relative_to(resolved),'Archive entry would escape deployment folder'
  z.extractall(deployment)
  internal=json.loads(z.read('model_bundle_manifest.json'))
 for item in internal['files']:
  p=deployment/item['path'];assert hashlib.sha256(p.read_bytes()).hexdigest()==item['sha256']
 result=subprocess.run([sys.executable,str(deployment/'forecast_final.py'),'--output-name','portable_check'],cwd=deployment,capture_output=True,text=True,check=True)
 print(result.stdout.strip(),flush=True)
 inspect="import json;from final_refit_core import ROOT,SOURCE_CACHE,REGISTRY;print(json.dumps({'root':str(ROOT.resolve()),'cache':str(SOURCE_CACHE.resolve()),'registry':str(REGISTRY.resolve())}))"
 paths=json.loads(subprocess.run([sys.executable,'-c',inspect],cwd=deployment,capture_output=True,text=True,check=True).stdout)
 assert Path(paths['root'])==resolved and Path(paths['cache']).is_relative_to(resolved) and Path(paths['registry']).is_relative_to(resolved)
 original=ROOT/'runs/final_refit_v1/demonstrations/endpoint_forecast';copy=deployment/'runs/final_refit_v1/demonstrations/portable_check';count=0
 for H in [4,96,672]:
  with np.load(original/f'curves_h{H}.npz') as a,np.load(copy/f'curves_h{H}.npz') as b:
   for key in a.files:np.testing.assert_array_equal(a[key],b[key])
   for role in (['primary'] if H==4 else ['primary','peak_emphasis']):count+=a[role].size
 assert count==47740
 metadata=json.loads((copy/'forecast_manifest.json').read_text());assert not metadata['accuracy_scored'] and not metadata['actual_targets_loaded']
 report=dict(status='passed',source_fingerprint=metadata['source_fingerprint'],separate_deployment_folder=str(resolved),copied_payload_files=len(internal['files']),
  runtime_uses_copied_inputs=paths,reproduced_forecast_values=count,exact_forecast_arrays_match=True,actual_future_targets_loaded=False,final_test_scored=False,
  tested_model_files=json.loads((ROOT/'runs/final_refit_v1/manifest.json').read_text())['model_files'],
  note='The verified extracted deployment copy is retained as a ready-to-run handover artifact. Adding this evidence to the archive does not change model or data payloads.')
 (ROOT/'runs/final_refit_v1/portable_inference_check.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
 print('PORTABLE INFERENCE CHECK PASSED',count,'identical forecast values',flush=True)

if __name__=='__main__':main()
