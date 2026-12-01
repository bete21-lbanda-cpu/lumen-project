# LUMEN final comparison evidence

This workspace reads the two completed sibling experiments and writes independent engineering analysis. The comparison package contains metrics, confidence intervals, benchmark samples, figures, report and reproduction source. The input fixtures, artifacts and raw forecast arrays are kept outside the ZIP.

## Reproduce on the study computer

Use the existing AI environment for all workers. The statistical worker additionally resolves Prophet and Numba from its existing sibling environment. Run one stage at a time from this folder and leave other workloads idle during the benchmark.

~~~powershell
$python = '..\LUMEN_AI_Forecasting\.venv\Scripts\python.exe'
& $python -B -u runtime_benchmark.py
& $python -B -u paired_analysis.py
& $python -B -u engineering.py
& $python -B -u report.py
& $python -B -u package.py
~~~

- The runtime CSV is one row per family and requested horizon. Separate CSVs give every warm request and artifact read. The first-result cold columns describe the 672-step startup case. They are keyed by family and repeated across its horizon rows for convenience. The working-set peak is per worker through its request phase.
- Paired effects use model A minus model B. Resampling uses whole chronological issues, including all available leads and stations. The confidence intervals, test methods, block sizes, Holm families and engineering band are defined in the report.
- The exploratory matrix excludes human deployment suitability from its conditional scores. The score bounds include its full feasible range at the proposed weight. The companion sensitivity table distinguishes deterministic weights from sampled scenarios.
- The forward calculations use fixed saved parameters, keep original files read-only and recheck benchmark parity against saved predictions. The archive excludes benchmark fixture arrays and Python caches.

