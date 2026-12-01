"""Integration checks on read-only copied model artifacts and historical inputs."""
import json
from copy import deepcopy
from pathlib import Path
import unittest

import numpy as np
import pandas as pd

from lumen_forecast.engine import ForecastEngine,ForecastInputError,ArtifactIntegrityError
from lumen_forecast.adapter import ForecastAdapter
from lumen_forecast.aggregation import aggregate_mw

ROOT=Path(__file__).resolve().parents[1]
HORIZONS={'next_hour':4,'next_day':96,'next_week':672}
FAMILIES=['sarimax','ets','xgboost','random_forest','extra_trees']

class TestIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config=json.loads((ROOT/'forecast_config.json').read_text())
        cls.engine=ForecastEngine()
        raw=pd.read_csv(ROOT/'demo/historical_inputs.csv',float_precision='round_trip')
        cls.timestamps=pd.DatetimeIndex(pd.to_datetime(raw.pop('timestamp')))
        cls.names=raw.columns.tolist()
        cls.data=raw.to_numpy().astype(float)
        with np.load(ROOT/'demo/reference_forecasts.npz',allow_pickle=False) as z:
            cls.references={m:z[m] for m in FAMILIES}
            cls.issues=pd.to_datetime(z['origins'].tolist())
            assert z['stations'].tolist()==cls.names

    def issue_data(self,i):
        end=self.timestamps.get_loc(self.issues[i])+1
        return self.timestamps[:end],self.data[:end]

    def test_01_load_every_family_and_reference_at_two_issues(self):
        maximum=0.
        for family in FAMILIES:
            self.engine.load_family(family)
            override=deepcopy(self.config)
            override['horizons']['next_week'].update(primary=family,alternative=None)
            e=ForecastEngine(override)
            e.loaded=self.engine.loaded
            for i in range(2):
                stamps,values=self.issue_data(i)
                out=e.forecast(stamps,self.names,values,horizons=['next_week'])['forecasts']['next_week']
                forecast=np.array(out['station_forecast_mw'],float)
                assert out['status']=='complete' and out['model']==family and forecast.shape==(672,31)
                ref=self.references[family][i]
                np.testing.assert_allclose(forecast,ref,atol=4e-5,rtol=4e-6)
                maximum=max(maximum,np.max(abs(forecast-ref)))
                np.testing.assert_allclose(np.asarray(out['aggregate_forecast_mw']),np.sum(forecast,axis=1),atol=2e-12,rtol=1e-12)
        print('MAX_REFERENCE_DIFFERENCE_MW',maximum,flush=True)

    def test_02_expected_models_all_horizons_time_alignment_and_schema(self):
        stamps,value=self.issue_data(1)
        r=self.engine.forecast(stamps,self.names,value)
        assert r['station_names']==self.names
        assert r['issue_timestamp']==stamps[-1].isoformat()
        for h,steps in HORIZONS.items():
            out=r['forecasts'][h]
            assert out['model']==('sarimax' if steps==4 else 'xgboost') and out['status']=='complete' and out['selection']=='primary'
            assert len(out['target_timestamps'])==steps and len(out['station_forecast_mw'])==steps
            expected=pd.date_range(stamps[-1]+pd.Timedelta(minutes=15),periods=steps,freq='15min')
            assert out['target_timestamps']==[x.isoformat() for x in expected]
            assert all(x['accepted_observations']>=168 for x in out['station_input_availability'])
            np.testing.assert_allclose(out['aggregate_forecast_mw'],np.asarray(out['station_forecast_mw']).sum(axis=1),rtol=1e-13,atol=1e-10)
        assert r['forecasts']['next_day']['station_forecast_mw']==r['forecasts']['next_week']['station_forecast_mw'][:96]
        json.dumps(r,allow_nan=False)

    def test_03_statistical_state_uses_post_endpoint_readings(self):
        stamps,values=self.issue_data(1)
        edited=values.copy()
        # Perturb one already accepted reading at issue, holding the fit and future timestamps fixed.
        edited[-1,0]+=5
        for family in ('sarimax','ets'):
            cfg=deepcopy(self.config)
            cfg['horizons']['next_hour'].update(primary=family,alternative=None)
            e=ForecastEngine(cfg)
            e.loaded=self.engine.loaded
            old=e.forecast(stamps,self.names,values,horizons=['next_hour'])['forecasts']['next_hour']['station_forecast_mw']
            new=e.forecast(stamps,self.names,edited,horizons=['next_hour'])['forecasts']['next_hour']['station_forecast_mw']
            assert np.max(np.abs(np.array(old)[:,0]-np.array(new)[:,0]))>1e-4
            np.testing.assert_array_equal(np.array(old)[:,1:],np.array(new)[:,1:])
            # A state-based request can start at the first tick after the endpoint.
            cut=stamps.get_loc(self.issues[0])+1
            suffix=e.forecast(stamps[cut:],self.names,values[cut:],horizons=['next_hour'])
            np.testing.assert_array_equal(suffix['forecasts']['next_hour']['station_forecast_mw'],old)

    def test_04_missing_readings_eligible_station_only_and_no_partial_total(self):
        stamps,values=self.issue_data(1)
        valid=np.ones(values.shape,dtype=bool)
        valid[-672:,0]=False
        r=self.engine.forecast(stamps,self.names,values,accepted=valid)
        for out in r['forecasts'].values():
            assert out['status']=='partial' and out['selection']=='primary'
            assert out['station_input_availability'][0]['accepted_observations']==0
            assert all(row[0] is None and row[1] is not None for row in out['station_forecast_mw'])
            assert not any(out['aggregate_forecast_valid'])
            assert all(v is None for v in out['aggregate_forecast_mw'])
        a,b=aggregate_mw(np.ones((2,31)))
        np.testing.assert_array_equal(a,[31,31])
        assert b.all()

    def test_05_verified_boundary_of_168_observations(self):
        stamps,values=self.issue_data(1)
        values=values.copy()
        values[-672:,0]=np.nan
        values[-168:,0]=19.
        r=self.engine.forecast(stamps,self.names,values,horizons=['next_hour','next_day'])
        for item in r['forecasts'].values():
            assert item['station_input_availability'][0]['accepted_observations']==168
            assert item['station_forecast_valid'][0][0]
        values[-168,0]=np.nan
        r=self.engine.forecast(stamps,self.names,values,horizons=['next_hour','next_day'])
        for item in r['forecasts'].values():
            assert item['station_input_availability'][0]['accepted_observations']==167
            assert not item['station_forecast_valid'][0][0]

    def test_06_labeled_fallback_requires_complete_alternative(self):
        cfg=deepcopy(self.config)
        cfg['disabled_models']=['sarimax','xgboost']
        e=ForecastEngine(cfg)
        e.loaded=self.engine.loaded
        stamps,values=self.issue_data(1)
        r=e.forecast(stamps,self.names,values)
        for h,family in zip(HORIZONS,['ets','random_forest','extra_trees']):
            out=r['forecasts'][h]
            assert out['selection']=='alternative' and out['primary_status']=='disabled_by_configuration' and out['model']==family
            ref=self.references[family][1,:HORIZONS[h]]
            np.testing.assert_allclose(out['station_forecast_mw'],ref,atol=4e-5,rtol=4e-6)
        bad=values.copy()
        bad[-672:,0]=np.nan
        r=e.forecast(stamps,self.names,bad)
        for out in r['forecasts'].values():
            assert out['selection']=='unavailable' and out['model'] is None and not any(out['aggregate_forecast_valid'])

    def test_07_input_contract_and_missing_state_replay(self):
        stamps,val=self.issue_data(1)
        with self.assertRaises(ForecastInputError):
            self.engine.forecast(stamps[:-1],self.names,val)
        with self.assertRaises(ForecastInputError):
            self.engine.forecast(stamps.delete(200),self.names,np.delete(val,200,axis=0))
        with self.assertRaises(ForecastInputError):
            self.engine.forecast(stamps,[*self.names[:-1],'new_station'],val)
        r=self.engine.forecast(stamps[-673:],self.names,val[-673:],horizons=['next_hour','next_day'])
        assert r['forecasts']['next_hour']['primary_status']=='missing_grid_since_saved_state'
        assert r['forecasts']['next_hour']['status']=='unavailable'
        assert r['forecasts']['next_day']['status']=='complete'
        r=self.engine.forecast(stamps[-672:],self.names,val[-672:],horizons=['next_day'])
        assert r['forecasts']['next_day']['primary_status']=='requires_673_grid_rows'

    def test_08_adapter_roundtrip_reversed_columns_and_archived_issue(self):
        adapter=ForecastAdapter()
        adapter.engine.loaded=self.engine.loaded
        stamps,val=self.issue_data(0)
        payload=dict(timestamps=[x.isoformat() for x in stamps],station_names=self.names[::-1],
                     demand_mw=np.where(np.isfinite(val[:,::-1]),val[:,::-1],None).tolist(),horizons=['next_day'])
        out=adapter.forecast_payload(json.loads(json.dumps(payload,allow_nan=False)))
        exp=adapter.forecast_csv(ROOT/'demo/historical_inputs.csv',issue=str(self.issues[0]),horizons=['next_day'])
        assert out==exp
        np.testing.assert_allclose(out['forecasts']['next_day']['station_forecast_mw'],self.references['xgboost'][0,:96],atol=4e-5,rtol=4e-6)

    def test_09_registry_hashes_reject_tampering(self):
        assert ForecastEngine().registry['station_count']==31
        fitted=ROOT/'models/sarimax/s00.state.json'
        before=fitted.read_bytes()
        try:
            fitted.write_bytes(before+b' ')
            with self.assertRaises(ArtifactIntegrityError):
                ForecastEngine()
        finally:
            fitted.write_bytes(before)

if __name__=='__main__':
    unittest.main(verbosity=2)

