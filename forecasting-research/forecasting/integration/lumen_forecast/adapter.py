"""Framework-neutral adapter for an existing dashboard backend."""
from .engine import ForecastEngine,ForecastInputError,HORIZONS

class ForecastAdapter:
    def __init__(self,config=None):
        self.engine=ForecastEngine(config=config)

    def forecast_payload(self,payload):
        if not isinstance(payload,dict):
            raise ForecastInputError('Expected a JSON object')
        required={'timestamps','station_names','demand_mw'}
        if not required<=payload.keys():
            raise ForecastInputError('timestamps, station_names and demand_mw are required')
        unexpected=set(payload)-required-{'accepted','horizons'}
        if unexpected:
            raise ForecastInputError(f'Unexpected request fields: {sorted(unexpected)}')
        if any(not isinstance(payload[k],list) for k in required):
            raise ForecastInputError('History fields must be JSON arrays')
        horizons=payload.get('horizons',list(HORIZONS))
        if not isinstance(horizons,list) or any(not isinstance(h,str) for h in horizons):
            raise ForecastInputError('horizons must be a list of names')
        return self.engine.forecast(payload['timestamps'],payload['station_names'],payload['demand_mw'],
                                    accepted=payload.get('accepted'),horizons=horizons)

    def forecast_csv(self,path,*,issue=None,horizons=tuple(HORIZONS)):
        return self.engine.from_csv(path,issue=issue,horizons=horizons)

