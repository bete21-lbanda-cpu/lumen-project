"""Load the fitted models and forecast from an aligned history array or CSV."""
import csv
import json
from pathlib import Path
import argparse

import numpy as np
import pandas as pd

from .experiment import Features, H, ROOT, digest
from .runner import EXT, load_model, predict

def forecast(history_mw, timestamps, station_names, family, model_root=ROOT/'models', device='cpu'):
    """Return a (672, 31) forecast and future timestamps. NaN means insufficient history."""
    if family not in EXT:
        raise ValueError(f'Unknown model {family}')
    folder=Path(model_root)/family
    info=json.loads((folder/'metadata.json').read_text(encoding='utf-8'))
    dates=pd.DatetimeIndex(pd.to_datetime(timestamps,format='mixed',errors='raise'))
    raw=np.asarray(history_mw,dtype='float64')
    if dates.tz is not None or dates.isna().any() or len(dates)<H+1:
        raise ValueError('Provide at least 673 timezone-naive quarter-hour timestamps')
    if not (np.all(dates[1:]-dates[:-1]==pd.Timedelta(minutes=15))
            and dates[0].minute%15==0 and dates[0]==dates[0].floor('min')):
        raise ValueError('Provide a unique, ordered and complete 15-minute timestamp grid')
    required=info['station_names']
    supplied=list(station_names)
    if len(supplied)!=31 or set(supplied)!=set(required) or raw.shape!=(len(dates),31):
        raise ValueError('History must contain exactly the fitted model’s 31 named stations')
    raw=raw[-(H+1):,[supplied.index(name) for name in required]]
    if np.isinf(raw).any():
        raise ValueError('Infinite demand is invalid. Use NaN for missing readings')
    dates=dates[-(H+1):]
    features=Features(raw,dates,info['scale_mw'])
    path=folder/('model.'+EXT[family])
    if digest(path)!=info['model_sha256']:
        raise ValueError('Model file does not match the saved checksum')
    model=load_model(path,family,info['config'],device)
    pred=predict(model,family,features,np.array([len(dates)-1]),list(range(31)),info['config'],device)[0]
    future=pd.date_range(dates[-1]+pd.Timedelta(minutes=15),periods=H,freq='15min')
    return pd.DataFrame(pred,index=future,columns=required).rename_axis('target_timestamp')

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',choices=EXT,required=True)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    with args.input.open(encoding='utf-8-sig',newline='') as handle:
        columns=next(csv.reader(handle))
    if len(columns)!=len(set(columns)) or 'timestamp' not in columns:
        raise ValueError('CSV needs unique headers and a timestamp column')
    frame=pd.read_csv(args.input)
    stamps=frame.pop('timestamp')
    values=frame.apply(pd.to_numeric,errors='raise').to_numpy(dtype='float64')
    forecast(values,stamps,frame.columns,args.model).to_csv(args.output,mode='x')

if __name__=='__main__':
    main()

