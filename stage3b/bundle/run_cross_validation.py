"""Five expanding chronological folds. Never evaluates the reserved FY2025 test set."""
import os,sys,json,argparse,subprocess,hashlib,shutil,zipfile,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
WORK=ROOT/"work_tmp"
WORK.mkdir(exist_ok=True)
os.environ["TEMP"]=str(WORK);os.environ["TMP"]=str(WORK)
os.environ["MPLCONFIGDIR"]=str(WORK/"matplotlib")
import numpy as np
import pandas as pd
from data_pipeline import HORIZONS,FAMILIES

FOLDS=[("2021-11-01","2022-05-01"),("2022-05-01","2022-11-01"),
       ("2022-11-01","2023-05-01"),("2023-05-01","2023-11-01"),("2023-11-01","2024-05-01")]
MODELS=["seasonal_naive_96","seasonal_naive_672","linear_regression","ETS_96","ETS_672",
        "decision_tree","random_forest","extra_trees","xgboost","SVR","LSTM"]

def write_json(path,value):
    path.write_text(json.dumps(value,indent=2,allow_nan=False),encoding="utf-8")

def source_hash():
    return hashlib.sha256(b"".join((ROOT/name).read_bytes() for name in
        ["data_pipeline.py","run_models.py","run_cross_validation.py"])).hexdigest()

def aggregate(all_records):
    """Treat each six-month fold equally; also report pooled point-weighted scores."""
    summary=[]
    for horizon in HORIZONS:
        for model in MODELS:
            rows=[r for r in all_records if r["model"]==model and r["horizon"]==horizon]
            if len(rows)!=len(FOLDS) or len({r["fold"] for r in rows})!=len(FOLDS):
                raise ValueError("Incomplete matched folds for "+model+" "+horizon)
            a=np.array([r["mae_mw"] for r in rows]);b=np.array([r["rmse_mw"] for r in rows])
            counts=np.array([r["points"] for r in rows],dtype=np.int64)
            summary.append({"model":model,"family":rows[0]["family"],"horizon":horizon,"folds":len(rows),
                "mean_fold_mae_mw":float(a.mean()),"sd_fold_mae_mw":float(a.std(ddof=1)),
                "mean_fold_rmse_mw":float(b.mean()),"sd_fold_rmse_mw":float(b.std(ddof=1)),
                "pooled_mae_mw":float(np.average(a,weights=counts)),
                "pooled_rmse_mw":float(np.sqrt(np.average(b*b,weights=counts))),
                "scored_points":int(counts.sum()),"possible_points":sum(r["possible_points"] for r in rows),
                "coverage_percent":float(100*counts.sum()/sum(r["possible_points"] for r in rows)),
                "sum_fit_seconds":sum(r["fit_seconds"] for r in rows),
                "fold_mae_mw":[r["mae_mw"] for r in sorted(rows,key=lambda r:r["fold"])]})
    return summary

def make_plots(folder,summary,all_records):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    labels={"seasonal_naive_96":"Daily naive","seasonal_naive_672":"Weekly naive","linear_regression":"Linear regression",
            "ETS_96":"Daily ETS","ETS_672":"Weekly ETS","decision_tree":"Decision tree","random_forest":"Random forest",
            "extra_trees":"Extra Trees","xgboost":"XGBoost","SVR":"SVR","LSTM":"LSTM"}
    fig,axes=plt.subplots(1,3,figsize=(15,7))
    for ax,horizon in zip(axes,HORIZONS):
        rows=sorted([r for r in summary if r["horizon"]==horizon],key=lambda r:r["mean_fold_mae_mw"])
        y=np.arange(len(rows))
        ax.barh(y,[r["mean_fold_mae_mw"] for r in rows],xerr=[r["sd_fold_mae_mw"] for r in rows],
            color=["#257f8c" if i==0 else "#99bdc2" for i in y],capsize=3)
        ax.set_yticks(y,[labels[r["model"]] for r in rows]);ax.invert_yaxis()
        ax.set_title(horizon.replace("_"," ").title());ax.set_xlabel("MAE per station reading (MW)")
        ax.grid(axis="x",alpha=.2)
    fig.suptitle("Five chronological folds: mean error and sample standard deviation\nSampled issue times; FY2025 final test remains reserved",fontsize=12)
    fig.tight_layout(rect=(0,0,1,.92));fig.savefig(folder/"model_comparison.png",dpi=160);plt.close(fig)
    fig,axes=plt.subplots(1,3,figsize=(14,4.5))
    for ax,horizon in zip(axes,HORIZONS):
        top=sorted([r for r in summary if r["horizon"]==horizon],key=lambda r:r["mean_fold_mae_mw"])[:4]
        for r in top:ax.plot(range(1,6),r["fold_mae_mw"],marker="o",label=labels[r["model"]])
        ax.set_title(horizon.replace("_"," ").title());ax.set_xticks(range(1,6));ax.set_xlabel("Chronological fold")
        ax.set_ylabel("MAE (MW)");ax.grid(alpha=.2);ax.legend(fontsize=8)
    fig.suptitle("How the four leading candidates varied across periods")
    fig.tight_layout(rect=(0,0,1,.93));fig.savefig(folder/"fold_stability.png",dpi=160);plt.close(fig)

def make_report(folder,summary,manifests,config):
    lines=["# Five-fold chronological validation","",
      "All nine model families were evaluated on the 31 named substations in the workbook. The two seasonal-naive periods and two ETS periods produce 11 fixed variants. Each variant has five fold scores for each forecast horizon.","",
      "This is a sampled cross-validation pilot. Each six-month validation period contains 12 shared forecast issue times, two in each month, cycling through all seven weekdays. Every issue produces a complete next-hour (4 points), next-day (96 points) and next-week (672 points) demand curve. The readings are 15 minutes apart.","",
      "Each forecast uses only observations available at its issue time. Forecasts later in a validation period can use readings already observed during that period. The learned model parameters, scales and fallback seasonal medians remain frozen for the whole fold. ETS updates its states from past observations with smoothing parameters frozen.","",
      "## Calendar split","","| Fold | Training observations | Validation period |","| --- | --- | --- |"]
    for k,(a,b) in enumerate(FOLDS,1):
        end=(pd.Timestamp(a)-pd.Timedelta(days=1)).date();last=(pd.Timestamp(b)-pd.Timedelta(days=1)).date()
        lines.append(f"| {k} | 1 May 2019 to {end} | {a} to {last} |")
    lines += ["","Training examples are removed whenever any part of their requested future curve would cross the training cutoff. Validation curves must end before their fold ends. All stations use the same dates. FY2025, from 1 May 2024 onward, has not been scored.","",
      "## Reading the results","",
      "MAE is the average absolute difference between a forecast and a measured station demand. An MAE of 1 MW means the predictions were 1 MW away from the measured values on average. Lower is better. These are individual-station errors pooled over observed readings, not the error of the summed network demand.","",
      "The mean below gives every fold equal weight. The standard deviation describes how much the error changed between periods; it is not a confidence interval. RMSE gives more weight to large mistakes. Missing actual readings are excluded from every model's score using the same mask.",""]
    for horizon in HORIZONS:
        lines += ["## "+horizon.replace("_"," ").title(),"",
          "| Model | Mean MAE (MW) | Fold SD (MW) | Mean RMSE (MW) | Observed coverage |",
          "| --- | ---: | ---: | ---: | ---: |"]
        for r in sorted([r for r in summary if r["horizon"]==horizon],key=lambda r:r["mean_fold_mae_mw"]):
            lines.append(f'| {r["model"]} | {r["mean_fold_mae_mw"]:.3f} | {r["sd_fold_mae_mw"]:.3f} | {r["mean_fold_rmse_mw"]:.3f} | {r["coverage_percent"]:.1f}% |')
        lines += [""]
    warning_rows=[(i+1,w) for i,m in enumerate(manifests) for w in m["warnings"]]
    lines += ["## Settings and limits","",
      f'The shared regression and LSTM models used {config["training_rows"]//31*31:,} balanced, observed training examples per horizon per fold. They forecast demand from recent loads, daily and weekly patterns, calendar information, station identity and forecast lead time. The LSTM also reads the previous 96 measurements.',"",
      f'LSTM training used a fixed {config["epochs"]}-epoch budget in every fold. No early stopping or parameter tuning used these outer validation periods. SVR used standardized inputs and no iteration cap. Tree and other settings are saved in the source snapshot and each fold manifest.',"",
      "The baseline and ETS models follow their own fitting rules: seasonal naive repeats a known daily or weekly pattern, while ETS estimates its smoothing parameters from the last eight training weeks for each station and updates states using the last eight weeks available at each issue time.","",
      "These scores compare the tested settings and training budget. They do not establish which model family is inherently best. Sparse issue times can miss holidays, rare peaks and abrupt operating changes. More training examples and a wider backtest may change the rankings. Closely spaced errors are related, so fold variation should not be treated as independent experimental replication.","",
      "The dataset currently contains 31 named stations although the original plan was 35. Timestamp conventions and negative readings still need engineering confirmation. Negative readings were retained. Python ETS is not verified as numerically identical to Excel FORECAST.ETS. Performance on local utility data requires separate validation.","",
      "## Next decision","",
      "Use these five-fold results to shortlist and tune candidates using development data only. Choose the model and settings for each horizon before the final FY2025 evaluation. Refit the chosen settings on all pre-May-2024 development data, then evaluate once on FY2025 and report that result separately.","",
      f"Captured training warnings: {len(warning_rows)}. Failed model operations: {sum(len(m['failures']) for m in manifests)}."]
    if warning_rows:
        lines += ["","Warnings are recorded in training_warnings.json. Inspect convergence warnings before using a model in the final comparison."]
    (folder/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    write_json(folder/"training_warnings.json",[{"fold":f,"message":w} for f,w in warning_rows])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--run-name",default="fivefold_cv_v1")
    parser.add_argument("--training-rows",type=int,default=5000)
    parser.add_argument("--validation-origins",type=int,default=12)
    parser.add_argument("--epochs",type=int,default=15)
    parser.add_argument("--threads",type=int,default=2)
    parser.add_argument("--seed",type=int,default=42)
    parser.add_argument("--summarize-only",action="store_true")
    args=parser.parse_args()
    if not args.run_name or not all(c.isalnum() or c in "_-" for c in args.run_name):raise ValueError("Unsafe run name")
    if args.validation_origins!=12:raise ValueError("This documented pilot schedule requires 12 issue times per fold")
    folder=ROOT/"runs"/args.run_name;folder.mkdir(parents=True,exist_ok=True)
    config={k:v for k,v in vars(args).items() if k!="summarize_only"}
    fingerprint=source_hash()
    specification={"config":config,"folds":FOLDS,"source_code_sha256":fingerprint,
        "prepared_data_sha256":hashlib.sha256((ROOT/"pilot_validation_v1"/"prepared_data_cache.npz").read_bytes()).hexdigest(),
        "final_test_scored":False,"final_test_start":"2024-05-01"}
    spec_path=folder/"cross_validation_spec.json"
    if spec_path.exists() and json.loads(spec_path.read_text(encoding="utf-8"))!=json.loads(json.dumps(specification)):
        raise ValueError("Existing run has a different specification; choose a new run name")
    write_json(spec_path,specification)
    snapshot=folder/"source";snapshot.mkdir(exist_ok=True)
    for name in ["data_pipeline.py","run_models.py","run_cross_validation.py","test_temporal_guards.py","test_cross_validation.py","requirements.lock.txt"]:
        shutil.copy2(ROOT/name,snapshot/name)
    all_records=[];manifests=[]
    for fold,(train_end,val_end) in enumerate(FOLDS,1):
        run_name=args.run_name+"_fold"+format(fold,"02d")
        run_dir=ROOT/"runs"/run_name;manifest_path=run_dir/"run_manifest.json"
        completed=False
        if manifest_path.exists():
            m=json.loads(manifest_path.read_text(encoding="utf-8"))
            expected={"train_end":train_end,"validation_end":val_end,"training_rows":args.training_rows,
                "validation_origins":args.validation_origins,"epochs":args.epochs,"seed":args.seed,"threads":args.threads,
                "svr_max_iter":-1,"validation_sampling":"cv","limit_data_to_validation":True,"models":"all","run_name":run_name}
            if m["config"]!=expected:raise ValueError("Fold configuration mismatch: "+str(fold))
            expected_source=hashlib.sha256((ROOT/"run_models.py").read_bytes()+(ROOT/"data_pipeline.py").read_bytes()).hexdigest()
            if m["source_code_sha256"]!=expected_source:raise ValueError("Fold source mismatch: "+str(fold))
            completed=m["status"]=="screening_complete" and m.get("model_variant_horizon_results")==33
        if not completed:
            if args.summarize_only:raise ValueError("Fold "+str(fold)+" is not complete")
            cmd=[sys.executable,"-u",str(ROOT/"run_models.py"),"--run-name",run_name,"--models","all",
                 "--training-rows",str(args.training_rows),"--validation-origins",str(args.validation_origins),
                 "--epochs",str(args.epochs),"--threads",str(args.threads),"--seed",str(args.seed),
                 "--train-end",train_end,"--validation-end",val_end,"--validation-sampling","cv",
                 "--limit-data-to-validation","--svr-max-iter","-1"]
            print("FOLD_START "+str(fold)+" train_before="+train_end+" validate_before="+val_end,flush=True)
            with (folder/("fold"+str(fold)+".log")).open("w",encoding="utf-8") as logfile:
                child=subprocess.Popen(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
                    encoding="utf-8",errors="replace",bufsize=1,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
                for line in child.stdout:
                    logfile.write(line);logfile.flush()
                    try:
                        result=json.loads(line)
                        if "mae_mw" in result:print(f'fold {fold}: {result["model"]} {result["horizon"]} MAE={result["mae_mw"]:.4f}',flush=True)
                    except (json.JSONDecodeError,TypeError):
                        if not line.startswith("2026-"):print("fold "+str(fold)+": "+line.rstrip(),flush=True)
                if child.wait()!=0:raise RuntimeError("Fold "+str(fold)+" process failed; see log")
        m=json.loads(manifest_path.read_text(encoding="utf-8"))
        records=json.loads((run_dir/"validation_metrics.json").read_text(encoding="utf-8"))
        if m["failures"] or len(records)!=33:raise RuntimeError("Incomplete fold "+str(fold)+"; see manifest")
        if m["final_test_scored"]:raise AssertionError("Reserved final test was used")
        manifests.append(m)
        all_records.extend([dict(r,fold=fold,train_end_exclusive=train_end,validation_end_exclusive=val_end) for r in records])
        write_json(folder/"fold_metrics.json",all_records)
        write_json(folder/"progress.json",{"completed_folds":fold,"total_folds":5,"final_test_scored":False})
        print("FOLD_COMPLETE "+str(fold),flush=True)
    summary=aggregate(all_records)
    write_json(folder/"cross_validation_summary.json",summary)
    pd.DataFrame(all_records).to_csv(folder/"fold_metrics.csv",index=False)
    pd.DataFrame([{k:v for k,v in r.items() if k!="fold_mae_mw"} for r in summary]).to_csv(folder/"cross_validation_summary.csv",index=False)
    make_report(folder,summary,manifests,config);make_plots(folder,summary,all_records)
    write_json(folder/"progress.json",{"status":"complete","completed_folds":5,"total_folds":5,"model_horizon_fold_scores":len(all_records),"final_test_scored":False})
    print("CROSS_VALIDATION_COMPLETE "+str(folder),flush=True)
    for horizon in HORIZONS:
        best=min([r for r in summary if r["horizon"]==horizon],key=lambda r:r["mean_fold_mae_mw"])
        print(horizon+": "+best["model"]+" mean MAE="+format(best["mean_fold_mae_mw"],".4f")+" SD="+format(best["sd_fold_mae_mw"],".4f"),flush=True)

if __name__=="__main__":main()
