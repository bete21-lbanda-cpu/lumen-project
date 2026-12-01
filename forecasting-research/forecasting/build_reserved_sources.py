"""Rebuild the reserved year by identity and labelled timestamp, never column position."""
from pathlib import Path
import io,json,hashlib,zipfile
import numpy as np
import pandas as pd
from final_refit_core import ROOT,RUN as FIT_RUN,SOURCE_CACHE,REGISTRY,source_fingerprint
from build_canonical_sources import collapse_duplicates
OUT=ROOT/'reserved_fy2025_v1';ARCHIVE=ROOT/'source_reference/Ausgrid_FY2025_original.zip'
URL='https://aopt-p-001.sitecorecontenthub.cloud/api/public/content/29c98233621942208facba5b3c9c42fa?v=2c8eed5e'
PAGE='https://www.ausgrid.com.au/about-us/about-ausgrid/research-data-sets/distribution-zone-substation-data'

def labelled_series(payload,station,year):
    frame=pd.read_csv(io.BytesIO(payload))
    assert {str(x).strip() for x in frame['Zone Substation'].dropna().unique()}=={station}
    unit=next(c for c in frame.columns if c.strip().lower()=='unit')
    assert {str(x).strip().upper() for x in frame[unit].dropna().unique()}=={'MW'}
    assert set(pd.to_numeric(frame.iloc[:,0]).unique())=={year}
    text=frame['Date'].astype(str).str.strip()
    fmt='%Y-%m-%d' if '-' in text.iloc[0] else ('%d/%m/%Y' if '/' in text.iloc[0] else '%d%b%Y')
    days=pd.to_datetime(text,format=fmt)
    columns=list(frame.columns[4:]);assert len(columns)==96
    minutes=np.array([int(str(c).split(':')[0])*60+int(str(c).split(':')[1]) for c in columns])
    if minutes[-1]==0 and set(minutes[:-1])==set(range(15,1440,15)):minutes[-1]=1440
    assert set(minutes)==set(range(15,1441,15)),(station,'Invalid time labels')
    timestamps=pd.DatetimeIndex((days.to_numpy()[:,None]+minutes[None,:]*np.timedelta64(1,'m')).ravel())
    values=frame[columns].apply(pd.to_numeric,errors='coerce').to_numpy(dtype=float).ravel()
    series,conflicts=collapse_duplicates(timestamps,values)
    return series,dict(source_days=len(frame),source_first_timestamp=str(series.index.min()),source_last_timestamp=str(series.index.max()),
        time_columns_reordered=bool(np.any(np.diff(minutes)!=15)),duplicate_conflicts=conflicts)

def main():
    OUT.mkdir(exist_ok=True)
    with np.load(SOURCE_CACHE) as z:names=z['stations'].tolist()
    dates=pd.date_range('2024-05-01','2025-05-01',freq='15min',inclusive='left');raw=np.full((len(dates),len(names)),np.nan)
    rows=[];checks=[]
    with zipfile.ZipFile(ARCHIVE) as archive,zipfile.ZipFile(ROOT/'source_reference/Ausgrid_FY2024_original.zip') as prior:
        for j,name in enumerate(names):
            entries=[s for s in archive.namelist() if s.split('/')[-1]==name+' FY25.csv'];assert len(entries)==1,(name,entries)
            payload=archive.read(entries[0]);series,detail=labelled_series(payload,name,2025)
            raw[:,j]=series.reindex(dates).to_numpy()
            old_entries=[s for s in prior.namelist() if s.split('/')[-1]==name+' FY2024.csv'];assert len(old_entries)==1
            old_series,unused=labelled_series(prior.read(old_entries[0]),name,2024)
            # The midnight reading is the end of 30 April in the previous archive.
            boundary=old_series.reindex(dates[:1]).iloc[0]
            if not np.isfinite(raw[0,j]):raw[0,j]=boundary
            elif np.isfinite(boundary):assert np.isclose(raw[0,j],boundary,rtol=0,atol=1e-8)
            frame=pd.read_csv(io.BytesIO(payload));columns=frame.columns[4:]
            # Independent cell checks use named columns, including scrambled on-the-hour labels.
            for row in np.unique(np.linspace(0,len(frame)-1,12,dtype=int)):
                day=pd.Timestamp(frame.iloc[row]['Date'])
                for column in ['01:00','01:15','12:00','23:00','24:00']:
                    hh,mm=map(int,column.split(':'));stamp=day+pd.Timedelta(minutes=60*hh+mm)
                    if stamp not in dates:continue
                    expected=pd.to_numeric(pd.Series([frame.iloc[row][column]]),errors='coerce').iloc[0];actual=raw[dates.get_loc(stamp),j]
                    assert (np.isnan(expected) and np.isnan(actual)) or np.isclose(expected,actual,rtol=0,atol=1e-8)
                    checks.append(dict(station=name,timestamp=str(stamp),column=column,source_row=int(row),matched=True))
            rows.append(dict(station=name,source_entry=entries[0],entry_sha256=hashlib.sha256(payload).hexdigest(),**detail,
                midnight_boundary_from_FY2024=bool(np.isfinite(boundary)),missing_percent=float(100*np.mean(~np.isfinite(raw[:,j])))))
    ticks=((dates-pd.Timestamp('1899-12-30')).total_seconds()/900).to_numpy(dtype=np.int64)
    np.savez_compressed(OUT/'observations.npz',demand_mw=raw,timestamp_ticks=ticks,station_names=np.array(names))
    pd.DataFrame(rows).to_csv(OUT/'source_station_audit.csv',index=False);pd.DataFrame(checks).to_csv(OUT/'source_cell_checks.csv',index=False)
    report=dict(status='passed',station_count=len(names),timestamp_count=len(dates),first_timestamp=str(dates[0]),last_timestamp=str(dates[-1]),
        archive_url=URL,publisher_page=PAGE,archive_sha256=hashlib.sha256(ARCHIVE.read_bytes()).hexdigest(),
        boundary_archive_sha256=hashlib.sha256((ROOT/'source_reference/Ausgrid_FY2024_original.zip').read_bytes()).hexdigest(),
        observations_sha256=hashlib.sha256((OUT/'observations.npz').read_bytes()).hexdigest(),independent_source_cell_checks=len(checks),
        stations_with_reordered_time_columns=sum(x['time_columns_reordered'] for x in rows),source_missing_percent=float(100*np.mean(~np.isfinite(raw))),
        real_negative_readings=int(np.sum(raw<0)),real_zero_readings=int(np.sum(raw==0)),source_observations_imputed=False,
        time_convention='Publisher local dates and labelled quarter-hours; no UTC/DST conversion; 24:00 means next-day midnight',
        development_source_fingerprint=source_fingerprint(),source_modified=False)
    (OUT/'source_verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':main()
