"""Conservative development-only eligibility; source values remain unchanged."""
from pathlib import Path
import json,hashlib
import numpy as np
import pandas as pd
from data_pipeline import ForecastData,ROOT,HORIZONS,FAMILIES

POLICY={"version":"quality_v3","max_forward_fill_steps":4,"minimum_history_steps":672,"ETS_minimum_training_steps":1344,
 "ETS_maximum_history_steps":5376,"repeat_minimum_steps":96,"repeat_lags":[96,672],
 "repeat_absolute_demand_threshold_mw":0.01,"repeat_status":"Present in publisher archive; measurement or estimation status not confirmed",
 "repeat_treatment":"Quarantine long exact-repeat blocks for a conservative sensitivity comparison; not classified as erroneous",
 "target_rule":"Entire requested future curve must contain original observed, non-quarantined readings",
 "final_test_start":"2024-05-01","final_test_scored":False}
SOURCE_CACHE=ROOT/"canonical_data_v3"/"prepared_data_cache.npz"
REGISTRY=ROOT/"quality_policy_v3"/"quality_registry.npz"

def runs(mask):
    edge=np.diff(np.r_[False,mask,False].astype(np.int8))
    return list(zip(np.flatnonzero(edge==1),np.flatnonzero(edge==-1)))

def repeat_quarantine(raw,min_steps=96,lags=(96,672)):
    result=np.zeros(raw.shape,dtype=bool)
    for lag in lags:
        a,b=raw[lag:],raw[:-lag]
        exact=np.isfinite(a)&np.isfinite(b)&(np.abs(a)>.01)&(np.abs(b)>.01)&(a==b)
        for station in range(raw.shape[1]):
            for start,end in runs(exact[:,station]):
                if end-start>=min_steps:result[lag+start:lag+end,station]=True
    return result

def past_only_fill(raw,quarantine=None,limit=4):
    result=pd.DataFrame(raw).ffill(limit=limit).to_numpy(copy=True)
    if quarantine is not None:result[quarantine]=np.nan
    return result

def bad_prefix(array):
    return np.vstack([np.zeros((1,array.shape[1]),dtype=np.int32),np.cumsum(~np.isfinite(array),axis=0,dtype=np.int32)])

def eligible_pairs(raw,filled,station,origin,H,lookback=672):
    s=np.asarray(station,dtype=int);o=np.asarray(origin,dtype=int)
    ok=(o>=lookback-1)&(o+H<len(raw))
    valid=np.flatnonzero(ok)
    result=np.zeros(o.shape,dtype=bool)
    if len(valid):
        ss=s[valid];oo=o[valid];history=bad_prefix(filled);target=bad_prefix(raw)
        result[valid]=(history[oo+1,ss]-history[oo+1-lookback,ss]==0)&np.isfinite(raw[oo,ss])&(target[oo+H+1,ss]-target[oo+1,ss]==0)
    return result

def prepare_registry():
    folder=REGISTRY.parent;folder.mkdir(exist_ok=True)
    with np.load(SOURCE_CACHE,allow_pickle=False) as z:
        ticks=z["timestamp_ticks"];raw=z["demand_mw"].astype(float);names=z["stations"].tolist()
    dates=pd.DatetimeIndex(pd.to_datetime(ticks*900,unit="s",origin="1899-12-30"))
    stop=int(np.searchsorted(dates.values,np.datetime64("2024-05-01")))
    raw=raw[:stop];ticks=ticks[:stop];dates=dates[:stop]
    quarantine=repeat_quarantine(raw)
    np.savez_compressed(REGISTRY,timestamp_ticks=ticks,quarantine=quarantine,station_names=np.array(names))
    missing_gaps=[];repeat_blocks=[];station_rows=[]
    for j,name in enumerate(names):
        for a,b in runs(~np.isfinite(raw[:,j])):
            missing_gaps.append({"station":name,"start":str(dates[a]),"end_exclusive":str(dates[b-1]+pd.Timedelta(minutes=15)),"steps":int(b-a),"hours":float((b-a)/4)})
        for a,b in runs(quarantine[:,j]):
            repeat_blocks.append({"station":name,"start":str(dates[a]),"end_exclusive":str(dates[b-1]+pd.Timedelta(minutes=15)),"steps":int(b-a),"hours":float((b-a)/4),"status":"unverified"})
        station_rows.append({"station":name,"source_missing_percent":float(100*np.mean(~np.isfinite(raw[:,j]))),
            "quarantined_percent":float(100*quarantine[:,j].mean()),"quarantined_steps":int(quarantine[:,j].sum())})
    report={"policy":POLICY,"scope":"Development data only, before 2024-05-01","source_cache_sha256":hashlib.sha256((SOURCE_CACHE).read_bytes()).hexdigest(),
        "registry_sha256":hashlib.sha256(REGISTRY.read_bytes()).hexdigest(),"source_modified":False,
        "station_count":len(names),"source_missing_percent":float(100*np.mean(~np.isfinite(raw))),
        "repeat_quarantined_percent":float(100*quarantine.mean()),"stations":station_rows,
        "missing_gap_count":len(missing_gaps),"missing_gaps_over_one_day":sum(g["steps"]>96 for g in missing_gaps),
        "missing_gaps":missing_gaps,"quarantined_repeat_blocks":repeat_blocks,
        "qualification":"Quality labels are a retrospective development-data curation step. This evaluates forecasts on reliable-history cohorts, not service availability during recording failures. Exact-repeat blocks may be legitimate and remain unverified."}
    (folder/"quality_policy.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    pd.DataFrame(missing_gaps).to_csv(folder/"missing_gaps.csv",index=False)
    pd.DataFrame(repeat_blocks).to_csv(folder/"unverified_repeat_blocks.csv",index=False)
    pd.DataFrame(station_rows).to_csv(folder/"station_quality.csv",index=False)
    return report

class QualityForecastData(ForecastData):
    def __init__(self,train_end,validation_end):
        if not REGISTRY.exists():raise FileNotFoundError("Run quality preflight to create the development-only quality registry")
        self.train_end=pd.Timestamp(train_end);self.validation_end=pd.Timestamp(validation_end)
        self.validation_sampling="cv"
        if not (pd.Timestamp("2019-07-01")<self.train_end<self.validation_end<=pd.Timestamp("2024-05-01")):
            raise ValueError("Invalid development cutoffs; FY2025 remains reserved")
        with np.load(SOURCE_CACHE,allow_pickle=False) as z:
            raw=z["demand_mw"].astype(np.float64);ticks=z["timestamp_ticks"];self.names=z["stations"].tolist()
        self.nstation=len(self.names);assert self.nstation==31
        dates=pd.DatetimeIndex(pd.to_datetime(ticks*900,unit="s",origin="1899-12-30"))
        self.train_stop=int(np.searchsorted(dates.values,self.train_end.to_datetime64()))
        self.val_stop=int(np.searchsorted(dates.values,self.validation_end.to_datetime64()))
        self.original_raw=raw[:self.val_stop];self.ticks=ticks[:self.val_stop];self.dates=dates[:self.val_stop]
        self.slots=(self.dates.dayofweek.to_numpy()*96+self.dates.hour.to_numpy()*4+self.dates.minute.to_numpy()//15).astype(int)
        with np.load(REGISTRY,allow_pickle=False) as z:
            np.testing.assert_array_equal(z["timestamp_ticks"][:self.val_stop],self.ticks)
            assert z["station_names"].tolist()==self.names
            self.quarantine=z["quarantine"][:self.val_stop]
        self.raw=np.where(self.quarantine,np.nan,self.original_raw)
        self.medians=np.nanmedian(self.raw[:self.train_stop],axis=0)
        if not np.all(np.isfinite(self.medians)&(self.medians>0)):raise ValueError("Invalid station scales")
        grouped=pd.DataFrame(self.raw[:self.train_stop]).groupby(self.slots[:self.train_stop]).median().reindex(range(672))
        self.profile=np.where(np.isfinite(grouped),grouped,self.medians[None,:])
        self.filled=past_only_fill(self.raw,self.quarantine)
        self.input_bad_prefix=bad_prefix(self.filled);self.target_bad_prefix=bad_prefix(self.raw)
        self.last_bad=np.maximum.accumulate(np.where(~np.isfinite(self.filled),np.arange(len(self.raw))[:,None],-1),axis=0)
        cs=np.vstack([np.zeros((1,self.nstation)),np.cumsum(np.nan_to_num(self.filled),axis=0)])
        self.means=[]
        for w in [4,96,672]:
            e=np.arange(len(self.raw))+1;b=np.maximum(0,e-w)
            average=(cs[e]-cs[b])/np.minimum(w,e)[:,None]
            average[(self.input_bad_prefix[e]-self.input_bad_prefix[b])>0]=np.nan
            self.means.append(average)
        e=np.arange(len(self.raw))+1;b=np.maximum(0,e-672)
        self.week_missing=(self.target_bad_prefix[e]-self.target_bad_prefix[b])/np.minimum(672,e)[:,None]
        extended=self.dates.append(pd.date_range(self.dates[-1]+pd.Timedelta(minutes=15),periods=672,freq="15min"))
        hour=(extended.hour.to_numpy()+extended.minute.to_numpy()/60)/24
        week=extended.dayofweek.to_numpy()/7
        year=(extended.dayofyear.to_numpy()-1)/365.2425
        self.calendar=np.column_stack([np.sin(2*np.pi*hour),np.cos(2*np.pi*hour),
            np.sin(2*np.pi*week),np.cos(2*np.pi*week),np.sin(2*np.pi*year),np.cos(2*np.pi*year),
            (extended.dayofweek.to_numpy()>=5).astype(float)]).astype(np.float32)
        self.feature_names=["latest_ratio","hour_mean_ratio","day_mean_ratio","week_mean_ratio",
          "hour_change_ratio","daily_profile_ratio","weekly_profile_ratio","lead_weeks","log_lead",
          "target_hour_sin","target_hour_cos","target_weekday_sin","target_weekday_cos",
          "target_year_sin","target_year_cos","target_weekend","latest_missing","daily_profile_missing",
          "weekly_profile_missing","week_missing_fraction"]+["station_"+str(i) for i in range(self.nstation)]

    def causal_fill(self,raw):
        return past_only_fill(raw,self.quarantine)

    def check_causality(self):
        origin=min(self.train_stop+800,len(self.raw)-2)
        changed=self.raw.copy();changed[origin+1:]=99999
        np.testing.assert_array_equal(self.causal_fill(changed)[:origin+1],self.filled[:origin+1])

    def history_eligible(self,s,o,lookback=672):
        s=np.asarray(s,dtype=int);o=np.asarray(o,dtype=int)
        good=o>=lookback-1;out=np.zeros(o.shape,dtype=bool)
        k=np.flatnonzero(good)
        out[k]=(self.input_bad_prefix[o[k]+1,s[k]]-self.input_bad_prefix[o[k]+1-lookback,s[k]]==0)&np.isfinite(self.raw[o[k],s[k]])
        return out

    def eligible(self,s,o,H):
        s=np.asarray(s,dtype=int);o=np.asarray(o,dtype=int)
        out=self.history_eligible(s,o)&(o+H<len(self.raw))
        k=np.flatnonzero(out)
        out[k]&=self.target_bad_prefix[o[k]+H+1,s[k]]-self.target_bad_prefix[o[k]+1,s[k]]==0
        return out

    def contexts(self,s,o,h):
        X=super().contexts(s,o,h)
        if not np.isfinite(X).all():raise ValueError("Ineligible historical inputs reached a model")
        return X

    def sequences(self,s,o,lookback=96):
        X=super().sequences(s,o,lookback)
        if not np.isfinite(X).all():raise ValueError("Ineligible LSTM history")
        return X

    def training(self,H,nrows,seed):
        days=pd.date_range("2019-05-08",self.train_end-pd.Timedelta(days=1),freq="D")
        candidates=days+pd.to_timedelta(np.arange(len(days))%24,unit="h")
        origins=self.dates.get_indexer(candidates)
        origins=origins[(origins>=672)&(origins+H<self.train_stop)]
        pair_o=np.repeat(origins,self.nstation);pair_s=np.tile(np.arange(self.nstation),len(origins))
        good=self.eligible(pair_s,pair_o,H);pair_o,pair_s=pair_o[good],pair_s[good]
        leads=np.unique(np.r_[np.arange(1,min(H,4)+1),np.rint(np.geomspace(1,H,min(H,28))).astype(int),H])
        oo=np.repeat(pair_o,len(leads));ss=np.repeat(pair_s,len(leads));hh=np.tile(leads,len(pair_o))
        rng=np.random.default_rng(seed+H);selected=[];quota=max(1,nrows//self.nstation)
        for station in range(self.nstation):
            candidates=np.flatnonzero(ss==station)
            if len(candidates)<quota:raise ValueError("Insufficient eligible training rows: "+self.names[station])
            selected.extend(rng.choice(candidates,size=quota,replace=False))
        selected=np.asarray(selected);rng.shuffle(selected);oo,ss,hh=oo[selected],ss[selected],hh[selected]
        assert np.all(oo+H<self.train_stop) and self.eligible(ss,oo,H).all()
        X=self.contexts(ss,oo,hh);y=(self.raw[oo+hh,ss]/self.medians[ss]).astype(np.float32)
        return X,y,ss,oo,hh

    def issue_origins(self,norigins=36):
        dates=[]
        for month in pd.date_range(self.train_end,self.validation_end-pd.Timedelta(days=1),freq="MS"):
            for sample in range(2):
                k=len(dates);base=month+pd.Timedelta(days=[3,14][sample])
                date=base+pd.Timedelta(days=(k%7-base.dayofweek)%7)
                offset=(self.train_end.year*12+self.train_end.month)%24
                dates.append(date+pd.Timedelta(hours=(k*5+offset)%24))
        origins=self.dates.get_indexer(pd.DatetimeIndex(dates));origins=origins[(origins>=self.train_stop)&(origins+672<self.val_stop)]
        if norigins==12:return origins
        if norigins!=36:raise ValueError("Supported fixed schedules: original 12 or expanded 36")
        days=pd.date_range(self.train_end,self.validation_end-pd.Timedelta(days=8),freq="D")
        offset=(self.train_end.year*12+self.train_end.month)%24
        calendar=days+pd.to_timedelta((np.arange(len(days))*5+offset)%24,unit="h")
        extra=self.dates.get_indexer(calendar)
        extra=extra[(extra>=self.train_stop)&(extra+672<self.val_stop)&~np.isin(extra,origins)]
        extra=extra[np.rint(np.linspace(0,len(extra)-1,24)).astype(int)]
        combined=np.sort(np.r_[origins,extra])
        assert len(combined)==36 and len(np.unique(combined))==36
        return combined

    def validation(self,H,norigins=36):
        origins=self.issue_origins(norigins)
        po=np.repeat(origins,self.nstation);ps=np.tile(np.arange(self.nstation),len(origins))
        good=self.eligible(ps,po,H);po,ps=po[good],ps[good]
        if not len(po):raise ValueError("No eligible curves in validation period")
        oo=np.repeat(po,H);ss=np.repeat(ps,H);hh=np.tile(np.arange(1,H+1),len(po))
        actual=self.original_raw[origins[:,None]+np.arange(1,H+1)[None,:],:].copy()
        eligibility=good.reshape(len(origins),self.nstation)
        actual=np.where(eligibility[:,None,:],actual,np.nan)
        assert np.isfinite(actual).sum()==len(po)*H
        return self.contexts(ss,oo,hh),actual,ss,oo,hh,origins

    def cube(self,values,s,o,h,origins,H):
        cube=np.full((len(origins),H,self.nstation),np.nan,dtype=np.float32)
        cube[np.searchsorted(origins,o),h-1,s]=values
        return cube

    def clean_history(self,station,origin):
        start=max(int(self.last_bad[origin,station])+1,origin+1-5376)
        history=self.filled[start:origin+1,station]
        if len(history)<672 or not np.isfinite(history).all():raise ValueError("ETS history requires one clean week")
        return history,start

    def ets_training_end(self,station):
        origins=np.arange(1343,self.train_stop)
        valid=self.history_eligible(np.full(len(origins),station),origins,lookback=1344)
        if not valid.any():raise ValueError("No two-week ETS training segment")
        return int(origins[np.flatnonzero(valid)[-1]])

    def save_preparation(self,path):
        np.savez_compressed(path,station_names=np.array(self.names),station_medians=self.medians,
            seasonal_profile=self.profile,train_end=np.array(str(self.train_end.date())),validation_end=np.array(str(self.validation_end.date())),
            feature_names=np.array(self.feature_names),quality_registry_sha256=np.array(hashlib.sha256(REGISTRY.read_bytes()).hexdigest()),
            policy_json=np.array(json.dumps(POLICY)))

if __name__=="__main__":
    report=prepare_registry()
    print(json.dumps({k:report[k] for k in ["station_count","source_missing_percent","repeat_quarantined_percent","missing_gaps_over_one_day"]}),flush=True)
