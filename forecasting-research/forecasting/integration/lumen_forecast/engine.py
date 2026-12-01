"""Loads fixed model artifacts and produces matched station and aggregate results."""
from __future__ import annotations
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from threading import RLock
import csv
import hashlib
import json
import os
import tempfile

for _name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ.setdefault(_name,'1')
os.environ.setdefault('NUMBA_CACHE_DIR',str(Path(tempfile.gettempdir())/'lumen_inference_numba'))
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from .aggregation import aggregate_mw

ROOT=Path(__file__).resolve().parent.parent
HORIZONS={'next_hour':4,'next_day':96,'next_week':672}
FAMILIES={'sarimax','ets','xgboost','random_forest','extra_trees'}
QUARTER=pd.Timedelta(minutes=15)
WINDOW=672
MIN_OBS=168

class ForecastInputError(ValueError):
    """The request is malformed or its grid contract is broken."""

class ArtifactIntegrityError(RuntimeError):
    """The trusted artifact cannot be loaded or does not match its checksum."""

def _read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def _digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def _nullable(values):
    return np.where(np.isfinite(values),values,None).tolist()

@dataclass
class Candidate:
    family: str
    forecasts: np.ndarray
    accepted_count: np.ndarray
    eligible: np.ndarray
    reason: str
    source: str

class ForecastEngine:
    def __init__(self,config=None,root=ROOT):
        self.root=Path(root).resolve()
        self.registry=_read(self.root/'model_registry.json')
        self.config=deepcopy(config if isinstance(config,dict) else _read(Path(config) if config else self.root/'forecast_config.json'))
        self.stations=tuple(self.registry['station_names'])
        if len(self.stations)!=31 or len(set(self.stations))!=31 or set(self.registry['families'])!=FAMILIES:
            raise ArtifactIntegrityError('Registry must contain the five approved families and exactly 31 fitted stations')
        if self.registry['gate']!={'window_quarters':WINDOW,'minimum_observed':MIN_OBS}:
            raise ArtifactIntegrityError('Unexpected fitted eligibility gate')
        self._validate_config()
        self._lock=RLock()
        self.loaded={}
        for family,entry in self.registry['families'].items():
            if entry['kind']=='global_tree':
                self._checked(entry['estimator'])
                self._checked(entry['metadata'])
            elif entry['kind']=='station_state':
                if [p['station'] for p in entry['stations']]!=list(self.stations):
                    raise ArtifactIntegrityError('Fitted statistical models have an incompatible station order')
                for pair in entry['stations']:
                    self._checked(pair['parameters'])
                    self._checked(pair['endpoint_state'])
            else:
                raise ArtifactIntegrityError('Unknown registry artifact type')

    def _validate_config(self):
        c=self.config
        if c.get('schema_version')!='1.0' or c.get('cadence_minutes')!=15 or type(c.get('allow_fallback')) is not bool:
            raise ForecastInputError('Expected config schema 1.0, 15-minute cadence, and boolean allow_fallback')
        disabled=c.get('disabled_models',[])
        if not isinstance(disabled,list) or any(not isinstance(m,str) or m not in FAMILIES for m in disabled):
            raise ForecastInputError('disabled_models must list included families')
        stages=c.get('horizons',{})
        if set(stages)!=set(HORIZONS):
            raise ForecastInputError('Config must declare exactly the three known horizons')
        for h,n in HORIZONS.items():
            stage=stages[h]
            if stage.get('steps')!=n or stage.get('primary') not in FAMILIES:
                raise ForecastInputError(f'Invalid steps or primary for {h}')
            alternate=stage.get('alternative')
            if alternate is not None and (alternate not in FAMILIES or alternate==stage['primary']):
                raise ForecastInputError(f'Invalid alternative for {h}')

    def _checked(self,record):
        path=(self.root/record['path']).resolve()
        if not path.is_relative_to(self.root) or not path.is_file():
            raise ArtifactIntegrityError(f"Missing or external artifact {record['path']}")
        if path.stat().st_size!=record['size_bytes'] or _digest(path)!=record['sha256']:
            raise ArtifactIntegrityError(f"Model artifact checksum mismatch: {record['path']}")
        return path

    def load_family(self,family):
        # Recheck immediately before deserialization. Load only from a trusted package.
        with self._lock:
            if family in self.loaded:
                return self.loaded[family]
            e=self.registry['families'][family]
            if e['kind']=='global_tree':
                from .vendor.ai.runner import load_model
                from .vendor.ai.experiment import TREE_FEATURES
                info=_read(self._checked(e['metadata']))
                if (info['station_names']!=list(self.stations) or info['features']!=e['feature_names'] or
                    info['features']!=TREE_FEATURES or info['model_sha256']!=e['estimator']['sha256']):
                    raise ArtifactIntegrityError(f'{family} fitted feature or station schema differs')
                model=load_model(self._checked(e['estimator']),family,info['config'],'cpu')
                model.set_params(n_jobs=1)
                result=(model,info)
            else:
                result=[]
                for pair in e['stations']:
                    info=_read(self._checked(pair['parameters']))
                    state=_read(self._checked(pair['endpoint_state']))
                    if (info['station']!=pair['station'] or state['station']!=pair['station'] or
                        info['family']!=family or state['family']!=family or
                        state['issue']!=self.registry['fitted_through'] or len(state['recent_observed'])!=WINDOW):
                        raise ArtifactIntegrityError(f'{family} station state metadata differs')
                    result.append((info,state))
            self.loaded[family]=result
            return result

    def _history(self,timestamps,station_names,demand_mw,accepted):
        try:
            dates=pd.DatetimeIndex(pd.to_datetime(timestamps,format='mixed',errors='raise'))
            names=list(station_names)
            values=np.asarray(demand_mw,dtype=float)
        except (ValueError,TypeError) as exc:
            raise ForecastInputError(f'Invalid history: {exc}') from exc
        if dates.tz is not None or not len(dates) or dates.hasnans:
            raise ForecastInputError('Supply nonempty, timezone-naive source clock timestamps')
        if dates[0]!=dates[0].floor('15min') or not np.all(dates[1:]-dates[:-1]==QUARTER):
            raise ForecastInputError('Grid must be unique, ordered and continuous at 15 minutes. Represent missing readings as null.')
        if len(names)!=31 or set(names)!=set(self.stations) or values.shape!=(len(dates),31):
            raise ForecastInputError('Provide the exact fitted 31 station columns, with one value or null per cell')
        if np.isinf(values).any():
            raise ForecastInputError('Infinite demand values are invalid')
        if accepted is not None:
            flag=np.asarray(accepted)
            if flag.shape!=values.shape or flag.dtype.kind!='b':
                raise ForecastInputError('accepted must be a boolean grid matching demand_mw')
            values=np.where(flag,values,np.nan)
        return dates,values[:,[names.index(m) for m in self.stations]]

    def _candidate(self,family,dates,values):
        arr=np.full((WINDOW,len(self.stations)),np.nan)
        count=np.isfinite(values[-WINDOW:]).sum(axis=0)
        empty=np.zeros(len(self.stations),dtype=bool)
        if family in self.config.get('disabled_models',[]):
            return Candidate(family,arr,count,empty,'disabled_by_configuration','supplied_history')
        e=self.registry['families'][family]
        if e['kind']=='global_tree':
            if len(dates)<WINDOW+1:
                return Candidate(family,arr,count,empty,'requires_673_grid_rows','supplied_history')
            from .vendor.ai.experiment import Features
            from .vendor.ai.runner import predict
            model,info=self.load_family(family)
            f=Features(values[-WINDOW-1:],dates[-WINDOW-1:],info['scale_mw'])
            eligible=count>=MIN_OBS
            if not np.array_equal(eligible,f.eligible[-1]):
                raise ArtifactIntegrityError('Engine eligibility disagrees with verified feature pipeline')
            if eligible.any():
                arr=predict(model,family,f,np.array([WINDOW]),list(range(31)),info['config'],'cpu')[0].astype(float)
            if not np.isfinite(arr[:,eligible]).all() or np.isfinite(arr[:,~eligible]).any():
                raise RuntimeError('Tree outputs disagree with input eligibility')
            reason='ok' if eligible.all() else 'insufficient_recent_station_observations'
            return Candidate(family,arr,count,eligible,reason,'supplied_history')

        endpoint=pd.Timestamp(self.registry['fitted_through'])
        issue=dates[-1]
        if issue<endpoint:
            return Candidate(family,arr,count,empty,'issue_precedes_saved_state','supplied_history')
        start=int(dates.searchsorted(endpoint+QUARTER))
        if issue>endpoint and (start==len(dates) or dates[start]!=endpoint+QUARTER):
            return Candidate(family,arr,count,empty,'missing_grid_since_saved_state','supplied_history')
        from .vendor.statistical.inference import forecast
        states=self.load_family(family)
        post,post_dates=values[start:],dates[start:]
        expected=pd.date_range(issue+QUARTER,periods=WINDOW,freq='15min')
        for j,(info,state) in enumerate(states):
            accepted=np.r_[state['recent_observed'],np.isfinite(post[:,j])]
            count[j]=accepted[-WINDOW:].sum()
            if count[j]>=MIN_OBS:
                pred=forecast(info,state,post[:,j],post_dates)
                if not pred.index.equals(expected) or not np.isfinite(pred.to_numpy()).all():
                    raise RuntimeError(f'Invalid statistical forecast for {self.stations[j]}')
                arr[:,j]=pred.to_numpy()
        eligible=count>=MIN_OBS
        reason='ok' if eligible.all() else 'insufficient_recent_station_observations'
        return Candidate(family,arr,count,eligible,reason,'saved_state_and_post_state_history')

    def forecast(self,timestamps,station_names,demand_mw,*,accepted=None,horizons=tuple(HORIZONS)):
        dates,values=self._history(timestamps,station_names,demand_mw,accepted)
        names=tuple(horizons)
        if not names or len(names)!=len(set(names)) or any(h not in HORIZONS for h in names):
            raise ForecastInputError('Request a nonempty set of known horizon names')
        issue=dates[-1]
        cache={}
        results={}
        def get(family):
            if family not in cache:
                cache[family]=self._candidate(family,dates,values)
            return cache[family]
        with self._lock,threadpool_limits(limits=1):
            for h in names:
                setting=self.config['horizons'][h]
                hlen=HORIZONS[h]
                primary=get(setting['primary'])
                use=primary
                alternative=None
                if not np.isfinite(primary.forecasts[:hlen]).all() and self.config['allow_fallback'] and setting.get('alternative'):
                    alternative=get(setting['alternative'])
                    if np.isfinite(alternative.forecasts[:hlen]).all():
                        use=alternative
                p=use.forecasts[:hlen]
                total,valid=aggregate_mw(p)
                station_valid=np.isfinite(p)
                selected=use.family if station_valid.any() else None
                mode='alternative' if use is not primary else ('primary' if selected else 'unavailable')
                times=pd.date_range(issue+QUARTER,periods=hlen,freq='15min')
                input_info=[dict(station=s,accepted_observations=int(count),window_intervals=WINDOW,
                                 eligible_for_selected_candidate=bool(eligible))
                            for s,count,eligible in zip(self.stations,use.accepted_count,use.eligible)]
                results[h]=dict(steps=hlen,issue_timestamp=issue.isoformat(),target_timestamps=[t.isoformat() for t in times],
                    lead_quarter_hours=list(range(1,hlen+1)),model=selected,selection=mode,unit='MW',
                    primary_model=primary.family,primary_status=primary.reason,alternative_model=setting.get('alternative'),
                    alternative_status=alternative.reason if alternative else 'not_attempted',status='complete' if valid.all() else ('partial' if station_valid.any() else 'unavailable'),
                    availability_source=use.source,station_input_availability=input_info,station_forecast_mw=_nullable(p),
                    station_forecast_valid=station_valid.tolist(),aggregate_forecast_mw=_nullable(total),aggregate_forecast_valid=valid.tolist())
        return dict(schema_version='1.0',issue_timestamp=issue.isoformat(),cadence_minutes=15,timestamp_convention='timezone-naive source wall clock',
                    unit='MW',station_names=list(self.stations),aggregate_scope='combined demand of the 31 fitted Ausgrid substations',
                    matrix_axes=['target_timestamp','station_names'],forecasts=results)

    def from_csv(self,path,*,issue=None,horizons=tuple(HORIZONS)):
        with Path(path).open(encoding='utf-8-sig',newline='') as handle:
            columns=next(csv.reader(handle),[])
        if not columns or columns.count('timestamp')!=1 or len(columns)!=len(set(columns)):
            raise ForecastInputError('CSV must contain a unique timestamp header and one field per fitted station')
        raw=pd.read_csv(path,float_precision='round_trip')
        if issue is not None:
            try:
                target=pd.Timestamp(issue)
                dates=pd.DatetimeIndex(pd.to_datetime(raw.timestamp,format='mixed',errors='raise'))
                if dates.tz is not None or target.tz is not None or (dates==target).sum()!=1:
                    raise ValueError('An exact source clock issue must occur once in the history')
                # Slice an ordered prefix. The public grid check rejects malformed selected histories.
                raw=raw.iloc[:int(np.flatnonzero(dates==target)[0])+1]
            except (ValueError,TypeError) as exc:
                raise ForecastInputError(f'Invalid archived issue: {exc}') from exc
        dates=raw.pop('timestamp')
        return self.forecast(dates,raw.columns,raw.to_numpy(),horizons=horizons)

