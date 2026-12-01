"""Bottom-up totals on a fixed station roster."""
import numpy as np

def aggregate_mw(predictions,station_count=31):
    values=np.asarray(predictions,dtype=float)
    if values.ndim!=2 or values.shape[1]!=station_count:
        raise ValueError('A bottom-up total requires one column for every fitted station')
    valid=np.isfinite(values).all(axis=1)
    totals=np.full(len(values),np.nan)
    totals[valid]=values[valid].sum(axis=1,dtype=float)
    return totals,valid

