import os,sys,json,time,argparse,warnings,hashlib,traceback,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
WORK=ROOT/"work_tmp"
WORK.mkdir(exist_ok=True)
os.environ["TEMP"]=str(WORK);os.environ["TMP"]=str(WORK)
os.environ["KERAS_HOME"]=str(WORK/"keras")
os.environ["MPLCONFIGDIR"]=str(WORK/"matplotlib")
os.environ["TF_CPP_MIN_LOG_LEVEL"]="2"
os.environ["CUDA_VISIBLE_DEVICES"]="-1"

import numpy as np
import pandas as pd
import joblib
from sklearn.linear_model import LinearRegression
from sklearn.tree import DecisionTreeRegressor
from sklearn.ensemble import RandomForestRegressor,ExtraTreesRegressor
from sklearn.svm import SVR
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from data_pipeline import ForecastData,HORIZONS,FAMILIES

def log(message):print(message,flush=True)
def write_json(path,value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False),encoding="utf-8")

def score(name,family,horizon,pred,actual,origins,station_names,fit_seconds,predict_seconds):
    if not np.isfinite(pred).all():raise ValueError("Non-finite predictions: "+name)
    mask=np.isfinite(actual);error=pred-actual;point_error=error[mask].astype(float)
    per_station=[]
    for j,station in enumerate(station_names):
        e=error[:,:,j][mask[:,:,j]].astype(float)
        complete=mask[:,:,j].all(axis=1)
        peak=timing=None
        if complete.any():
            p=pred[:,:,j][complete];a=actual[:,:,j][complete]
            peak=float(np.abs(p.max(axis=1)-a.max(axis=1)).mean())
            timing=float((np.abs(p.argmax(axis=1)-a.argmax(axis=1))*15).mean())
        per_station.append({"station":station,"point_count":len(e),"mae_mw":float(np.abs(e).mean()) if len(e) else None,
          "rmse_mw":float(np.sqrt(np.square(e).mean())) if len(e) else None,
          "complete_actual_curves":int(complete.sum()),"peak_magnitude_mae_mw":peak,
          "peak_timing_mae_minutes":timing})
    total_mask=mask.all(axis=2)
    total_error=(pred.sum(axis=2)-np.nansum(actual,axis=2))[total_mask].astype(float)
    record={"model":name,"family":family,"horizon":horizon,"steps":pred.shape[1],"issue_count":len(origins),
      "points":int(mask.sum()),"possible_points":int(mask.size),"coverage_percent":float(mask.mean()*100),
      "mae_mw":float(np.abs(point_error).mean()),"rmse_mw":float(np.sqrt(np.square(point_error).mean())),
      "macro_station_mae_mw":float(np.mean([x["mae_mw"] for x in per_station if x["mae_mw"] is not None])),
      "integrated_points":len(total_error),"integrated_mae_mw":float(np.abs(total_error).mean()) if len(total_error) else None,
      "integrated_rmse_mw":float(np.sqrt(np.square(total_error).mean())) if len(total_error) else None,
      "negative_prediction_count":int((pred<0).sum()),"fit_seconds":fit_seconds,"predict_seconds":predict_seconds}
    return record,per_station

def build_estimator(name,seed,threads,svr_max_iter=10000):
    if name=="linear_regression":return LinearRegression()
    if name=="decision_tree":return DecisionTreeRegressor(max_depth=10,min_samples_leaf=10,random_state=seed)
    if name=="random_forest":return RandomForestRegressor(n_estimators=60,max_depth=12,min_samples_leaf=8,max_features=.85,n_jobs=threads,random_state=seed)
    if name=="extra_trees":return ExtraTreesRegressor(n_estimators=60,max_depth=12,min_samples_leaf=8,max_features=.85,n_jobs=threads,random_state=seed)
    if name=="xgboost":
        from xgboost import XGBRegressor
        return XGBRegressor(n_estimators=200,max_depth=4,learning_rate=.05,subsample=.85,colsample_bytree=.85,
          reg_lambda=2,objective="reg:squarederror",tree_method="hist",n_jobs=threads,random_state=seed)
    if name=="SVR":return make_pipeline(StandardScaler(),SVR(C=5,epsilon=.03,cache_size=128,max_iter=svr_max_iter))
    raise ValueError(name)

def predict_in_batches(model,X,batch_size=8192,progress_label=None):
    chunks=[]
    checkpoint=max(1,int(np.ceil(len(X)/batch_size/4)))
    for number,start in enumerate(range(0,len(X),batch_size),1):
        chunks.append(model.predict(X[start:start+batch_size]))
        if progress_label and (number%checkpoint==0 or start+batch_size>=len(X)):
            log("Predicting "+progress_label+": "+str(min(start+batch_size,len(X)))+"/"+str(len(X)))
    return np.concatenate(chunks)

def fit_lstm(data,X,y,stations,origins,H,args,model_path):
    import tensorflow as tf
    tf.keras.utils.set_random_seed(args.seed+H)
    try:
        tf.config.threading.set_intra_op_parallelism_threads(args.threads)
        tf.config.threading.set_inter_op_parallelism_threads(1)
    except RuntimeError:pass
    tf.keras.backend.clear_session()
    mean=X.mean(axis=0);std=X.std(axis=0);std[std<1e-6]=1
    context=((X-mean)/std).astype(np.float32)
    sequence=data.sequences(stations,origins)
    seq_input=tf.keras.Input(shape=sequence.shape[1:])
    encoded=tf.keras.layers.LSTM(16)(seq_input)
    encoder=tf.keras.Model(seq_input,encoded,name="sequence_encoder")
    embedding_input=tf.keras.Input(shape=(16,))
    context_input=tf.keras.Input(shape=(X.shape[1],))
    joined=tf.keras.layers.Concatenate()([embedding_input,context_input])
    hidden=tf.keras.layers.Dense(32,activation="relu")(joined)
    estimate=tf.keras.layers.Dense(1)(hidden)
    head=tf.keras.Model([embedding_input,context_input],estimate,name="context_head")
    train_sequence=tf.keras.Input(shape=sequence.shape[1:])
    train_context=tf.keras.Input(shape=(X.shape[1],))
    result=head([encoder(train_sequence),train_context])
    model=tf.keras.Model([train_sequence,train_context],result)
    model.compile(optimizer=tf.keras.optimizers.Adam(learning_rate=.001),loss="mse")
    rng=np.random.default_rng(args.seed+H)
    for epoch in range(args.epochs):
        model.reset_metrics()
        ids=rng.permutation(len(y));last_loss=None
        for start in range(0,len(ids),128):
            b=ids[start:start+128]
            last_loss=float(model.train_on_batch([sequence[b],context[b]],y[b,None]))
        log("LSTM h"+str(H)+" epoch "+str(epoch+1)+" loss "+str(last_loss))
    model.save(model_path)
    joblib.dump({"mean":mean,"std":std,"station_scales":data.medians,"feature_names":data.feature_names},
                model_path.with_suffix(".preparation.joblib"),compress=3)
    return encoder,head,mean,std

def predict_lstm(data,parts,X,validation_origins,H):
    encoder,head,mean,std=parts
    origin=np.repeat(validation_origins,data.nstation)
    station=np.tile(np.arange(data.nstation),len(validation_origins))
    sequence=data.sequences(station,origin)
    embeddings=[]
    for start in range(0,len(sequence),128):
        embeddings.append(encoder(sequence[start:start+128],training=False).numpy())
    repeated=np.repeat(np.concatenate(embeddings),H,axis=0)
    output=[]
    for start in range(0,len(X),4096):
        context=((X[start:start+4096]-mean)/std).astype(np.float32)
        output.append(head([repeated[start:start+4096],context],training=False).numpy().ravel())
    return np.concatenate(output)

def ets_parameters(data,period,folder):
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    params=[];start=time.perf_counter();messages=[]
    for j,name in enumerate(data.names):
        history=data.filled[data.train_stop-8*672:data.train_stop,j]
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            fit=ExponentialSmoothing(history,trend="add",seasonal="add",seasonal_periods=period,
              initialization_method="heuristic").fit(optimized=True,use_brute=False,method="L-BFGS-B",
                minimize_kwargs={"options":{"maxiter":60}})
        p=fit.params
        params.append({"smoothing_level":float(p["smoothing_level"]),
          "smoothing_trend":float(p["smoothing_trend"]),"smoothing_seasonal":float(p["smoothing_seasonal"])})
        if caught:messages.extend([name+": "+str(w.message) for w in caught])
    write_json(folder/("ets_period_"+str(period)+".json"),
      {"implementation":"statsmodels additive Holt-Winters; not verified as numerically identical to Excel",
       "seasonal_period":period,"state_initialization":"heuristic","fitted_history_steps":8*672,
       "parameters":params,"station_names":data.names,"warnings":messages})
    return params,time.perf_counter()-start,messages

def ets_predict(data,params,period,origins,H):
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    out=np.zeros((len(origins),H,data.nstation))
    for i,origin in enumerate(origins):
        for j,p in enumerate(params):
            history=data.filled[origin+1-8*672:origin+1,j]
            fit=ExponentialSmoothing(history,trend="add",seasonal="add",seasonal_periods=period,
              initialization_method="heuristic").fit(optimized=False,**p)
            out[i,:,j]=np.asarray(fit.forecast(H))
    return out

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--models",default="all")
    parser.add_argument("--training-rows",type=int,default=5000)
    parser.add_argument("--validation-origins",type=int,default=12)
    parser.add_argument("--epochs",type=int,default=3)
    parser.add_argument("--seed",type=int,default=42)
    parser.add_argument("--threads",type=int,default=2)
    parser.add_argument("--run-name",default="screening_v3")
    parser.add_argument("--train-end",default="2023-05-01")
    parser.add_argument("--validation-end",default="2024-05-01")
    parser.add_argument("--validation-sampling",choices=["screening","cv"],default="screening")
    parser.add_argument("--limit-data-to-validation",action="store_true")
    parser.add_argument("--svr-max-iter",type=int,default=10000)
    args=parser.parse_args()
    if not re_safe(args.run_name):raise ValueError("Use a simple run name")
    chosen=FAMILIES if args.models=="all" else args.models.split(",")
    if not set(chosen).issubset(FAMILIES):raise ValueError("Unknown model name")
    out=ROOT/"runs"/args.run_name;out.mkdir(parents=True,exist_ok=True)
    model_dir=out/"models";model_dir.mkdir(exist_ok=True)
    log("Loading data and applying past-only history gap filling")
    data=ForecastData(args.train_end,args.validation_end,args.validation_sampling,args.limit_data_to_validation)
    data.save_preparation(out/"data_preparation.npz")
    manifest={"status":"running","scope":"sampled forward-chaining validation; no final-test metrics" if args.validation_sampling=="cv" else "screening pilot; no final-test metrics",
      "model_families_requested":chosen,"station_count":data.nstation,"station_names":data.names,
      "train_end_exclusive":str(data.train_end.date()),"validation_end_exclusive":str(data.validation_end.date()),
      "final_test_start":"2024-05-01","final_test_scored":False,"config":vars(args),
      "preparation":"Carry forward up to four historical steps, then a training-only median by weekly time slot",
      "targets":"Original observed measurements only; no estimated target values are scored",
      "station_scaling":"Training-only station median; shared regressors minimise error in these scaled units",
      "training_sampling":"Matched, balanced station samples at historical issue times and selected leads",
      "screening_limits":"Fixed initial settings, sparse issue times and sampled training examples; requires wider backtesting and tuning",
      "ETS_implementation":"Python additive Holt-Winters, not an exact Excel reproduction",
      "LSTM_inputs":"Same context features plus 96 past readings, historical calendar features and missingness",
      "negative_values":"Retained pending engineering review",
      "source_code_sha256":hashlib.sha256(Path(__file__).read_bytes()+ (ROOT/"data_pipeline.py").read_bytes()).hexdigest(),
      "failures":[],"warnings":[]}
    records=[];station_details=[]
    write_json(out/"run_manifest.json",manifest)
    ets_cache={}
    ets_forecasts={}
    if "ETS" in chosen:
        for period in [96,672]:
            log("Fitting ETS period "+str(period))
            try:
                params,elapsed,caught=ets_parameters(data,period,model_dir)
                ets_cache[period]=(params,elapsed)
                manifest["warnings"].extend(caught)
                reference_origins=data.validation(672,args.validation_origins)[-1]
                started=time.perf_counter()
                full_curve=ets_predict(data,params,period,reference_origins,672)
                ets_forecasts[period]=(full_curve,time.perf_counter()-started)
                manifest.setdefault("shared_ETS_full_week_prediction_seconds",{})[str(period)]=ets_forecasts[period][1]
            except Exception as e:
                manifest["failures"].append({"model":"ETS_"+str(period),"error":repr(e)})
    for horizon,H in HORIZONS.items():
        log("Preparing "+horizon)
        X,y,train_s,train_o,train_h=data.training(H,args.training_rows,args.seed)
        V,actual,val_s,val_o,val_h,origins=data.validation(H,args.validation_origins)
        np.savez_compressed(out/("training_indices_h"+str(H)+".npz"),station=train_s,origin=train_o,lead=train_h)
        np.savez_compressed(out/("validation_indices_h"+str(H)+".npz"),origins=origins)
        cubes={}
        def add(name,family,pred,fit_time,predict_time):
            pred=np.asarray(pred,dtype=np.float32)
            result,detail=score(name,family,horizon,pred,actual,origins,data.names,fit_time,predict_time)
            records.append(result);station_details.append({"model":name,"horizon":horizon,"stations":detail})
            cubes[name]=pred
            write_json(out/"validation_metrics.json",records)
            write_json(out/"station_metrics.json",station_details)
            log(json.dumps(result))
        if "seasonal_naive" in chosen:
            for period in [96,672]:
                start=time.perf_counter()
                source=val_o+val_h-period*((val_h+period-1)//period)
                assert np.all(source<=val_o)
                pred=data.filled[source,val_s].reshape(len(origins),data.nstation,H).transpose(0,2,1)
                add("seasonal_naive_"+str(period),"seasonal_naive",pred,0,time.perf_counter()-start)
        for period,(params,fit_time) in ets_cache.items():
            try:
                full_curve,shared_time=ets_forecasts[period]
                pred=full_curve[:,:H,:]
                add("ETS_"+str(period),"ETS",pred,fit_time,shared_time)
            except Exception as e:manifest["failures"].append({"model":"ETS_"+str(period),"horizon":horizon,"error":repr(e)})
        for family in chosen:
            if family in ["seasonal_naive","ETS"]:continue
            log("Training "+family+" for "+horizon+" on "+str(len(y))+" matched examples")
            try:
                start=time.perf_counter()
                if family=="LSTM":
                    parts=fit_lstm(data,X,y,train_s,train_o,H,args,model_dir/("LSTM_h"+str(H)+".keras"))
                    fit_time=time.perf_counter()-start;start=time.perf_counter()
                    estimate=predict_lstm(data,parts,V,origins,H)
                else:
                    model=build_estimator(family,args.seed+H,args.threads,args.svr_max_iter)
                    with warnings.catch_warnings(record=True) as caught:
                        warnings.simplefilter("always");model.fit(X,y)
                    manifest["warnings"].extend([family+" "+horizon+": "+str(w.message) for w in caught])
                    fit_time=time.perf_counter()-start
                    joblib.dump({"estimator":model,"feature_names":data.feature_names,"station_names":data.names,
                       "station_scales":data.medians,"horizon_steps":H},model_dir/(family+"_h"+str(H)+".joblib"),compress=3)
                    if family=="xgboost":model.save_model(model_dir/("xgboost_h"+str(H)+".ubj"))
                    start=time.perf_counter()
                    estimate=predict_in_batches(model,V,progress_label=family+" "+horizon if family=="SVR" else None)
                pred=(estimate*data.medians[val_s]).reshape(len(origins),data.nstation,H).transpose(0,2,1)
                add(family,family,pred,fit_time,time.perf_counter()-start)
            except Exception as e:
                log("FAILED "+family+": "+repr(e))
                manifest["failures"].append({"model":family,"horizon":horizon,"error":repr(e),"traceback":traceback.format_exc()})
            write_json(out/"run_manifest.json",manifest)
        np.savez_compressed(out/("curves_h"+str(H)+".npz"),actual=actual,
           forecast_origins=np.array([str(x) for x in data.dates[origins]]),
           station_names=np.array(data.names),**cubes)
    families_done=sorted({r["family"] for r in records})
    manifest["status"]="screening_complete" if not manifest["failures"] else "screening_complete_with_failures"
    manifest["families_completed"]=families_done
    manifest["model_variant_horizon_results"]=len(records)
    write_json(out/"run_manifest.json",manifest)
    rows=["# Forecasting screening results","","These are provisional validation results. FY2025 has not been scored.",
      "","All 31 named stations were included. Settings have not been selected through a tuning search.",
      "The shared regression models use up to "+str(args.training_rows)+" balanced observed examples per horizon.",
      "Training ends before "+args.train_end+"; validation ends before "+args.validation_end+".",
      "LSTM training budget: "+str(args.epochs)+" epochs. SVR maximum iterations: "+str(args.svr_max_iter)+" (-1 means no iteration cap).",
      "History gaps are filled using past observations and training-only seasonal medians. Actual targets remain unfilled.",""]
    for horizon,H in HORIZONS.items():
        rows+=["## "+horizon.replace("_"," ").title(),"",
          "| Model | MAE MW | RMSE MW | Scored coverage |","| --- | ---: | ---: | ---: |"]
        for r in sorted([r for r in records if r["horizon"]==horizon],key=lambda r:r["mae_mw"]):
            rows.append("| "+r["model"]+" | "+format(r["mae_mw"],".3f")+" | "+format(r["rmse_mw"],".3f")+" | "+format(r["coverage_percent"],".1f")+"% |")
        rows.append("")
    rows+=["## Limits","","The station list currently has 31 names rather than the planned 35.",
      "Source timestamp conventions and negative readings require engineering confirmation.",
      "Python ETS is not verified as numerically identical to Excel FORECAST.ETS.",
      "This screening uses sampled training examples and a small, shared set of validation issue times.",
      "Wider rolling backtesting and tuning are required before a final model is selected.",
      "","Training warnings: "+str(len(manifest["warnings"]))+". Failed model/horizon operations: "+str(len(manifest["failures"]))+"."]
    (out/"RESULTS.md").write_text("\n".join(rows),encoding="utf-8")
    try:make_plot(out)
    except Exception as e:log("Plot unavailable: "+repr(e))
    log("RUN_COMPLETE "+json.dumps({"output_directory":str(out),"families":families_done,
      "failures":len(manifest["failures"]),"result_count":len(records)}))

def make_plot(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    with np.load(out/"curves_h672.npz",allow_pickle=False) as z:
        example_index=int(np.argmax(np.isfinite(z["actual"][:,:,0]).sum(axis=1)))
    fig,axes=plt.subplots(3,1,figsize=(11,10))
    for ax,(horizon,H) in zip(axes,HORIZONS.items()):
        with np.load(out/("curves_h"+str(H)+".npz"),allow_pickle=False) as z:
            actual=z["actual"][example_index,:,0]
            ax.plot(np.arange(1,H+1)/4,actual,color="black",label="Actual",linewidth=1.6)
            for name in ["seasonal_naive_672","linear_regression","xgboost","LSTM"]:
                if name in z.files:ax.plot(np.arange(1,H+1)/4,z[name][example_index,:,0],label=name,linewidth=1.1)
            title=str(z["station_names"][0])+" | "+str(z["forecast_origins"][example_index])+" | "+horizon.replace("_"," ")
            ax.set_title(title,fontsize=10)
        ax.set_xlabel("Hours after forecast issue");ax.set_ylabel("Demand MW");ax.grid(alpha=.2);ax.legend(fontsize=8,ncol=3)
    fig.suptitle("Validation screening examples")
    fig.tight_layout(rect=(0,0,1,.97));fig.savefig(out/"forecast_examples.png",dpi=160);plt.close(fig)

def re_safe(name):return name and all(c.isalnum() or c in "_-" for c in name)
if __name__=="__main__":main()
