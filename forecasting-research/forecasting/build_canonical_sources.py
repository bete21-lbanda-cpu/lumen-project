"""Rebuild development observations by verified station identity from public source files."""
from pathlib import Path
import urllib.request,zipfile,io,json,hashlib
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parent
SOURCES={2020:"https://aopt-p-001.sitecorecontenthub.cloud/api/public/content/2a6b87532b374536a44014dbecf9de6c?v=98aa91db",
2021:"https://aopt-p-001.sitecorecontenthub.cloud/api/public/content/b1fe7184369f47b3990bde307eec3f43?v=5c8cf6fd",
2022:"https://aopt-p-001.sitecorecontenthub.cloud/api/public/content/86983a6892b549b197b6e00120a2f633?v=bf777730",
2023:"https://aopt-p-001.sitecorecontenthub.cloud/api/public/content/92332a2ffc244b04a446f197b23be07e?v=3516e8fa",
2024:"https://aopt-p-001.sitecorecontenthub.cloud/api/public/content/7f1264d4b4824a78866c772de7f46c9c?v=44c7aa55"}
IDENTITIES={"Sefton 132_11kV":"Strathfield South 132_11kV","Surry Hills 33_11kV":"Waverley 132_11kV"}

def download(year):
    folder=ROOT/"source_reference";folder.mkdir(exist_ok=True)
    target=folder/("Ausgrid_FY"+str(year)+"_original.zip")
    if not target.exists():
        request=urllib.request.Request(SOURCES[year],headers={"User-Agent":"LoadForecastingResearch/1.0"})
        with urllib.request.urlopen(request,timeout=50) as response,target.with_suffix(".part").open("wb") as stream:
            count=0
            while True:
                block=response.read(1024*1024)
                if not block:break
                count+=len(block)
                if count>100*1024*1024:raise ValueError("Unexpected archive size")
                stream.write(block)
        target.with_suffix(".part").rename(target)
    with zipfile.ZipFile(target) as z:assert z.testzip() is None
    print("Source archive ready: FY"+str(year),flush=True)
    return target

def collapse_duplicates(times,values):
    series=pd.Series(values,index=times)
    if not series.index.has_duplicates:return series,0
    conflicts=0;result={}
    for t,group in series.groupby(level=0,sort=False):
        valid=group[np.isfinite(group)].to_numpy()
        if len(valid) and not np.allclose(valid,valid[0],rtol=0,atol=1e-8):result[t]=np.nan;conflicts+=1
        else:result[t]=float(valid[0]) if len(valid) else np.nan
    return pd.Series(result),conflicts

def main():
    with ThreadPoolExecutor(max_workers=3) as pool:paths=dict(zip(SOURCES,pool.map(download,SOURCES)))
    original=ROOT/"pilot_validation_v1"/"prepared_data_cache.npz"
    with np.load(original,allow_pickle=False) as z:
        old=z["demand_mw"];ticks=z["timestamp_ticks"];old_names=z["stations"].tolist()
    dates=pd.DatetimeIndex(pd.to_datetime(ticks*900,unit="s",origin="1899-12-30"))
    stop=int(np.searchsorted(dates.values,np.datetime64("2024-05-01")))
    old=old[:stop];ticks=ticks[:stop];dates=dates[:stop]
    names=[IDENTITIES.get(n,n) for n in old_names]
    rebuilt=np.full(old.shape,np.nan,dtype=float);blocked=np.zeros(old.shape,dtype=bool)
    rows=[];archives=[]
    for year,path in paths.items():
        archives.append({"fiscal_year":year,"url":SOURCES[year],"filename":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest()})
        with zipfile.ZipFile(path) as archive:
            entries=archive.namelist()
            for j,station in enumerate(names):
                entry=[n for n in entries if n.split("/")[-1]==station+" FY"+str(year)+".csv"]
                if len(entry)!=1:raise ValueError((year,station,"missing or ambiguous source entry",entry))
                frame=pd.read_csv(io.BytesIO(archive.read(entry[0])))
                labels={str(v).strip() for v in frame["Zone Substation"].dropna().unique()}
                if labels!={station}:raise ValueError((year,station,labels))
                unit_column=next(c for c in frame.columns if c.strip().lower()=="unit")
                units={str(v).strip().upper() for v in frame[unit_column].dropna().unique()}
                if units!={"MW"}:raise ValueError((year,station,units))
                date_text=frame["Date"].astype(str).str.strip()
                date_format="%d/%m/%Y" if "/" in date_text.iloc[0] else "%d%b%Y"
                days=pd.to_datetime(date_text,format=date_format)
                minutes=[int(str(c).split(":")[0])*60+int(str(c).split(":")[1]) for c in frame.columns[4:100]]
                # FY2024 labels the final, end-of-day interval 00:00 rather than 24:00.
                if minutes[-1]==0 and minutes[:-1]==list(range(15,1440,15)):minutes[-1]=1440
                assert minutes==list(range(15,1441,15)),(year,station,"unexpected interval columns")
                times=pd.DatetimeIndex((days.to_numpy()[:,None]+np.arange(1,97)[None,:]*np.timedelta64(15,"m")).ravel())
                values=frame.iloc[:,4:100].apply(pd.to_numeric,errors="coerce").to_numpy(dtype=float).ravel()
                assert len(values)==len(times)
                series,duplicates=collapse_duplicates(times,values)
                positions=dates.get_indexer(series.index);inside=positions>=0
                positions=positions[inside];values=series.to_numpy(dtype=float)[inside]
                previous=rebuilt[positions,j]
                conflict=np.isfinite(previous)&np.isfinite(values)&~np.isclose(previous,values,rtol=0,atol=1e-8)
                updated=np.where(np.isfinite(previous),previous,values)
                blocked[positions[conflict],j]=True;updated[blocked[positions,j]]=np.nan
                rebuilt[positions,j]=updated
                provided=old[positions,j];both=np.isfinite(values)&np.isfinite(provided)
                rows.append({"fiscal_year":year,"station":station,"original_workbook_label":old_names[j],"source_entry":entry[0],
                    "source_days":len(frame),"source_readings_in_development_grid":len(values),"observed_source_readings":int(np.isfinite(values).sum()),
                    "observed_values_equal_to_workbook":int(np.isclose(values[both],provided[both],rtol=0,atol=1e-8).sum()),"compared_values":int(both.sum()),
                    "workbook_missing_source_observed":int((~np.isfinite(provided)&np.isfinite(values)).sum()),
                    "source_missing_workbook_observed":int((np.isfinite(provided)&~np.isfinite(values)).sum()),
                    "duplicate_source_conflicts":duplicates,"overlap_conflicts":int(conflict.sum())})
        print("Aligned FY"+str(year)+" by station name, voltage and timestamp",flush=True)
    folder=ROOT/"canonical_data_v3";folder.mkdir(exist_ok=True)
    cache=folder/"prepared_data_cache.npz"
    metadata={"publisher":"Ausgrid","source_page":"https://www.ausgrid.com.au/about-us/about-ausgrid/research-data-sets/distribution-zone-substation-data",
        "archives":archives,"identity_choice_authorized_by_user":IDENTITIES,"scope":"Development only before 2024-05-01; FY2025 not downloaded or scored",
        "time_convention":"Publisher local date and ordered quarter-hour columns retained; final FY2024 00:00 column is end-of-day (24:00), consistent with FY2020-FY2023. AEST/AEDT conversion not applied",
        "missing_rule":"No source observations imputed; absent source values remain NaN","duplicate_rule":"Identical duplicates consolidated; conflicting values quarantined as NaN"}
    np.savez_compressed(cache,demand_mw=rebuilt,timestamp_ticks=ticks,stations=np.array(names),source_metadata_json=np.array(json.dumps(metadata)))
    station_rows=[]
    for j,name in enumerate(names):
        observed=np.flatnonzero(np.isfinite(rebuilt[:,j]))
        row={"station":name,"original_workbook_label":old_names[j],"observed_readings":len(observed),"missing_percent":float(100*np.mean(~np.isfinite(rebuilt[:,j]))),
            "first_observed":str(dates[observed[0]]) if len(observed) else None,"last_observed":str(dates[observed[-1]]) if len(observed) else None}
        for cutoff in ["2021-11-01","2022-05-01","2022-11-01","2023-05-01","2023-11-01"]:
            end=int(np.searchsorted(dates.values,np.datetime64(cutoff)))
            row["observed_before_"+cutoff]=int(np.isfinite(rebuilt[:end,j]).sum())
        station_rows.append(row)
    common=np.isfinite(old)&np.isfinite(rebuilt)
    report={**metadata,"cache_sha256":hashlib.sha256(cache.read_bytes()).hexdigest(),"original_cache_sha256":hashlib.sha256(original.read_bytes()).hexdigest(),
        "station_count":len(names),"timestamp_count":len(dates),"first_timestamp":str(dates[0]),"last_timestamp":str(dates[-1]),
        "source_observed_percent":float(100*np.mean(np.isfinite(rebuilt))),"changed_observed_cells":int((common&~np.isclose(old,rebuilt,rtol=0,atol=1e-8)).sum()),
        "previously_missing_now_source_observed":int((~np.isfinite(old)&np.isfinite(rebuilt)).sum()),
        "previously_observed_now_source_missing":int((np.isfinite(old)&~np.isfinite(rebuilt)).sum()),
        "original_workbook_modified":False,"station_summary":station_rows,"station_year_comparisons":rows}
    (folder/"source_rebuild_audit.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    pd.DataFrame(station_rows).to_csv(folder/"station_availability.csv",index=False)
    pd.DataFrame(rows).to_csv(folder/"station_year_comparison.csv",index=False)
    print(json.dumps({k:report[k] for k in ["station_count","timestamp_count","source_observed_percent","changed_observed_cells","previously_missing_now_source_observed","previously_observed_now_source_missing"]},indent=2),flush=True)
    print(json.dumps(station_rows[-2:],indent=2),flush=True)

if __name__=="__main__":main()
