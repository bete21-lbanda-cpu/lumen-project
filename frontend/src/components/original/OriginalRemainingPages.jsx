import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api, { safeDemoMode } from "../../api/api";
import AggregateForecastPanel from "./AggregateForecastPanel";
import ForecastActualReplayPanel from "./ForecastActualReplayPanel";
import stage4Evaluation from "./stage4Evaluation.json";
import { downloadCachedForecasts, downloadModelPerformance, readPrintForecasts, useCachedForecasts } from "./forecastCsv";
import "./OriginalRemainingPages.css";

const fmt = (value, digits = 2) => value == null || !Number.isFinite(Number(value)) ? "—" : Number(value).toFixed(digits);
const when = (value) => {
  if (!value) return "Unavailable";
  const text = String(value).replace("T", " ");
  return text.endsWith("Z") ? `${text.slice(0, -1)} UTC` : text;
};
function Intro({ icon, eyebrow, title, description, badge }) { return <section className="od-page-intro"><div><p className="od-eyebrow"><i className={`bi ${icon}`} /> {eyebrow}</p><h2>{title}</h2><p>{description}</p></div><span className="od-badge od-badge-muted">{badge}</span></section>; }
function Card({ icon, title, meta, children, className = "" }) { return <section className={`od-card od2-card ${className}`}><div className="od2-card-head"><h3><i className={`bi ${icon}`} /> {title}</h3>{meta && <span>{meta}</span>}</div><div className="od2-card-body">{children}</div></section>; }
function Kpi({ title, value, unit, foot, icon }) { return <article className="od-card od-kpi"><div className="od-kpi-head"><span>{title}</span><i className={`bi ${icon}`} /></div><strong className="od-kpi-value">{value}{value !== "—" && unit && <small> {unit}</small>}</strong><div className="od-kpi-foot">{foot}</div></article>; }
function Notice({ message }) { return message && <div className="od-error" role="alert">{message}</div>; }
function Read({ path, children }) {
  const [state, setState] = useState({ loading: true, data: null, error: "" });
  useEffect(() => { let active = true; api.get(path).then((response) => { if (active) setState({ loading: false, data: response.data, error: "" }); }).catch((error) => { if (active) setState({ loading: false, data: null, error: `Read failed (${error.response?.status || error.code || "network"}).` }); }); return () => { active = false; }; }, [path]);
  return children(state);
}
const timeZoneSuffix = /(?:Z|[+-]\d{2}:?\d{2})$/;
const compactTime = (value) => when(value).replace(/(\d{2}:\d{2}):00(?:\.0+)?(?=\s|[+-]|$)/, "$1");

function stationSeries(rows) {
  const streams = new Set(rows.map((row) => JSON.stringify([row.substation_name, row.feeder_name, row.source])));
  const timeKinds = new Set(rows.map((row) => timeZoneSuffix.test(row.timestamp)));
  if (streams.size !== 1 || timeKinds.size !== 1 || rows.some((row) => !row.substation_name || !row.feeder_name || !row.source)) return [];
  const points = rows.map((row) => ({
    time: row.timestamp,
    instant: Date.parse(timeZoneSuffix.test(row.timestamp) ? row.timestamp : row.timestamp + "Z"),
    value: row.demand_mw,
  }));
  if (points.some((point) => !Number.isFinite(point.instant) || !Number.isFinite(point.value))) return [];
  if (new Set(points.map((point) => point.instant)).size !== points.length) return [];
  return points.sort((left, right) => left.instant - right.instant);
}
function Trend({ data }) {
  if (data.length < 2) return <div className="od-empty">A curve requires at least two distinct timestamps from one station, feeder and source on this page. See the records below.</div>;
  return <div className="od-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={data}>
    <CartesianGrid vertical={false} stroke="#2d3748" strokeDasharray="3 3" />
    <XAxis dataKey="instant" type="number" domain={["dataMin", "dataMax"]} ticks={data.filter((_, index) => index % Math.ceil(data.length / 5) === 0).map((point) => point.instant)} tickFormatter={(instant) => compactTime(data.find((point) => point.instant === instant)?.time).slice(5)} stroke="#9ca3af" />
    <YAxis unit=" MW" width={70} stroke="#9ca3af" />
    <Tooltip labelFormatter={(instant) => when(data.find((point) => point.instant === instant)?.time)} formatter={(value) => [fmt(value) + " MW", "Saved demand"]} />
    <Line dataKey="value" stroke="#65d8b0" strokeWidth={2} dot={false} animationDuration={420} />
  </LineChart></ResponsiveContainer></div>;
}
function ComparisonTrend({ rows }) {
  const data = rows.map((row) => ({ time: row.forecast_time, actual: Number(row.actual_mw), predicted: Number(row.predicted_mw) })).filter((row) => row.time && Number.isFinite(row.actual) && Number.isFinite(row.predicted));
  if (!data.length) return <div className="od-empty">No matched actual and forecast values available.</div>;
  return <div className="od-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={data}><CartesianGrid stroke="#2d3748" strokeDasharray="3 3" /><XAxis dataKey="time" tickFormatter={(v) => String(v).slice(5, 16)} stroke="#9ca3af" /><YAxis stroke="#9ca3af" /><Tooltip contentStyle={{ background: "#161b22", borderColor: "#2d3748" }} /><Line dataKey="actual" name="Actual MW" stroke="#65d8b0" strokeWidth={2} dot={false} animationDuration={420} /><Line dataKey="predicted" name="Forecast MW" stroke="#60a5fa" strokeWidth={2} strokeDasharray="5 3" dot={false} /></LineChart></ResponsiveContainer></div>;
}
const PAGE_SIZE = 50;
export function OriginalHistorical() {
  const [draft, setDraft] = useState({ substation: "", start: "", end: "" });
  const [filter, setFilter] = useState(draft);
  const [page, setPage] = useState(0);
  const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(page * PAGE_SIZE) });
  if (filter.substation) params.set("substation_id", filter.substation);
  if (filter.start) params.set("start_time", `${filter.start}T00:00:00`);
  if (filter.end) params.set("end_time", `${filter.end}T23:59:59`);
  const path = `/demand-data/page?${params}`;
  return <>
    <Intro icon="bi-clock-history" eyebrow="Historical demand archive" title="Historical Data" description="Saved PostgreSQL observations with source timestamps and station filters." badge="Saved historical data" />
    <Read path="/substations/?metadata_only=true">{({ data: stations }) => <Read key={path} path={path}>{({ loading, data, error }) => {
      const rows = data?.items || [];
      const values = rows.map((row) => row.demand_mw).filter(Number.isFinite);
      const peak = values.length ? rows.find((row) => Number(row.demand_mw) === Math.max(...values)) : null;
      return <>
        <Notice message={error} />
        <section className="od-kpis"><Kpi title="Records" value={rows.length ? `${page * PAGE_SIZE + 1}–${page * PAGE_SIZE + rows.length}` : "—"} foot="Current bounded page" icon="bi-database" /><Kpi title="Sampling Interval" value="—" foot="Varies by source; not inferred" icon="bi-stopwatch" /><Kpi title="Date Range" value={filter.start || filter.end ? `${filter.start || "…"} to ${filter.end || "…"}` : "All dates"} foot="Selected period" icon="bi-calendar-range" /><Kpi title="Dataset Status" value={loading ? "Loading" : error ? "Error" : "Saved"} foot="PostgreSQL observations" icon="bi-check2-circle" /></section>
        <Card icon="bi-funnel" title="Historical Data Filters" meta="Server-side filters"><form className="od2-filter-grid" onSubmit={(e) => { e.preventDefault(); setPage(0); setFilter(draft); }}><label>Substation or Dataset Scope<select value={draft.substation} onChange={(e) => setDraft({ ...draft, substation: e.target.value })}><option value="">All substations</option>{Array.isArray(stations) && stations.map((station) => <option key={station.substation_id} value={station.substation_id}>{station.name}</option>)}</select></label><label>Start Date<input type="date" value={draft.start} onChange={(e) => setDraft({ ...draft, start: e.target.value })} /></label><label>End Date<input type="date" value={draft.end} onChange={(e) => setDraft({ ...draft, end: e.target.value })} /></label><div className="od2-actions"><button className="od2-primary" type="submit">Apply Filter</button><button type="button" onClick={() => { setDraft({ substation: "", start: "", end: "" }); setFilter({ substation: "", start: "", end: "" }); setPage(0); }}>Reset</button></div></form></Card>
        <div className="od2-section-label"><h3><i className="bi bi-bar-chart-line" /> Load Summary</h3><span>Current page only · MW</span></div>
        <section className="od2-four"><Kpi title="Minimum Load" value={values.length ? fmt(Math.min(...values)) : "—"} unit="MW" foot="Within current page" icon="bi-arrow-down-right" /><Kpi title="Average Load" value={values.length ? fmt(values.reduce((a, b) => a + b, 0) / values.length) : "—"} unit="MW" foot="Within current page" icon="bi-dash-lg" /><Kpi title="Maximum Load" value={values.length ? fmt(Math.max(...values)) : "—"} unit="MW" foot="Within current page" icon="bi-arrow-up-right" /><Kpi title="Peak Time" value={peak ? <time className="historical-peak" title={when(peak.timestamp)}>{compactTime(peak.timestamp)}</time> : "—"} foot="Within current page" icon="bi-clock" /></section>
        {filter.substation && <Card icon="bi-graph-up" title="Historical Load Trend" meta="Current page · single feeder and source"><Trend data={stationSeries(rows)} /></Card>}
        <Card icon="bi-table" title="Historical Load Records" meta="Newest first · offset shown when supplied"><div className="od-table-wrap historical-table"><table className="od-table"><thead><tr><th>Source timestamp</th><th>Substation</th><th>Feeder</th><th>Demand</th><th>Source</th><th>Validation</th></tr></thead><tbody>{rows.length ? rows.map((row) => <tr key={row.reading_id}><td title={when(row.timestamp)}>{compactTime(row.timestamp)}</td><td>{row.substation_name}</td><td>{row.feeder_name}</td><td>{fmt(row.demand_mw, 3)} MW</td><td>{row.source}</td><td>{row.validation_status}</td></tr>) : <tr><td colSpan="6">{loading ? "Loading saved observations…" : "No records match these filters."}</td></tr>}</tbody></table></div><div className="od2-pager"><span>Page {page + 1} · up to {PAGE_SIZE} rows</span><div><button disabled={!page || loading} onClick={() => setPage(page - 1)}>Previous</button><button disabled={!data?.has_more || loading} onClick={() => setPage(page + 1)}>Next</button></div></div></Card>
      </>;
    }}</Read>}</Read>
  </>;
}

const forecastTabs = ["Demand Outlook", "Forecast Replay", "Forecast Analysis"];
const horizonLabel = (value) => ({ next_hour: "Hour ahead", next_day: "Day ahead", next_week: "Week ahead" }[value] || value);

export function OriginalForecasting({ active = true, onNavigate }) {
  const [tab, setTab] = useState(0);
  const [replayVisited, setReplayVisited] = useState(false);
  const [legacyOpen, setLegacyOpen] = useState(false);
  const [analysis, setAnalysis] = useState(null);
  function select(index) {
    setTab(index);
    if (index === 1) setReplayVisited(true);
  }
  return <div className="lumen-outlook">
    <Intro icon="bi-graph-up-arrow" eyebrow="Demand forecasting" title="Demand Outlook" description="Historical short-term demand forecasts · Ausgrid publisher-local time." badge="Selected Ausgrid inventory" />
    <div className="lumen-segments lumen-tabs" role="tablist" aria-label="Forecast workspaces" style={{ "--selected-index": tab }}>
      {forecastTabs.map((label, i) => <button type="button" id={`forecast-tab-${i}`} key={label} role="tab" aria-selected={tab === i} aria-controls={`forecast-view-${i}`} tabIndex={tab === i ? 0 : -1} onClick={() => select(i)} onKeyDown={(event) => {
        let target = { ArrowRight: (i + 1) % 3, ArrowLeft: (i + 2) % 3, Home: 0, End: 2 }[event.key];
        if (target === undefined) return;
        event.preventDefault();
        select(target);
        document.getElementById(`forecast-tab-${target}`)?.focus();
      }}>{label}</button>)}
    </div>
    <section id="forecast-view-0" role="tabpanel" aria-labelledby="forecast-tab-0" hidden={tab !== 0}><AggregateForecastPanel /></section>
    <section id="forecast-view-1" role="tabpanel" aria-labelledby="forecast-tab-1" hidden={tab !== 1}>
      {replayVisited && <ForecastActualReplayPanel activeTab={active && tab === 1} onAnalysis={setAnalysis} />}
    </section>
    <section id="forecast-view-2" role="tabpanel" aria-labelledby="forecast-tab-2" hidden={tab !== 2}>
      <Card icon="bi-bar-chart" title="Historical Forecast Comparison" meta="Revealed, valid observation pairs">
        {analysis ? <>
          <p>{analysis.scope} · {horizonLabel(analysis.horizon)} · {analysis.model || "Unavailable"}{analysis.selection === "alternative" ? ` fallback for ${analysis.requested}` : ""} · Issue {when(analysis.issue)}</p>
          <div className="od2-four">
            <Kpi title="MAE" value={fmt(analysis.metrics.mae, 3)} unit="MW" foot={`${analysis.metrics.valid} valid pairs`} />
            <Kpi title="RMSE" value={fmt(analysis.metrics.rmse, 3)} unit="MW" foot="Matched intervals" />
            <Kpi title="MAPE" value={fmt(analysis.metrics.mape, 3)} unit="%" foot="Nonzero actuals" />
            <Kpi title="Mean deviation" value={fmt(analysis.deviation, 3)} unit="MW" foot="Forecast minus actual" />
          </div>
          <p className="od-muted">Peaks within those matched intervals · Forecast {fmt(analysis.forecastPeak.forecast_mw, 3)} MW at {when(analysis.forecastPeak.target_timestamp)} · Actual {fmt(analysis.actualPeak.actual_mw, 3)} MW at {when(analysis.actualPeak.target_timestamp)}</p>
        </> : <p className="od-empty">Reveal valid actual observations in Forecast Replay to see the comparison.</p>}
        <button className="od2-secondary" onClick={() => onNavigate("performance")}>Open Model Performance</button>
      </Card>
      <details className="lumen-legacy" onToggle={(event) => setLegacyOpen(event.currentTarget.open)}>
        <summary>Saved legacy LSTM results</summary>
        {legacyOpen && <LegacyForecastResults />}
      </details>
    </section>
  </div>;
}

function LegacyForecastResults() { return <Read path="/system-forecasts/latest">{({ loading, data: forecast, error }) => <Read path="/forecast-evaluation/">{({ data: evaluation }) => <>
  <div className="od2-section-label"><h3>Saved Legacy LSTM Results</h3><span>Separate historical model output</span></div>
  <Notice message={error && !loading ? error : ""} />
  <Card icon="bi-graph-up" title="Actual vs Forecast Load" meta="Matched historical LSTM observations"><ComparisonTrend rows={evaluation?.results?.slice(-24) || []} /></Card>
  <Card icon="bi-table" title="Forecast Table" meta="Latest saved result"><div className="od-table-wrap"><table className="od-table"><thead><tr><th>Target time</th><th>Model version</th><th>Input end</th><th>Predicted demand</th><th>Generated</th></tr></thead><tbody>{forecast ? <tr><td>{when(forecast.forecast_time)}</td><td>{forecast.model_version}</td><td>{when(forecast.input_end_time)}</td><td>{fmt(forecast.predicted_demand_mw)} MW</td><td>{when(forecast.generated_at)}</td></tr> : <tr><td colSpan="5">{loading ? "Loading saved forecast…" : "No saved forecast available."}</td></tr>}</tbody></table></div></Card>
  <div className="od-note">The LSTM chart and table show saved historical results.</div>
</>}</Read>}</Read>; }

const evaluationHorizons = [[4, "Hour ahead"], [96, "Day ahead"], [672, "Week ahead"]];
export function OriginalPerformance() {
  const [scope, setScope] = useState("station");
  return <>
    <Intro icon="bi-cpu" eyebrow="Model evaluation" title="Model Performance" description="Held-out FY2025 Ausgrid demand · archived Stage 4 evaluation." badge="Stage 4" />
    <div className="od2-actions" role="group" aria-label="Evaluation scope">
      <button className="od2-secondary" aria-pressed={scope === "station"} onClick={() => setScope("station")}>Station-level</button>
      <button className="od2-secondary" aria-pressed={scope === "aggregate"} onClick={() => setScope("aggregate")}>31-station aggregate</button>
    </div>
    <Card icon="bi-clipboard-data" title={scope === "station" ? "Pooled individual station predictions" : "Selected 31-station aggregate predictions"}
      meta={scope === "station" ? "Observed station points · common ten-model panel" : "Matched aggregate points · common 13-method panel"}>
      <div className="od-table-wrap"><table className="od-table"><thead><tr><th>Horizon</th><th>Model</th><th>Role</th><th>Scored points</th><th>MAE (MW)</th><th>RMSE (MW)</th><th>MAPE (%)</th></tr></thead>
        <tbody>{evaluationHorizons.flatMap(([steps, label]) => stage4Evaluation[scope][steps].map((row) => <tr key={steps + row.model}>
          <td>{label}</td><td>{row.model}</td><td>{row.role}</td><td>{row.pairs.toLocaleString()}</td><td>{fmt(row.mae, 3)}</td><td>{fmt(row.rmse, 3)}</td><td>{fmt(row.mape, 3)}</td>
        </tr>))}</tbody></table></div>
      <p className="od-muted">MAPE uses the archived evaluation’s positive-actual subset. Station and aggregate errors use different scoring populations.</p>
      {scope === "station" && <p className="od-muted">Comparable standalone naive metrics are shown in the aggregate panel where the archive provides them.</p>}
    </Card>
  </>;
}

export function OriginalReports() {
  const available = useCachedForecasts();
  const summary = readPrintForecasts();
  return <>
    <Intro icon="bi-file-earmark-spreadsheet" eyebrow="Reports" title="Reports" description="Export cached aggregate forecasts and archived Stage 4 evaluation results." badge="CSV · A4" />
    <Card icon="bi-download" title="Cached forecast export">
      <p className="od-muted">Includes issue time, target time, predicted demand in MW, horizon, station scope and actual model. Timestamps use the Ausgrid publisher clock.</p>
      {available ? <button className="od2-primary" onClick={downloadCachedForecasts}>Download forecast CSV</button> : <p>Open Home and let a forecast finish to enable export.</p>}
    </Card>
    <Card icon="bi-download" title="Model performance export">
      <p className="od-muted">Archived FY2025 Ausgrid evaluation. Each row identifies its horizon, model, evaluation scope and number of scored points.</p>
      <button className="od2-primary" onClick={downloadModelPerformance}>Download model performance CSV</button>
    </Card>
    <Card icon="bi-printer" title="A4 forecast summary">
      {summary.length === 3 ? <button className="od2-secondary" onClick={() => window.print()}>Print summary / Save as PDF</button>
        : <p>Let all three Home forecasts finish for the same issue time to enable printing.</p>}
    </Card>
    {summary.length === 3 && <article className="lumen-print-report">
      <header><strong>LUMEN Control Room</strong><h1>Historical Forecast Summary</h1></header>
      <p>{summary[0].scope} · Issued {when(summary[0].issue_timestamp)} Ausgrid publisher-local time</p>
      <table><thead><tr><th>Horizon</th><th>Peak MW</th><th>Peak time</th><th>Actual model</th></tr></thead><tbody>
        {summary.map((result, index) => <tr key={result.horizon}><td>{evaluationHorizons[index][1]}</td><td>{fmt(result.peak.forecast_mw, 3)}</td><td>{when(result.peak.target_timestamp)}</td><td>{result.model}</td></tr>)}
      </tbody></table>
      <h2>Archived FY2025 aggregate evaluation</h2>
      <p>Matched aggregate points for the corresponding model and horizon. These metrics describe the held-out evaluation dataset.</p>
      <table><thead><tr><th>Horizon</th><th>Model</th><th>MAE (MW)</th><th>RMSE (MW)</th><th>MAPE (%)</th></tr></thead><tbody>
        {summary.map((result, index) => {
          const [steps, label] = evaluationHorizons[index];
          const metrics = stage4Evaluation.aggregate[steps].find((row) => row.model === result.model);
          return <tr key={result.horizon}><td>{label}</td><td>{result.model}</td><td>{fmt(metrics?.mae, 3)}</td><td>{fmt(metrics?.rmse, 3)}</td><td>{fmt(metrics?.mape, 3)}</td></tr>;
        })}
      </tbody></table>
    </article>}
  </>;
}

export function OriginalSettings({ onLogout }) {
  return <>
    <Intro icon="bi-info-circle" eyebrow="System information" title="Settings" description="LUMEN application and access details." badge={safeDemoMode ? "Local presentation" : "Authenticated"} />
    <Card icon="bi-info-square" title="System Information">
      <dl className="od-details">
        <div className="od-detail"><dt>Application</dt><dd>LUMEN Control Room</dd></div>
        <div className="od-detail"><dt>Data services</dt><dd>FastAPI · PostgreSQL</dd></div>
        <div className="od-detail"><dt>Demand unit</dt><dd>MW</dd></div>
        <div className="od-detail"><dt>Historical forecast clock</dt><dd>Ausgrid publisher local</dd></div>
      </dl>
      {!safeDemoMode && <button className="od2-secondary" onClick={onLogout}>Sign out</button>}
    </Card>
  </>;
}
