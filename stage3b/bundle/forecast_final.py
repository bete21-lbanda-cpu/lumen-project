"""Generate endpoint forecasts using frozen final-development models; no target data."""
import argparse,gc,json,hashlib
import numpy as np
import pandas as pd
import joblib
from final_refit_core import *
from run_models import write_json

def write_endpoint_forecasts(output_name='endpoint_forecast',issue_time=None):
 if not output_name or not all(c.isalnum() or c in '_-' for c in output_name):raise ValueError('Use a simple output name')
 manifest=json.loads((RUN/'manifest.json').read_text());assert manifest['status'] in ['models_fitted','complete'];assert manifest['source_fingerprint']==source_fingerprint()
 for item in manifest['model_files']:assert hashlib.sha256((RUN/item['path']).read_bytes()).hexdigest()==item['sha256']
 data=DevelopmentRefitData();origin=endpoint_origin(data,issue_time);out=RUN/'demonstrations'/output_name;out.mkdir(parents=True,exist_ok=True)
 state=history_status(data);pd.DataFrame(state).to_csv(out/'station_history_status.csv',index=False)
 info=json.loads((RUN/'models/ETS_next_hour.json').read_text());curves={};summaries=[];files=[];crossings={}
 for horizon,H in [('next_hour',4),('next_day',96),('next_week',672)]:
  outputs={};inputs=None
  roles=['primary'] if H==4 else ['primary','peak_emphasis']
  for role in roles:
   if H==4:cube,inputs=forecast_ets(data,info,issue_time)
   else:
    bundle=joblib.load(RUN/'models'/f'ExtraTrees_{horizon}_{role}.joblib')
    assert bundle['role']==role and bundle['source_fingerprint']==manifest['source_fingerprint']
    cube,inputs=forecast_tree(data,bundle,H,issue_time);del bundle;gc.collect()
   outputs[role]=cube
   frame=pd.DataFrame(cube,index=inputs['dates'],columns=data.names);frame.index.name='forecast_timestamp'
   path=out/f'{horizon}_{role}.csv';frame.to_csv(path);files.append(path)
   for j,name in enumerate(data.names):
    x=cube[:,j];valid=bool(np.isfinite(x).all());k=int(np.argmax(x)) if valid else None
    summaries.append(dict(horizon=horizon,role=role,station=name,forecast_available=valid,forecast_points=H if valid else 0,
     forecast_mean_mw=float(x.mean()) if valid else None,forecast_minimum_mw=float(x.min()) if valid else None,
     forecast_peak_mw=float(x.max()) if valid else None,forecast_peak_timestamp=str(inputs['dates'][k]) if valid else None,
     issue_timestamp=str(data.dates[origin]),status='unscored demonstration forecast'))
  if H!=4:
   valid=np.isfinite(outputs['primary'])&np.isfinite(outputs['peak_emphasis'])
   crossings[horizon]=dict(compared_points=int(valid.sum()),peak_emphasis_below_primary_points=int((outputs['peak_emphasis'][valid]<outputs['primary'][valid]).sum()),
    interpretation='Two point-forecast variants; no enforced ordering and no calibrated upper-bound meaning')
  np.savez_compressed(out/f'curves_h{H}.npz',forecast_timestamps=np.array([str(t) for t in inputs['dates']]),station_names=np.array(data.names),
   issue_timestamp=np.array(str(data.dates[origin])),history_eligible=inputs['eligible'],**outputs)
  curves[horizon]=dict(steps=H,first_forecast_timestamp=str(inputs['dates'][0]),last_forecast_timestamp=str(inputs['dates'][-1]),available_stations=int(inputs['eligible'].sum()),roles=roles)
 pd.DataFrame(summaries).to_csv(out/'forecast_summary.csv',index=False)
 report=dict(status='complete',purpose='Historical-endpoint demonstration from final development models',issue_timestamp=str(data.dates[origin]),
  development_end_exclusive=str(CUTOFF.date()),time_convention='Publisher local dates and ordered quarter-hour grid retained; no UTC or daylight-saving conversion',station_count=data.nstation,history_eligible_stations=sum(r['history_eligible'] for r in state),
  horizons=curves,variant_crossings=crossings,actual_targets_loaded=False,accuracy_scored=False,final_test_scored=False,
  limitations=['Forecast dates follow the development endpoint in May 2024; they are not current observations.',
   'Peak-emphasis curves are weighted point predictions, not prediction intervals or guaranteed upper bounds.',
   'Missing or quarantined history blocks forecasting; future targets are not required to issue a forecast.'],source_fingerprint=manifest['source_fingerprint'])
 write_json(out/'forecast_manifest.json',report)
 print('ENDPOINT FORECASTS SAVED',out,'eligible stations',report['history_eligible_stations'],flush=True)
 return report

def main():
 p=argparse.ArgumentParser();p.add_argument('--output-name',default='endpoint_forecast');p.add_argument('--issue-time');args=p.parse_args()
 write_endpoint_forecasts(args.output_name,args.issue_time)

if __name__=='__main__':main()
