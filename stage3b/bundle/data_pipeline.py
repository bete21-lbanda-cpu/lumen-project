from pathlib import Path
import json
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parent
HORIZONS={"next_hour":4,"next_day":96,"next_week":672}
FAMILIES=["seasonal_naive","linear_regression","ETS","decision_tree","random_forest","extra_trees","xgboost","SVR","LSTM"]

class ForecastData:
    def __init__(self,train_end="2023-05-01",validation_end="2024-05-01",
                 validation_sampling="screening",limit_to_validation=False):
        self.train_end=pd.Timestamp(train_end)
        self.validation_end=pd.Timestamp(validation_end)
        self.validation_sampling=validation_sampling
        if not (pd.Timestamp("2019-07-01")<self.train_end<self.validation_end<=pd.Timestamp("2024-05-01")):
            raise ValueError("Invalid development cutoffs; FY2025 is reserved for final testing")
        if validation_sampling not in ["screening","cv"]:raise ValueError("Unknown sampling schedule")
        path=ROOT/"pilot_validation_v1"/"prepared_data_cache.npz"
        with np.load(path,allow_pickle=False) as z:
            self.raw=z["demand_mw"].astype(np.float64)
            self.ticks=z["timestamp_ticks"]
            self.names=z["stations"].tolist()
        self.nstation=len(self.names)
        assert self.nstation==31
        self.dates=pd.DatetimeIndex(pd.to_datetime(self.ticks*900,unit="s",origin="1899-12-30"))
        self.train_stop=int(np.searchsorted(self.dates.values,self.train_end.to_datetime64()))
        self.val_stop=int(np.searchsorted(self.dates.values,self.validation_end.to_datetime64()))
        if limit_to_validation:
            self.raw=self.raw[:self.val_stop]
            self.ticks=self.ticks[:self.val_stop]
            self.dates=self.dates[:self.val_stop]
        self.slots=(self.dates.dayofweek.to_numpy()*96+self.dates.hour.to_numpy()*4+self.dates.minute.to_numpy()//15).astype(int)
        self.medians=np.nanmedian(self.raw[:self.train_stop],axis=0)
        if not np.all(np.isfinite(self.medians)&(self.medians>0)):raise ValueError("Invalid station scales")
        grouped=pd.DataFrame(self.raw[:self.train_stop]).groupby(self.slots[:self.train_stop]).median().reindex(range(672))
        self.profile=grouped.to_numpy()
        self.profile=np.where(np.isfinite(self.profile),self.profile,self.medians[None,:])
        self.filled=self.causal_fill(self.raw)
        assert np.isfinite(self.filled).all()
        self.means=[]
        cs=np.vstack([np.zeros((1,self.nstation)),np.cumsum(self.filled,axis=0)])
        for w in [4,96,672]:
            e=np.arange(len(self.raw))+1;b=np.maximum(0,e-w)
            self.means.append((cs[e]-cs[b])/np.minimum(w,e)[:,None])
        missing=np.vstack([np.zeros((1,self.nstation)),np.cumsum(~np.isfinite(self.raw),axis=0)])
        e=np.arange(len(self.raw))+1;b=np.maximum(0,e-672)
        self.week_missing=(missing[e]-missing[b])/np.minimum(672,e)[:,None]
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
        self.check_causality()

    def causal_fill(self,raw):
        forward=pd.DataFrame(raw).ffill(limit=4).to_numpy()
        return np.where(np.isfinite(forward),forward,self.profile[self.slots])

    def check_causality(self):
        origin=min(self.train_stop+800,len(self.raw)-2)
        changed=self.raw.copy();changed[origin+1:]=99999
        alternative=self.causal_fill(changed)
        assert np.array_equal(alternative[:origin+1],self.filled[:origin+1])
        assert self.train_stop<self.val_stop
        del changed,alternative

    def contexts(self,station,origin,lead):
        s=np.asarray(station,dtype=int);o=np.asarray(origin,dtype=int);h=np.asarray(lead,dtype=int)
        day=o+h-96*((h+95)//96);week=o+h-672
        if not(np.all(day<=o) and np.all(week<=o) and np.min(week)>=0):
            raise ValueError("Future information would enter an input")
        scale=self.medians[s]
        z=np.column_stack([self.filled[o,s]/scale,
          self.means[0][o,s]/scale,self.means[1][o,s]/scale,self.means[2][o,s]/scale,
          (self.filled[o,s]-self.filled[o-4,s])/scale,
          self.filled[day,s]/scale,self.filled[week,s]/scale,h/672,np.log1p(h),
          self.calendar[o+h],~np.isfinite(self.raw[o,s]),~np.isfinite(self.raw[day,s]),
          ~np.isfinite(self.raw[week,s]),self.week_missing[o,s]])
        return np.column_stack([z,np.eye(self.nstation,dtype=np.float32)[s]]).astype(np.float32)

    def sequences(self,station,origin,lookback=96):
        s=np.asarray(station,dtype=int);o=np.asarray(origin,dtype=int)
        idx=o[:,None]+np.arange(1-lookback,1)[None,:]
        if idx.min()<0:raise ValueError("Insufficient sequence history")
        load=self.filled[idx,s[:,None]]/self.medians[s,None]
        missing=~np.isfinite(self.raw[idx,s[:,None]])
        return np.concatenate([load[:,:,None],self.calendar[idx,:4],missing[:,:,None]],axis=2).astype(np.float32)

    def training(self,H,nrows,seed):
        days=pd.date_range("2019-05-08",self.train_end-pd.Timedelta(days=1),freq="D")
        candidates=days+pd.to_timedelta(np.arange(len(days))%24,unit="h")
        origins=self.dates.get_indexer(candidates)
        origins=origins[(origins>=672)&(origins+H<self.train_stop)]
        leads=np.unique(np.r_[np.arange(1,min(H,4)+1),np.rint(np.geomspace(1,H,min(H,28))).astype(int),H])
        oo=np.repeat(origins,self.nstation*len(leads))
        ss=np.tile(np.repeat(np.arange(self.nstation),len(leads)),len(origins))
        hh=np.tile(leads,len(origins)*self.nstation)
        keep=np.isfinite(self.raw[oo+hh,ss])
        oo,ss,hh=oo[keep],ss[keep],hh[keep]
        rng=np.random.default_rng(seed+H)
        selected=[]
        quota=max(1,nrows//self.nstation)
        for station in range(self.nstation):
            candidates=np.flatnonzero(ss==station)
            selected.extend(rng.choice(candidates,size=min(quota,len(candidates)),replace=False))
        selected=np.asarray(selected,dtype=int);rng.shuffle(selected)
        oo,ss,hh=oo[selected],ss[selected],hh[selected]
        assert np.max(oo+hh)<self.train_stop
        X=self.contexts(ss,oo,hh)
        y=(self.raw[oo+hh,ss]/self.medians[ss]).astype(np.float32)
        return X,y,ss,oo,hh

    def validation(self,H,norigins):
        dates=[]
        months=pd.date_range(self.train_end,self.validation_end-pd.Timedelta(days=1),freq="MS")
        for month_index,month in enumerate(months):
            for sample in range(2):
                k=len(dates)
                if self.validation_sampling=="screening":
                    date=month.replace(day=[5,19][sample])
                    hour=(k*5)%24
                else:
                    # Two issue times per month, cycling all seven weekdays without using demand values.
                    base=month+pd.Timedelta(days=[3,14][sample])
                    date=base+pd.Timedelta(days=(k%7-base.dayofweek)%7)
                    offset=(self.train_end.year*12+self.train_end.month)%24
                    hour=(k*5+offset)%24
                dates.append(date+pd.Timedelta(hours=hour))
        candidates=pd.DatetimeIndex(dates)
        positions=self.dates.get_indexer(candidates)
        positions=positions[(positions>=self.train_stop)&(positions+672<self.val_stop)]
        if norigins<1 or len(positions)<1:raise ValueError("No valid validation issue times")
        selected=np.rint(np.linspace(0,len(positions)-1,min(norigins,len(positions)))).astype(int)
        origins=positions[selected]
        oo=np.repeat(origins,self.nstation*H)
        ss=np.tile(np.repeat(np.arange(self.nstation),H),len(origins))
        hh=np.tile(np.arange(1,H+1),len(origins)*self.nstation)
        assert np.min(oo+hh)>=self.train_stop and np.max(oo+hh)<self.val_stop
        X=self.contexts(ss,oo,hh)
        truth=self.raw[oo+hh,ss].reshape(len(origins),self.nstation,H).transpose(0,2,1)
        return X,truth,ss,oo,hh,origins

    def save_preparation(self,path):
        np.savez_compressed(path,station_names=np.array(self.names),station_medians=self.medians,
           seasonal_profile=self.profile,train_end=np.array(str(self.train_end.date())),
           validation_end=np.array(str(self.validation_end.date())),feature_names=np.array(self.feature_names))
