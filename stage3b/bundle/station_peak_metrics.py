"""Station-relative and peak metrics for already-frozen development forecasts."""
import numpy as np

FLAT_TOLERANCE_MW=1e-6

def mean_or_none(x):
 a=np.asarray(x,dtype=float);a=a[np.isfinite(a)]
 return float(a.mean()) if len(a) else None

def training_references(trusted,cutoff):
 a=np.asarray(trusted[:cutoff],dtype=float)
 median=np.nanmedian(a,axis=0);q90=np.nanquantile(a,.9,axis=0)
 if not np.all(np.isfinite(median)&(median>0)) or not np.isfinite(q90).all():raise ValueError('Invalid training reference')
 return median,q90

def peak_arrays(actual,pred):
 a=np.asarray(actual,dtype=float);p=np.asarray(pred,dtype=float)
 if a.ndim!=2 or p.shape!=a.shape or len(a)==0 or not np.isfinite(a).all() or not np.isfinite(p).all():raise ValueError('Peaks require complete finite curves')
 n,H=a.shape;ai=a.argmax(axis=1);pi=p.argmax(axis=1);r=np.arange(n)
 ap=a[r,ai];pp=p[r,pi];at=p[r,ai]
 timing_valid=(np.ptp(a,axis=1)>FLAT_TOLERANCE_MW)&(np.ptp(p,axis=1)>FLAT_TOLERANCE_MW)
 timing=np.where(timing_valid,np.abs(pi-ai)*15.,np.nan)
 return dict(actual_peak=ap,predicted_peak=pp,actual_peak_index=ai,predicted_peak_index=pi,
  peak_difference=pp-ap,prediction_at_actual_peak=at,at_peak_difference=at-ap,
  actual_peak_shortfall=np.maximum(ap-at,0),peak_shortfall=np.maximum(ap-pp,0),
  timing_minutes=timing,timing_valid=timing_valid,
  actual_tied_maximum=(np.sum(a==ap[:,None],axis=1)>1),predicted_tied_maximum=(np.sum(p==pp[:,None],axis=1)>1))

def peak_summary(actual,pred):
 x=peak_arrays(actual,pred);d=x['peak_difference'];at=x['at_peak_difference']
 return dict(peak_mae_mw=float(np.abs(d).mean()),peak_bias_mw=float(d.mean()),
  peak_underforecast_percent=float(100*np.mean(d < -FLAT_TOLERANCE_MW)),
  peak_shortfall_mean_mw=float(x['peak_shortfall'].mean()),peak_shortfall_p90_mw=float(np.quantile(x['peak_shortfall'],.9)),
  actual_peak_time_mae_mw=float(np.abs(at).mean()),actual_peak_time_bias_mw=float(at.mean()),
  actual_peak_shortfall_mean_mw=float(x['actual_peak_shortfall'].mean()),
  actual_peak_shortfall_p90_mw=float(np.quantile(x['actual_peak_shortfall'],.9)),
  actual_peak_underforecast_percent=float(100*np.mean(at < -FLAT_TOLERANCE_MW)),
  peak_timing_mae_minutes=mean_or_none(x['timing_minutes']),peak_timing_valid_curves=int(x['timing_valid'].sum()),
  actual_tied_peak_curves=int(x['actual_tied_maximum'].sum()),predicted_tied_peak_curves=int(x['predicted_tied_maximum'].sum()))

def curve_metrics(actual,pred,reference_mw,high_threshold_mw):
 a=np.asarray(actual,dtype=float);p=np.asarray(pred,dtype=float)
 if reference_mw<=0 or not np.isfinite(reference_mw):raise ValueError('Reference demand must be positive')
 peaks=peak_summary(a,p);err=p-a;high=a>=high_threshold_mw;he=err[high]
 result=dict(curves=len(a),points=int(a.size),reference_mw=float(reference_mw),high_threshold_mw=float(high_threshold_mw),
  mean_actual_mw=float(a.mean()),mean_absolute_actual_mw=float(np.abs(a).mean()),
  mae_mw=float(np.abs(err).mean()),rmse_mw=float(np.sqrt(np.square(err).mean())),bias_mw=float(err.mean()),
  negative_actual_points=int((a<0).sum()),zero_actual_points=int((a==0).sum()),
  high_points=int(high.sum()),high_point_percent=float(100*high.mean()),
  high_mae_mw=mean_or_none(np.abs(he)),high_rmse_mw=float(np.sqrt(np.square(he).mean())) if len(he) else None,
  high_bias_mw=mean_or_none(he),high_underforecast_percent=float(100*np.mean(he < -FLAT_TOLERANCE_MW)) if len(he) else None,
  high_shortfall_mean_mw=mean_or_none(np.maximum(-he,0)),**peaks)
 for key in ['mae_mw','rmse_mw','peak_mae_mw','actual_peak_shortfall_mean_mw','high_mae_mw']:
  result[key.replace('_mw','_percent_reference')]=None if result[key] is None else float(100*result[key]/reference_mw)
 H=a.shape[1]
 if H%96==0:
  aa=a.reshape(-1,96);pp=p.reshape(-1,96);block=peak_summary(aa,pp)
  result.update({'block_'+key:value for key,value in block.items()})
  result['block_peak_mae_percent_reference']=100*block['peak_mae_mw']/reference_mw
 else:
  result.update({'block_'+key:None for key in peaks})
  result['block_peak_mae_percent_reference']=None
 return result

COUNT_FIELDS={'curves','points','negative_actual_points','zero_actual_points','high_points','peak_timing_valid_curves','actual_tied_peak_curves','predicted_tied_peak_curves',
 'block_peak_timing_valid_curves','block_actual_tied_peak_curves','block_predicted_tied_peak_curves'}
METRICS=['mae_mw','rmse_mw','bias_mw','mae_percent_reference','rmse_percent_reference','peak_mae_mw','peak_bias_mw',
 'peak_mae_percent_reference','peak_underforecast_percent','peak_shortfall_mean_mw','peak_shortfall_p90_mw',
 'actual_peak_time_mae_mw','actual_peak_time_bias_mw','actual_peak_shortfall_mean_mw','actual_peak_shortfall_p90_mw','actual_peak_shortfall_mean_percent_reference',
 'actual_peak_underforecast_percent','peak_timing_mae_minutes','high_point_percent','high_mae_mw','high_rmse_mw','high_bias_mw','high_mae_percent_reference',
 'high_underforecast_percent','high_shortfall_mean_mw','block_peak_mae_mw','block_peak_bias_mw','block_peak_mae_percent_reference',
 'block_peak_underforecast_percent','block_peak_timing_mae_minutes','block_actual_peak_shortfall_mean_mw']

def average_metrics(rows):
 return {key:mean_or_none([r[key] for r in rows if r.get(key) is not None]) for key in METRICS}
