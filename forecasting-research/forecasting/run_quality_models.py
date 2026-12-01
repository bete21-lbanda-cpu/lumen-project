import os,sys,json,time,argparse,warnings,hashlib,traceback
from pathlib import Path
ROOT=Path(__file__).resolve().parent
WORK=ROOT/"work_tmp";WORK.mkdir(exist_ok=True)
os.environ["TEMP"]=str(WORK);os.environ["TMP"]=str(WORK)
os.environ["KERAS_HOME"]=str(WORK/"keras");os.environ["MPLCONFIGDIR"]=str(WORK/"matplotlib")
os.environ["TF_CPP_MIN_LOG_LEVEL"]="2";os.environ["CUDA_VISIBLE_DEVICES"]="-1"
import numpy as np
import joblib
from quality_pipeline import QualityForecastData,HORIZONS,FAMILIES,POLICY,REGISTRY
from run_models import build_estimator,fit_lstm,predict_in_batches,score,make_plot,write_json,log

SOURCE_FILES=["data_pipeline.py","run_models.py","run_cross_validation.py","quality_pipeline.py","run_quality_models.py","run_quality_cv.py","build_canonical_sources.py"]
def source_hash():return hashlib.sha256(b"".join((ROOT/name).read_bytes() for name in SOURCE_FILES)).hexdigest()

def quality_score(name,family,horizon,pred,actual,origins,names,fit_seconds=0,predict_seconds=0):
    mask=np.isfinite(actual)
    if not mask.any() or not np.isfinite(pred[mask]).all():raise ValueError("Missing prediction for an eligible measured target")
    # The legacy score function receives harmless placeholders only where truth is excluded.
    safe=np.where(mask,pred,0)
    record,details=score(name,family,horizon,safe,actual,origins,names,fit_seconds,predict_seconds)
    curves=mask.all(axis=1)
    record.update(eligible_station_curves=int(curves.sum()),possible_station_curves=int(curves.size),
        active_issue_count=int(curves.any(axis=1).sum()),quality_policy="quality_v3")
    return record,details

def predict_svr_fast(model,X,batch_size=2048,progress_label=None):
    from sklearn.metrics.pairwise import rbf_kernel
    estimator=model[-1]
    if estimator.kernel!="rbf":return predict_in_batches(model,X,progress_label=progress_label)
    output=[];checkpoint=max(1,int(np.ceil(len(X)/batch_size/4)))
    for number,start in enumerate(range(0,len(X),batch_size),1):
        scaled=model[0].transform(X[start:start+batch_size]).astype(np.float64)
        kernel=rbf_kernel(scaled,estimator.support_vectors_,gamma=estimator._gamma)
        output.append(kernel@estimator.dual_coef_[0]+estimator.intercept_[0])
        if progress_label and (number%checkpoint==0 or start+batch_size>=len(X)):
            log("Predicting "+progress_label+": "+str(min(start+batch_size,len(X)))+"/"+str(len(X)))
    return np.concatenate(output)

def predict_lstm(data,parts,X,s,o):
    encoder,head,mean,std=parts
    pairs,inverse=np.unique(np.column_stack([o,s]),axis=0,return_inverse=True)
    sequence=data.sequences(pairs[:,1],pairs[:,0]);embeddings=[]
    for start in range(0,len(sequence),128):embeddings.append(encoder(sequence[start:start+128],training=False).numpy())
    embeddings=np.concatenate(embeddings);out=[]
    for start in range(0,len(X),4096):
        context=((X[start:start+4096]-mean)/std).astype(np.float32)
        out.append(head([embeddings[inverse[start:start+4096]],context],training=False).numpy().ravel())
    return np.concatenate(out)

def fit_ets(data,period,model_dir):
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    parameters=[];provenance=[];messages=[];start=time.perf_counter()
    for j,name in enumerate(data.names):
        end=data.ets_training_end(j);history,begin=data.clean_history(j,end)
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            fit=ExponentialSmoothing(history,trend="add",seasonal="add",seasonal_periods=period,
                initialization_method="heuristic").fit(optimized=True,use_brute=False,method="L-BFGS-B",
                minimize_kwargs={"options":{"maxiter":60}})
        p=fit.params
        parameters.append({key:float(p[key]) for key in ["smoothing_level","smoothing_trend","smoothing_seasonal"]})
        provenance.append({"station":name,"first_timestamp":str(data.dates[begin]),"last_timestamp":str(data.dates[end]),"history_steps":len(history)})
        messages.extend(name+": "+str(w.message) for w in caught)
    write_json(model_dir/("ets_period_"+str(period)+".json"),{"parameters":parameters,"station_names":data.names,
        "period":period,"fit_history":provenance,"history_rule":"Train on latest clean 2-8 weeks. Forecast from latest clean 1-8 weeks; weekly states initialized from one observed cycle when fewer than two cycles are available",
        "warnings":messages,"implementation":"Statsmodels parameter fitting and initial states; equivalent batched undamped additive recursions for forecasting, checked against statsmodels; not an exact Excel reproduction"})
    return parameters,time.perf_counter()-start,messages

def ets_forecast(history,period,parameters,H):
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    if len(history)>=2*period:
        model=ExponentialSmoothing(history,trend="add",seasonal="add",seasonal_periods=period,initialization_method="heuristic")
    else:
        # All initialization values come from one fully available historical seasonal cycle.
        level=float(np.mean(history[:period]));season=np.asarray(history[:period])-level
        model=ExponentialSmoothing(history,trend="add",seasonal="add",seasonal_periods=period,
            initialization_method="known",initial_level=level,initial_trend=0,initial_seasonal=season)
    return np.asarray(model.fit(optimized=False,**parameters).forecast(H),dtype=np.float32)

def ets_forecasts_batch(histories,period,parameters,H):
    """Same undamped additive recursions and initialization as the statsmodels reference."""
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    n=len(histories)
    if not n:return np.empty((0,H),dtype=np.float32)
    lengths=np.array([len(h) for h in histories]);maximum=int(lengths.max())
    y=np.zeros((n,maximum));level=np.empty(n);trend=np.empty(n);season=np.empty((n,period));last_prior_season=np.empty(n)
    for j,history in enumerate(histories):
        if len(history)<period or not np.isfinite(history).all():raise ValueError("Incomplete seasonal input cycle")
        y[j,:len(history)]=history
        if len(history)>=2*period:
            model=ExponentialSmoothing(history,trend="add",seasonal="add",seasonal_periods=period,initialization_method="heuristic")
            level[j],trend[j],season[j]=model.initial_values()
        else:
            level[j]=np.mean(history[:period]);trend[j]=0;season[j]=history[:period]-level[j]
    alpha=np.array([p["smoothing_level"] for p in parameters]);beta=np.array([p["smoothing_trend"] for p in parameters]);gamma=np.array([p["smoothing_seasonal"] for p in parameters])
    for t in range(maximum):
        active=t<lengths;old_level=level;old_trend=trend;old_season=season[:,t%period].copy()
        last=t==lengths-1;last_prior_season[last]=old_season[last]
        new_level=alpha*y[:,t]-alpha*old_season+(1-alpha)*(old_level+old_trend)
        new_trend=beta*(new_level-old_level)+(1-beta)*old_trend
        new_season=gamma*y[:,t]-gamma*(old_level+old_trend)+(1-gamma)*old_season
        level=np.where(active,new_level,old_level);trend=np.where(active,new_trend,old_trend)
        season[active,t%period]=new_season[active]
    # Match statsmodels' forecast boundary: its seasonal extension starts at s[nobs-1].
    # Consequently the final seasonal phase repeats its pre-update value.
    season[np.arange(n),(lengths-1)%period]=last_prior_season
    phase=(lengths[:,None]+np.arange(H)[None,:])%period
    forecasts=level[:,None]+trend[:,None]*np.arange(1,H+1)[None,:]+season[np.arange(n)[:,None],phase]
    return forecasts.astype(np.float32)

def predict_ets(data,parameters,period,origins):
    cube=np.full((len(origins),672,data.nstation),np.nan,dtype=np.float32)
    histories=[];params=[];coordinates=[]
    for i,origin in enumerate(origins):
        ss=np.arange(data.nstation);oo=np.full(data.nstation,origin)
        for j in np.flatnonzero(data.history_eligible(ss,oo)):
            history,start=data.clean_history(j,int(origin))
            histories.append(history);params.append(parameters[j]);coordinates.append((i,int(j)))
    forecasts=ets_forecasts_batch(histories,period,params,672)
    for k,(i,j) in enumerate(coordinates):cube[i,:,j]=forecasts[k]
    return cube

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--run-name",required=True);parser.add_argument("--fold",type=int,required=True)
    parser.add_argument("--train-end",required=True);parser.add_argument("--validation-end",required=True)
    parser.add_argument("--training-rows",type=int,default=5000);parser.add_argument("--epochs",type=int,default=15)
    parser.add_argument("--threads",type=int,default=2);parser.add_argument("--seed",type=int,default=42)
    args=parser.parse_args()
    if not args.run_name or not all(c.isalnum() or c in "_-" for c in args.run_name):raise ValueError("Unsafe name")
    out=ROOT/"runs"/args.run_name;out.mkdir(parents=True,exist_ok=True)
    model_dir=out/"models";model_dir.mkdir(exist_ok=True)
    data=QualityForecastData(args.train_end,args.validation_end);data.save_preparation(out/"data_preparation.npz")
    manifest={"status":"running","scope":"Conservative quality sensitivity, sampled chronological validation",
        "config":vars(args),"policy":POLICY,"station_names":data.names,"station_count":data.nstation,
        "source_code_sha256":source_hash(),"quality_registry_sha256":hashlib.sha256(REGISTRY.read_bytes()).hexdigest(),
        "train_end_exclusive":args.train_end,"validation_end_exclusive":args.validation_end,
        "model_families_requested":FAMILIES,"final_test_scored":False,"final_test_start":"2024-05-01",
        "repeat_status":"Repeated profiles verified in publisher archive; measurement/estimation status remains unconfirmed",
        "ETS_difference_from_v1":"Trains on latest clean 2-8 weeks and forecasts from latest clean 1-8 weeks; one observed seasonal cycle initializes weekly states when needed; no long-gap filling",
        "failures":[],"warnings":[]}
    records=[];details=[];old_matched=[];new_matched=[];write_json(out/"run_manifest.json",manifest)
    origins=data.issue_origins();ets={}
    for period in [96,672]:
        log("Fitting ETS period "+str(period)+" on clean historical segments")
        try:
            params,elapsed,messages=fit_ets(data,period,model_dir);manifest["warnings"].extend(messages)
            start=time.perf_counter();cube=predict_ets(data,params,period,origins)
            ets[period]=(cube,elapsed,time.perf_counter()-start)
        except Exception as e:manifest["failures"].append({"model":"ETS_"+str(period),"error":repr(e),"traceback":traceback.format_exc()})
    for horizon,H in HORIZONS.items():
        X,y,ts,to,th=data.training(H,args.training_rows,args.seed)
        V,actual,s,o,h,reference=data.validation(H)
        np.testing.assert_array_equal(reference,origins)
        np.savez_compressed(out/("training_indices_h"+str(H)+".npz"),station=ts,origin=to,lead=th)
        np.savez_compressed(out/("validation_indices_h"+str(H)+".npz"),station=s,origin=o,lead=h,issue_origins=origins)
        cubes={};eligibility=np.isfinite(actual).all(axis=1)
        def add(name,family,pred,fit_time,predict_time):
            pred=np.where(np.isfinite(actual),pred,np.nan).astype(np.float32)
            r,detail=quality_score(name,family,horizon,pred,actual,origins,data.names,fit_time,predict_time)
            records.append(r);details.append({"model":name,"horizon":horizon,"stations":detail});cubes[name]=pred
            write_json(out/"validation_metrics.json",records);write_json(out/"station_metrics.json",details)
            log(json.dumps(r))
        for period in [96,672]:
            start=time.perf_counter();source=o+h-period*((h+period-1)//period)
            assert np.all(source<=o)
            values=data.filled[source,s]
            add("seasonal_naive_"+str(period),"seasonal_naive",data.cube(values,s,o,h,origins,H),0,time.perf_counter()-start)
        for period,(cube,fit_time,predict_time) in ets.items():add("ETS_"+str(period),"ETS",cube[:,:H],fit_time,predict_time)
        for family in FAMILIES:
            if family in ["seasonal_naive","ETS"]:continue
            log("Training "+family+" for "+horizon+" on "+str(len(y))+" eligible examples")
            try:
                start=time.perf_counter()
                if family=="LSTM":
                    parts=fit_lstm(data,X,y,ts,to,H,args,model_dir/("LSTM_h"+str(H)+".keras"))
                    fit_time=time.perf_counter()-start;start=time.perf_counter()
                    estimate=predict_lstm(data,parts,V,s,o)
                else:
                    model=build_estimator(family,args.seed+H,args.threads,-1)
                    with warnings.catch_warnings(record=True) as caught:
                        warnings.simplefilter("always");model.fit(X,y)
                    manifest["warnings"].extend(family+" "+horizon+": "+str(w.message) for w in caught)
                    fit_time=time.perf_counter()-start
                    joblib.dump({"estimator":model,"feature_names":data.feature_names,"station_names":data.names,
                        "station_scales":data.medians,"horizon_steps":H,"quality_policy":POLICY,
                        "quality_registry_sha256":manifest["quality_registry_sha256"]},model_dir/(family+"_h"+str(H)+".joblib"),compress=3)
                    if family=="xgboost":model.save_model(model_dir/("xgboost_h"+str(H)+".ubj"))
                    start=time.perf_counter()
                    estimate=predict_svr_fast(model,V,progress_label=family+" "+horizon) if family=="SVR" else predict_in_batches(model,V)
                pred=data.cube(estimate*data.medians[s],s,o,h,origins,H)
                add(family,family,pred,fit_time,time.perf_counter()-start)
            except Exception as e:
                manifest["failures"].append({"model":family,"horizon":horizon,"error":repr(e),"traceback":traceback.format_exc()})
                log("FAILED "+family+": "+repr(e))
            write_json(out/"run_manifest.json",manifest)
        with np.load(ROOT/"runs"/("fivefold_cv_v1_fold"+format(args.fold,"02d"))/("curves_h"+str(H)+".npz"),allow_pickle=False) as old:
            old_dates=np.array(old["forecast_origins"],dtype="datetime64[ns]")
            matched=np.searchsorted(data.dates[origins].values,old_dates)
            np.testing.assert_array_equal(data.dates[origins[matched]].values,old_dates)
            for name in cubes:
                family=next(r["family"] for r in records if r["model"]==name)
                r,_=quality_score(name,family,horizon,old[name],actual[matched],origins[matched],data.names)
                old_matched.append(r)
                r,_=quality_score(name,family,horizon,cubes[name][matched],actual[matched],origins[matched],data.names)
                new_matched.append(r)
        write_json(out/"original_models_matched_metrics.json",old_matched)
        write_json(out/"new_models_matched_metrics.json",new_matched)
        original_actual=data.original_raw[origins[:,None]+np.arange(1,H+1)[None,:],:]
        np.savez_compressed(out/("curves_h"+str(H)+".npz"),actual=actual,source_actual=original_actual,
            eligible_curves=eligibility,forecast_origins=np.array([str(d) for d in data.dates[origins]]),station_names=np.array(data.names),**cubes)
    manifest["status"]="complete" if not manifest["failures"] and len(records)==33 else "complete_with_failures"
    manifest["model_variant_horizon_results"]=len(records);manifest["families_completed"]=sorted({r["family"] for r in records})
    write_json(out/"run_manifest.json",manifest)
    try:make_plot(out)
    except Exception as e:log("Plot unavailable: "+repr(e))
    log("FOLD_RUN_COMPLETE "+json.dumps({"directory":str(out),"scores":len(records),"failures":len(manifest["failures"])}))
    if manifest["failures"]:sys.exit(1)

if __name__=="__main__":main()
