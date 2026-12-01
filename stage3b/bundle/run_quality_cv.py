"""Run five folds under the conservative missing/repeated-data sensitivity policy."""
import os,sys,json,subprocess,hashlib,shutil,argparse
from pathlib import Path
ROOT=Path(__file__).resolve().parent
WORK=ROOT/"work_tmp";WORK.mkdir(exist_ok=True)
os.environ["TEMP"]=str(WORK);os.environ["TMP"]=str(WORK);os.environ["MPLCONFIGDIR"]=str(WORK/"matplotlib")
import numpy as np
import pandas as pd
from quality_pipeline import POLICY,REGISTRY,HORIZONS
from run_cross_validation import FOLDS,MODELS,aggregate,make_plots
from run_quality_models import SOURCE_FILES,source_hash
from run_models import write_json

def make_report(folder,summary,old_summary,new_summary,manifests):
    preflight=json.loads((ROOT/"quality_policy_v3"/"eligibility_preflight.json").read_text(encoding="utf-8"))
    quality=json.loads((ROOT/"quality_policy_v3"/"quality_policy.json").read_text(encoding="utf-8"))
    lines=["# Forecasting with conservative data-quality eligibility","",
        "All nine model families were rebuilt in five chronological folds on the 31 supplied substations. This is a sampled sensitivity experiment: long exact-repeat blocks are unverified and temporarily quarantined, not declared erroneous. The source workbook and original cache were not modified. The development cache was separately rebuilt from publisher archives using the user-confirmed Strathfield South 132/11 kV and Waverley 132/11 kV identities. FY2025 remains unscored.","",
        "## Rules applied","",
        "Historical inputs may carry forward the most recent trusted value for at most four quarter-hour steps (one hour). There is no seasonal-median fallback for longer gaps. Quarantined repeated readings stay unavailable throughout their flagged blocks.","",
        "Each eligible station forecast requires a currently observed reading, seven days of usable preceding history, and an entirely observed, non-quarantined future curve for the requested horizon. The seven-day common history requirement covers all shared input features and the weekly baseline. Short past gaps can contain the allowed carry-forward estimates; forecast targets are never estimated.","",
        "The timeline is retained. Training examples crossing an unavailable historical section or future target section are excluded. Gaps do not join observations from different dates into adjacent readings. All models receive the same eligible station curves within a horizon.","",
        "ETS learns smoothing parameters from the latest clean 2-8 week training segment. At each issue it uses the latest clean 1-8 weeks; with fewer than two weekly cycles, it initializes the level and seasonal pattern from the first available observed week and sets the initial trend to zero. Its smoothing parameters are trained before the cutoff and frozen throughout the fold. This changes its history rule from the original experiment, which filled gaps in a fixed eight-week history.","",
        "Daily and weekly exact-repeat runs of at least 96 consecutive nonzero quarter-hour values are quarantined for this experiment. Their presence in the publisher archive is confirmed; their measurement or estimation status is unconfirmed. These retrospective development-data quality labels curate the experiment; they are not an online detector or a measure of service availability during recording failures.","",
        "## Coverage and sampling","",
        "The development cache has "+format(quality["source_missing_percent"],".2f")+"% missing cells and "+format(quality["repeat_quarantined_percent"],".2f")+"% cells quarantined as unverified repeats. Required history and complete target curves cause additional forecast exclusions.","",
        "Each fold uses 36 predetermined issue times: the original 12 plus 24 dates spaced across the validation calendar. Dates were not chosen from forecast errors. All 31 stations retain eligible curves in every fold; the count varies by station. The shared learning models use 4,991 observed training examples per horizon, 15 LSTM epochs, fixed tree settings and SVR without an iteration cap.","",
        "| Fold | Validation period | Eligible hour curves | Eligible day curves | Eligible week curves |",
        "| --- | --- | ---: | ---: | ---: |"]
    for fold,(a,b) in enumerate(FOLDS,1):
        rows=[r for r in preflight["rows"] if r["fold"]==fold]
        counts=[next(r["eligible_with_repeat_quarantine"] for r in rows if r["horizon"]==h) for h in HORIZONS]
        lines.append(f'| {fold} | {a} to {(pd.Timestamp(b)-pd.Timedelta(days=1)).date()} | {counts[0]} / 1116 | {counts[1]} / 1116 | {counts[2]} / 1116 |')
    lines += ["","Scores describe this selected reliable-history cohort, not all recording conditions. Sparse eligible periods and different seasonal coverage limit comparisons across folds. See the preflight CSV for counts without repeat quarantine as well as counts after quarantine.",""]
    for horizon in HORIZONS:
        lines += ["## "+horizon.replace("_"," ").title(),"",
            "Mean and sample standard deviation across five equal-weight folds. MAE is the average absolute error per eligible station reading, in MW. RMSE penalizes larger errors more strongly. Fold standard deviation is not a confidence interval.","",
            "| Model | Mean MAE MW | Fold SD MW | Mean RMSE MW | Eligible coverage |",
            "| --- | ---: | ---: | ---: | ---: |"]
        for r in sorted([r for r in summary if r["horizon"]==horizon],key=lambda r:r["mean_fold_mae_mw"]):
            lines.append(f'| {r["model"]} | {r["mean_fold_mae_mw"]:.3f} | {r["sd_fold_mae_mw"]:.3f} | {r["mean_fold_rmse_mw"]:.3f} | {r["coverage_percent"]:.1f}% |')
        lines.append("")
    lines += ["## Old and new models on the same eligible original cases","",
        "The following comparison uses only the original 12 issue times in each fold and exactly the same eligible target readings for both versions. It holds the evaluated target cases fixed while comparing models trained before and after source repair and quality treatment. The original training data mixed station identities in some years, so this is not a pure algorithm improvement comparison. Some matched cohorts are small, especially week-ahead forecasts in the last fold; these differences are descriptive.","",
        "| Horizon | Model | Original-model mean MAE | New-model mean MAE | New minus original |",
        "| --- | --- | ---: | ---: | ---: |"]
    comparison=[]
    for h in HORIZONS:
        best=min([r for r in summary if r["horizon"]==h],key=lambda r:r["mean_fold_mae_mw"])
        for name in MODELS:
            a=next(r for r in old_summary if r["horizon"]==h and r["model"]==name)
            b=next(r for r in new_summary if r["horizon"]==h and r["model"]==name)
            row={"horizon":h,"model":name,"old_mean_fold_mae_mw":a["mean_fold_mae_mw"],
                "new_mean_fold_mae_mw":b["mean_fold_mae_mw"],"difference_new_minus_old_mw":b["mean_fold_mae_mw"]-a["mean_fold_mae_mw"],
                "scored_points":a["scored_points"]}
            assert a["scored_points"]==b["scored_points"]
            comparison.append(row)
            if name==best["model"]:lines.append(f'| {h} | {name} | {a["mean_fold_mae_mw"]:.3f} | {b["mean_fold_mae_mw"]:.3f} | {row["difference_new_minus_old_mw"]:+.3f} |')
    pd.DataFrame(comparison).to_csv(folder/"matched_model_comparison.csv",index=False)
    write_json(folder/"matched_model_comparison.json",comparison)
    warnings=[{"fold":i+1,"message":w} for i,m in enumerate(manifests) for w in m["warnings"]]
    write_json(folder/"training_warnings.json",warnings)
    lines += ["","All variants and per-fold matched counts are provided in the JSON/CSV outputs. Do not compare the new full-cohort MAE directly with the earlier full-cohort MAE and call the difference a model improvement: the included cases differ.","",
        "## What remains unresolved","",
        "The data owner has not confirmed why profiles repeat. If those readings are confirmed to be legitimate measurements, restore them and repeat the sensitivity comparison. If they are confirmed estimates or copying, document their status before selecting measured targets. The 24-hour repeat-run and one-hour fill limits are explicit experiment choices, not universal standards.","",
        "The original plan was 35 stations; the workbook contains 31. Timestamp conventions and negative readings still need engineering confirmation. Negative measured values were retained. Python ETS is not verified as numerically identical to Excel FORECAST.ETS.","",
        "This is not a tuning search. Resolve source-quality questions, broaden validation where coverage is weak, then tune shortlisted models using development data. Fix the settings for each horizon before the single reserved FY2025 evaluation.","",
        f'Captured fitting warnings: {len(warnings)}. Failed model operations: {sum(len(m["failures"]) for m in manifests)}.']
    (folder/"RESULTS.md").write_text("\n".join(lines)+"\n",encoding="utf-8")

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--run-name",default="fivefold_quality_v3")
    parser.add_argument("--training-rows",type=int,default=5000);parser.add_argument("--epochs",type=int,default=15)
    parser.add_argument("--threads",type=int,default=2);parser.add_argument("--seed",type=int,default=42)
    parser.add_argument("--summarize-only",action="store_true");args=parser.parse_args()
    if not args.run_name or not all(c.isalnum() or c in "_-" for c in args.run_name):raise ValueError("Unsafe name")
    folder=ROOT/"runs"/args.run_name;folder.mkdir(parents=True,exist_ok=True)
    config={k:v for k,v in vars(args).items() if k!="summarize_only"}
    preflight=json.loads((ROOT/"quality_policy_v3"/"eligibility_preflight.json").read_text(encoding="utf-8"))
    assert preflight["status"]=="passed" and all(r["planned_issue_times"]==36 for r in preflight["rows"])
    specification={"config":config,"policy":POLICY,"folds":FOLDS,"source_code_sha256":source_hash(),
        "registry_sha256":hashlib.sha256(REGISTRY.read_bytes()).hexdigest(),"final_test_scored":False}
    spec=folder/"cross_validation_spec.json"
    if spec.exists() and json.loads(spec.read_text(encoding="utf-8"))!=json.loads(json.dumps(specification)):
        raise ValueError("Run specification changed; use a new name")
    write_json(spec,specification);snapshot=folder/"source";snapshot.mkdir(exist_ok=True)
    for name in SOURCE_FILES+["test_quality_policy.py","run_quality_preflight.py","requirements.lock.txt"]:shutil.copy2(ROOT/name,snapshot/name)
    records=[];old_records=[];new_records=[];manifests=[]
    for fold,(a,b) in enumerate(FOLDS,1):
        name=args.run_name+"_fold"+format(fold,"02d");out=ROOT/"runs"/name;path=out/"run_manifest.json"
        expected={"run_name":name,"fold":fold,"train_end":a,"validation_end":b,"training_rows":args.training_rows,
            "epochs":args.epochs,"threads":args.threads,"seed":args.seed}
        completed=False
        if path.exists():
            m=json.loads(path.read_text(encoding="utf-8"))
            if m["config"]!=expected or m["source_code_sha256"]!=specification["source_code_sha256"] or m["quality_registry_sha256"]!=specification["registry_sha256"]:
                raise ValueError("Fold specification mismatch")
            completed=m["status"]=="complete" and m.get("model_variant_horizon_results")==33
        if not completed:
            if args.summarize_only:raise ValueError("Incomplete fold "+str(fold))
            print("QUALITY_FOLD_START "+str(fold),flush=True)
            cmd=[sys.executable,"-u",str(ROOT/"run_quality_models.py")]
            for key,value in expected.items():cmd.extend(["--"+key.replace("_","-"),str(value)])
            with (folder/("fold"+str(fold)+".log")).open("w",encoding="utf-8") as logfile:
                child=subprocess.Popen(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
                    encoding="utf-8",errors="replace",bufsize=1,creationflags=subprocess.CREATE_NO_WINDOW if os.name=="nt" else 0)
                for line in child.stdout:
                    logfile.write(line);logfile.flush()
                    try:
                        r=json.loads(line)
                        if "mae_mw" in r:print(f'fold {fold}: {r["model"]} {r["horizon"]} MAE={r["mae_mw"]:.4f} eligible={r["eligible_station_curves"]}/{r["possible_station_curves"]}',flush=True)
                    except (json.JSONDecodeError,TypeError):
                        if not line.startswith("2026-"):print("fold "+str(fold)+": "+line.rstrip(),flush=True)
                if child.wait()!=0:raise RuntimeError("Fold failed; inspect log")
        m=json.loads(path.read_text(encoding="utf-8"));assert not m["failures"] and not m["final_test_scored"]
        manifests.append(m)
        for file,target in [("validation_metrics.json",records),("original_models_matched_metrics.json",old_records),("new_models_matched_metrics.json",new_records)]:
            rows=json.loads((out/file).read_text(encoding="utf-8"));assert len(rows)==33
            target.extend(dict(r,fold=fold) for r in rows)
        write_json(folder/"fold_metrics.json",records);write_json(folder/"original_matched_fold_metrics.json",old_records);write_json(folder/"new_matched_fold_metrics.json",new_records)
        write_json(folder/"progress.json",{"completed_folds":fold,"total_folds":5,"final_test_scored":False})
        print("QUALITY_FOLD_COMPLETE "+str(fold),flush=True)
    summary=aggregate(records);old_summary=aggregate(old_records);new_summary=aggregate(new_records)
    for name,value in [("cross_validation_summary",summary),("original_matched_summary",old_summary),("new_matched_summary",new_summary)]:
        write_json(folder/(name+".json"),value)
        pd.DataFrame([{k:v for k,v in r.items() if k!="fold_mae_mw"} for r in value]).to_csv(folder/(name+".csv"),index=False)
    pd.DataFrame(records).to_csv(folder/"fold_metrics.csv",index=False)
    make_report(folder,summary,old_summary,new_summary,manifests);make_plots(folder,summary,records)
    write_json(folder/"progress.json",{"status":"complete","completed_folds":5,"model_horizon_fold_scores":165,"paired_model_horizon_fold_comparisons":165,"final_test_scored":False})
    print("QUALITY_CV_COMPLETE "+str(folder),flush=True)
    for h in HORIZONS:
        best=min([r for r in summary if r["horizon"]==h],key=lambda r:r["mean_fold_mae_mw"])
        print(h+": "+best["model"]+" MAE="+format(best["mean_fold_mae_mw"],".4f"),flush=True)

if __name__=="__main__":main()
