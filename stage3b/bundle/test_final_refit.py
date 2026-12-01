import unittest
import numpy as np
import pandas as pd
from final_refit_core import *

class FinalRefitTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.data=DevelopmentRefitData()
 def test_cutoff_is_complete_development_prefix(self):
  d=self.data;self.assertEqual(d.train_stop,len(d.raw));self.assertEqual(d.train_stop,d.val_stop);self.assertEqual(d.train_end,CUTOFF)
  self.assertEqual(d.dates[-1],pd.Timestamp('2024-04-30 23:45'));self.assertTrue(np.all(np.diff(d.ticks)==1))
 def test_references_include_full_prefix(self):
  d=self.data
  np.testing.assert_array_equal(d.medians,np.nanmedian(d.raw,axis=0));np.testing.assert_array_equal(d.high_threshold,np.nanquantile(d.raw,.9,axis=0))
 def test_final_training_targets_stay_before_cutoff(self):
  d=self.data
  for H in [96,672]:
   X,y,s,o,h,target,w,details=training_examples(d,H)
   self.assertEqual(len(y),19995);self.assertTrue(np.all(o+H<d.train_stop));self.assertTrue(np.isfinite(X).all())
   np.testing.assert_array_equal(target,d.raw[o+h,s]);np.testing.assert_array_equal(y,(target/d.medians[s]).astype(np.float32))
   self.assertTrue(np.all(d.dates[o+h]<CUTOFF))
 def test_weights_preserve_equal_station_mass(self):
  d=self.data;X,y,s,o,h,target,w,details=training_examples(d,96)
  for j in range(31):
   self.assertEqual((s==j).sum(),645);self.assertAlmostEqual(w[s==j].sum(),645,places=9)
   hi=(s==j)&(target>=d.high_threshold[j]);low=(s==j)&~hi
   if hi.any() and low.any():self.assertAlmostEqual(w[hi][0]/w[low][0],4)
 def test_history_is_sufficient_without_future_targets(self):
  d=self.data;o=len(d.raw)-1
  self.assertTrue(d.history_eligible(np.arange(31),np.full(31,o)).all())
  self.assertFalse(d.eligible(np.arange(31),np.full(31,o),672).any())
  for H in [4,96,672]:
   x=endpoint_inputs(d,H);self.assertEqual(x['X'].shape,(31*H,51));self.assertTrue(np.isfinite(x['X']).all());self.assertEqual(x['dates'][0],CUTOFF)
 def test_no_backcast_or_later_issue_with_final_parameters(self):
  for stamp in ['2024-01-01','2024-05-01']:
   with self.assertRaises(ValueError):endpoint_origin(self.data,stamp)
 def test_refit_has_no_validation_score_path(self):
  with self.assertRaises(RuntimeError):self.data.validation(96)
  with self.assertRaises(RuntimeError):self.data.issue_origins()
 def test_tree_config_matches_frozen_candidate(self):
  for H in [96,672]:
   p=final_estimator(H).get_params()
   for k,v in TREE_CONFIG.items():self.assertEqual(p[k],v)
   self.assertEqual(p['n_jobs'],1);self.assertEqual(p['random_state'],SEED+H)
 def test_missing_current_observation_blocks_forecast(self):
  d=self.data;old=d.raw[-1,0]
  try:
   d.raw[-1,0]=np.nan;x=endpoint_inputs(d,96);self.assertFalse(x['eligible'][0]);self.assertEqual(x['eligible'].sum(),30)
  finally:d.raw[-1,0]=old
 def test_unfilled_history_blocks_forecast(self):
  d=self.data;old=d.filled[-2,0];prefix=d.input_bad_prefix[-2:,0].copy()
  try:
   d.filled[-2,0]=np.nan;d.input_bad_prefix[-2:,0]+=1;x=endpoint_inputs(d,96);self.assertFalse(x['eligible'][0]);self.assertEqual(x['eligible'].sum(),30)
  finally:d.filled[-2,0]=old;d.input_bad_prefix[-2:,0]=prefix
 def test_endpoint_ets_matches_reference(self):
  d=self.data;config={'period':96,'damped':False};params={'smoothing_level':.3,'smoothing_trend':.01,'smoothing_seasonal':.05}
  info=dict(station_names=d.names,train_end_exclusive='2024-05-01',config=config,parameters=[params]*31)
  cube,inputs=forecast_ets(d,info);self.assertEqual(cube.shape,(4,31));self.assertTrue(np.isfinite(cube).all())
  hist,_=d.clean_history(0,len(d.raw)-1);np.testing.assert_allclose(cube[:,0],ets_reference(hist,config,params,4),rtol=2e-6,atol=2e-5)

if __name__=='__main__':unittest.main(verbosity=2)
