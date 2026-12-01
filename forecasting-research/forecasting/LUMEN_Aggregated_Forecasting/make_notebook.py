"""Write the portable executable evidence notebook from the actual saved issue."""
from agg_common import *
import uuid

cells=[]
def md(s):
    cells.append(dict(cell_type='markdown',id=uuid.uuid4().hex[:8],metadata={},source=s.splitlines(keepends=True)))
def code(s):
    cells.append(dict(cell_type='code',id=uuid.uuid4().hex[:8],metadata={},execution_count=None,outputs=[],source=s.splitlines(keepends=True)))

md("""# LUMEN | Bottom-up aggregate demand

This notebook uses **an original saved FY2025 validation issue with observed Ausgrid demand**. It compares the combined recorded demand of the fixed 31 selected zone substations. The portable fixture is an exact slice of the original station data and forecasts. The same calculations drive the full evidence tables. The Monday demonstration is a separate frozen-inference example.""")
code("""from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from agg_common import ALL, MODELS, BASE, LABEL, complete_total, score, peaks

root = Path.cwd()
tables = root / 'tables'
assert (tables / 'saved_issue_notebook_fixture.npz').is_file(), 'Open the notebook from the evidence folder.'
with np.load(tables / 'saved_issue_notebook_fixture.npz', allow_pickle=False) as z:
    names = z['stations']
    origin = str(z['origins'][0])
    timestamps = pd.to_datetime(z['target_timestamp'])
    leads = z['lead_quarters']
    actual_by_station = z['actual']
    predicted_by_station = {m: z[m] for m in ALL}
    ref = dict(mean_absolute_training_mw=float(z['scale_mean_absolute']),
               mase_lag96_scale_mw=float(z['scale_mase']))
assert len(names) == 31 and len(set(names)) == 31
assert actual_by_station.shape == (96, 31)
assert all(x.shape == (96, 31) for x in predicted_by_station.values())
assert np.array_equal(timestamps.to_numpy(dtype='datetime64[m]'),
    np.datetime64(origin, 'm') + leads.astype('timedelta64[m]') * 15)
print(f'Saved issue {origin}, {len(names)} stations, {len(leads)} forecast leads')""")
md("""## Complete totals and shared scoring mask

A demand total is available only when all 31 components are finite. All forecast families and baseline scores below use the same complete observed support.""")
code("""actual = complete_total(actual_by_station)
forecast = {m: complete_total(values) for m, values in predicted_by_station.items()}
eligible_actuals = np.isfinite(actual)
common = eligible_actuals & np.logical_and.reduce([np.isfinite(p) for p in forecast.values()])
assert len(common) == 96
print(f'{common.sum()} matched points, from {eligible_actuals.sum()} complete observed totals.')
scores = pd.DataFrame([
    {'model': LABEL[m], **score(actual, p, common, ref)}
    for m, p in forecast.items()
])
display(scores.round(3))""")
md("""## Actual and predicted curves from the same saved issue""")
code("""fig, ax = plt.subplots(figsize=(11, 4.8), layout='constrained')
view = pd.DataFrame({LABEL[m]: forecast[m] for m in MODELS}, index=timestamps)
view.plot(ax=ax, linewidth=1.35)
ax.plot(timestamps, actual, color='black', linewidth=2.5, label='Observed')
ax.set(title=f'Original saved 96-step issue {origin}', xlabel='Target timestamp', ylabel='Combined demand (MW)')
ax.legend(ncol=3, frameon=False, fontsize=8)
plt.show()""")
md("""## Relative station error, aggregate error and cancellation

Both WAPE calculations use the identical set of issue/lead rows. Station-pooled WAPE uses the absolute station actuals separately. Aggregate WAPE takes the absolute value after summing demand. Cancellation is one minus aggregate absolute error divided by the sum of station absolute errors.""")
code("""rows = []
for m in MODELS:
    a = actual_by_station[common]
    e = predicted_by_station[m][common] - a
    station_absolute_error = np.abs(e).sum()
    aggregate_absolute_error = np.abs(forecast[m][common] - actual[common]).sum()
    rows.append({'model': LABEL[m], 'station_pooled_wape_pct': 100 * station_absolute_error / np.abs(a).sum(),
                 'aggregate_wape_pct': 100 * aggregate_absolute_error / np.abs(actual[common]).sum(),
                 'cancellation_ratio': 1 - aggregate_absolute_error / station_absolute_error})
display(pd.DataFrame(rows).round(4))""")
md("""## Coincident peak of the combined load

Peak demand is the maximum of the already aggregated curve. The maximum of each station is never taken before summing. Analysing peak timing requires a complete matched curve.""")
code("""peak_rows = []
for m in MODELS:
    p = forecast[m]
    row = {'model': LABEL[m], **peaks(actual[None], p[None], common[None])}
    if common.all():
        row.update(actual_peak_mw=actual.max(), predicted_peak_mw=p.max(),
                   actual_peak_time=timestamps[actual.argmax()], predicted_peak_time=timestamps[p.argmax()])
    peak_rows.append(row)
display(pd.DataFrame(peak_rows).round(3))""")
md("""## Full FY2025 evidence and the Monday extension

The main tables use all original valid issues. The additional Monday midnight demonstration is kept separate. Large station archives remain in the original workspaces. The complete aggregated forecast archive, when copied next to this notebook, can be opened below.""")
code("""full = pd.read_csv(tables / 'aggregated_horizon_metrics.csv')
display(full[['model', 'horizon_steps', 'scored_points', 'mae_mw', 'wape_pct', 'peak_magnitude_mae_mw']].round(3))
monday = pd.read_csv(tables / 'monday_demonstration_metrics.csv')
display(monday[['model', 'issue', 'demonstration_mode', 'scored_points', 'mae_mw', 'wape_pct']].round(3))
archive = root / 'aggregated_forecast_predictions.npz'
if archive.exists():
    with np.load(archive, allow_pickle=False) as z:
        for horizon in (4, 96, 672):
            key = f'fy2025_h{horizon}__'
            print(horizon, z[key + 'predicted_mw'].shape, z[key + 'matched_all_13'].sum())""")

spec=dict(cells=cells,metadata=dict(kernelspec=dict(display_name='Python 3',language='python',name='python3'),
            language_info=dict(name='python',file_extension='.py')),nbformat=4,nbformat_minor=5)
(ROOT/'LUMEN_Aggregated_Demand_Forecasting.ipynb').write_text(json.dumps(spec,indent=1,ensure_ascii=False),encoding='utf8')
print('Wrote notebook',flush=True)

