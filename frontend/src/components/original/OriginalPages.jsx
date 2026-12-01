import { acquisitionHealthUrl } from "../../api/api";
import { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api from "../../api/api";
import ReplayStatusPanel from "../ReplayStatusPanel";
import CitySouthMonitoring from "./CitySouthMonitoring";
import { aggregateForecastUpdateEvent, readAggregateForecastSummary } from "./forecastSummary";
import "./OriginalHome.css";

function useReads(paths) {
  const [result, setResult] = useState({ loading: true, data: {}, errors: {} });
  useEffect(() => {
    let alive = true;
    const read = async () => {
      const settled = await Promise.allSettled(paths.map(([, path]) => api.get(path)));
      if (!alive) return;
      const data = {}, errors = {};
      settled.forEach((item, index) => {
        const key = paths[index][0];
        if (item.status === "fulfilled") data[key] = item.value.data;
        else errors[key] = item.reason.response?.status || item.reason.code || "network error";
      });
      setResult({ loading: false, data, errors });
    };
    read();
    return () => { alive = false; };
  }, [paths]);
  return result;
}

function Intro({ eyebrow, title, description, status }) {
  return <section className="od-page-intro"><div><p className="od-eyebrow">{eyebrow}</p><h2>{title}</h2><p>{description}</p></div><span className="od-badge od-badge-muted">{status}</span></section>;
}
function Kpi({ title, value, unit, foot, icon }) {
  return <article className="od-card od-kpi"><div className="od-kpi-head"><span>{title}</span><i className={`bi ${icon}`} /></div><strong className="od-kpi-value">{value} {unit && value !== "—" && <small>{unit}</small>}</strong><div className="od-kpi-foot">{foot}</div></article>;
}
function Card({ title, subtitle, icon, children }) {
  return <section className="od-card"><div className="od-card-head"><div><h3><i className={`bi ${icon}`} /> {title}</h3>{subtitle && <p>{subtitle}</p>}</div></div>{children}</section>;
}
function Errors({ errors }) {
  const entries = Object.entries(errors);
  return entries.length ? <div className="od-error" role="alert">Data read unavailable: {entries.map(([name, status]) => `${name} (${status})`).join(", ")}. Reload to retry.</div> : null;
}
function n(value, digits = 1) { const parsed = Number(value); return value == null || !Number.isFinite(parsed) ? "—" : parsed.toFixed(digits); }
function stamp(value) { if (!value) return "Unavailable"; const date = new Date(value); return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString(); }
function sourceStamp(value) { return typeof value === "string" && value ? value.replace("T", " ") : "Unavailable"; }
function DemandChart({ rows, dataKey = "demand_mw" }) {
  if (!rows?.length) return <div className="od-chart lumen-home-chart"><div className="od-empty">No verified chart data available.</div></div>;
  const chart = rows.map((row) => ({ time: row.source_timestamp || row.timestamp, value: row[dataKey] != null && Number.isFinite(Number(row[dataKey])) ? Number(row[dataKey]) : null })).filter((row) => row.time);
  return <div className="od-chart lumen-home-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={chart}><CartesianGrid vertical={false} stroke="#2d3748" strokeDasharray="3 3" /><XAxis dataKey="time" stroke="#94a3b8" minTickGap={22} tickFormatter={(v) => sourceStamp(v).slice(5, 16)} /><YAxis stroke="#94a3b8" /><Tooltip labelFormatter={sourceStamp} formatter={(value) => [value == null ? "Unavailable" : `${n(value, 2)} MW`, "Legacy historical replay"]} contentStyle={{ background: "#161b22", borderColor: "#2d3748" }} /><Line isAnimationActive={false} dataKey="value" stroke="#00a651" strokeWidth={2} dot={false} connectNulls={false} name="Legacy historical replay (MW)" /></LineChart></ResponsiveContainer></div>;
}

const homePaths = [["replay", "/historical-replay/recent?limit=24"], ["acquisition", "/api/image-acquisitions/latest?substation_id=11"], ["session", "/api/replay/latest-completed"]];
export function OriginalHome({ onNavigate }) {
  const { loading, data, errors } = useReads(homePaths);
  const [aggregate, setAggregate] = useState(readAggregateForecastSummary);
  const [health, setHealth] = useState("unknown");
  useEffect(() => {
    const stop = new AbortController();
    async function refreshHealth() {
      try {
        const response = await fetch(acquisitionHealthUrl, {
          cache: "no-store", signal: AbortSignal.any([stop.signal, AbortSignal.timeout(2800)]),
        });
        const status = response.ok ? (await response.json()).status : null;
        if (!stop.signal.aborted) setHealth(["healthy", "warning", "fault"].includes(status) ? status : "unknown");
      } catch {
        if (!stop.signal.aborted) setHealth("unknown");
      }
    }
    void refreshHealth();
    const timer = setInterval(refreshHealth, 3000);
    return () => { clearInterval(timer); stop.abort(); };
  }, []);
  useEffect(() => {
    const refresh = () => setAggregate(readAggregateForecastSummary());
    window.addEventListener(aggregateForecastUpdateEvent(), refresh);
    return () => window.removeEventListener(aggregateForecastUpdateEvent(), refresh);
  }, []);
  const replay = Array.isArray(data.replay) ? data.replay : [];
  const acquisition = data.acquisition?.measurement;
  const interval = data.session?.current_interval;
  const aggregatePeak = aggregate?.status === "complete" ? aggregate.peak : null;
  return <>
    <Intro eyebrow="▦  System overview" title="Network Intelligence" description="Demand monitoring and short-term load forecasting." status="Historical Ausgrid dataset · physical acquisition demonstration" />
    <Errors errors={errors} />
    <section className="od-kpis" aria-label="Operational key performance indicators">
      <Kpi title="Selected substations" value="31" foot="30 historical replay stations and one physical acquisition demonstrator" icon="bi-clock-history" />
      <Kpi title="Latest aggregate forecast peak" value={aggregatePeak ? n(aggregatePeak.demand_mw, 2) : aggregate ? "Unavailable" : "Not generated"} unit={aggregatePeak ? "MW" : null} foot={aggregate ? `${aggregate.valid_station_count}/${aggregate.expected_station_count} eligible · ${aggregate.model || "Model unavailable"} · ${sourceStamp(aggregatePeak?.target_timestamp || aggregate.issue_timestamp)}` : "Generate explicitly in Forecasting · browser session only"} icon="bi-graph-up-arrow" />
      <Kpi title="City South acquisition" value={acquisition ? n(acquisition.demand_mw, 2) : loading ? "Loading" : "Unavailable"} unit={acquisition ? "MW" : null} foot={`Acquisition ${health} · ${acquisition ? "latest accepted OCR" : "no accepted reading available"}`} icon="bi-camera" />
      <Kpi title="Historical aggregate demand" value="Unavailable" foot="No complete selected-station historical series through the dashboard API" icon="bi-sliders" />
    </section>
    <div className="od-grid-2">
      <Card title="Legacy Historical Demand · MW" subtitle="Saved replay series, separate from the selected 31-station aggregate" icon="bi-graph-up"><DemandChart rows={replay} /></Card>
      <Card title="Substation Operations" subtitle="Last completed replay interval" icon="bi-activity"><div className="od-details"><div className="od-detail"><span>Replay state</span><strong>{data.session?.status || (loading ? "Loading" : "Unavailable")}</strong></div><div className="od-detail"><span>Accepted simulated SCADA path</span><strong>{interval?.accepted_stations == null ? "Unavailable" : `${interval.accepted_stations}/31`}</strong></div><div className="od-detail"><span>City South replay state</span><strong>{interval?.city_south_status?.replaceAll("_", " ") || "Unavailable"}</strong></div><div className="od-detail"><span>Historical source label</span><strong>{sourceStamp(data.session?.current_source_timestamp)}</strong></div></div><div className="od-home-actions"><button className="od2-secondary" onClick={() => onNavigate("forecasts")}>Open Demand Outlook</button><button className="od2-secondary" onClick={() => onNavigate("ocr-monitoring")}>Open Substation Monitoring</button></div></Card>
    </div>
    <section className="od-card lumen-model-strip" aria-label="Forecast model configuration">
      <h3>Forecasting models</h3>
      <span>Hour ahead <strong>SARIMAX</strong></span>
      <span>Day ahead <strong>XGBoost</strong></span>
      <span>Week ahead <strong>XGBoost</strong></span>
    </section>
  </>;
}

const monitorPaths = [["session", "/api/replay/active"], ["substations", "/substations/?metadata_only=true"], ["ocr", "/api/ocr/readings?limit=4"]];
export function OriginalMonitoring() {
  const { loading, data, errors } = useReads(monitorPaths);
  const [selected, setSelected] = useState("City South 132_11kV");
  const substations = Array.isArray(data.substations) ? data.substations : [];
  const session = data.session;
  const capture = session?.latest_capture;
  const city = selected === "City South 132_11kV";
  if (city) return <>
    <div className="od-city-toolbar">
      <label>Substation <select value={selected} onChange={(event) => setSelected(event.target.value)}>
        {substations.length ? substations.map((s) => <option key={s.substation_id}>{s.name}</option>)
          : <option>City South 132_11kV</option>}
      </select></label>
      <details><summary>Historical SCADA replay</summary><ReplayStatusPanel /></details>
    </div>
    <CitySouthMonitoring />
  </>;
  return <>
    <Intro eyebrow="◉  Live monitoring" title="Live Monitoring" description="IoT meter monitoring and acquisition status for the selected substation." status="Live hardware unverified" />
    <Errors errors={errors} />
    <Card title="Select Substation" subtitle="Monitoring scope" icon="bi-diagram-3"><div className="od-filters"><label>Substation<select value={selected} onChange={(event) => setSelected(event.target.value)}>{substations.length ? substations.map((s) => <option key={s.substation_id}>{s.name}</option>) : <option>City South 132_11kV</option>}</select></label></div><div className="od-split" style={{ marginTop: 16 }}><div><span>Selected Substation</span><strong>{selected}</strong></div><div><span>Integration Status</span><strong>{city ? "Image-based monitoring configured" : "Camera not deployed or unverified"}</strong></div></div></Card>
    <section className="od-kpis"><Kpi title="ESP32-CAM" value="—" foot="No verified heartbeat" icon="bi-camera" /><Kpi title="OCR Engine" value={capture?.validation_status || "—"} foot="No verified live OCR run" icon="bi-textarea-t" /><Kpi title="Wi-Fi Connection" value="—" foot="Device network unverified" icon="bi-wifi" /><Kpi title="Last Capture" value={capture ? `#${capture.id}` : "—"} foot={capture ? stamp(capture.captured_at) : "No replay capture image"} icon="bi-clock-history" /></section>
    <div className="od-grid-equal"><Card title="Current Energy Reading" subtitle="Cumulative meter value" icon="bi-speedometer2"><div className="od-empty">Cumulative kWh reading unavailable. Saved OCR demand in MW is a different measurement.</div></Card><Card title="Live Meter Camera" subtitle="ESP32-CAM feed" icon="bi-camera-video"><div className="od-empty"><div><i className="bi bi-camera-video-off" /> <strong>Live stream unavailable</strong><p>No camera stream or heartbeat has been verified.</p></div></div></Card></div>
    <div className="od-grid-equal"><Card title="OCR Result" subtitle="Latest extraction" icon="bi-card-text"><div className="od-details"><div className="od-detail"><span>Detected text</span><strong>{capture?.raw_ocr_text || "Unavailable"}</strong></div><div className="od-detail"><span>Demand reading</span><strong>{capture?.demand_mw == null ? "Unavailable" : `${n(capture.demand_mw)} MW`}</strong></div><div className="od-detail"><span>Validation status</span><strong>{capture?.validation_status || "No capture"}</strong></div></div></Card><Card title="Device Status" subtitle="Acquisition pipeline" icon="bi-hdd-network"><div className="od-details"><div className="od-detail"><span>Historical replay</span><strong>{session?.status || (loading ? "Loading…" : "Unavailable")}</strong></div><div className="od-detail"><span>SCADA path</span><strong>{session?.current_interval?.accepted_stations ?? "—"}/31 simulated stations</strong></div><div className="od-detail"><span>City South</span><strong>{session?.current_interval?.city_south_status || "Unavailable"}</strong></div></div></Card></div>
    <ReplayStatusPanel />
  </>;
}

const acquisitionPaths = [["session", "/api/replay/latest-completed"], ["ocr", "/api/ocr/readings?limit=100"]];
export function OriginalAcquisition() {
  const { loading, data, errors } = useReads(acquisitionPaths);
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const ocr = Array.isArray(data.ocr) ? data.ocr : [];
  const filtered = ocr.filter((row) => (!start || row.timestamp.slice(0, 10) >= start) && (!end || row.timestamp.slice(0, 10) <= end));
  const latest = filtered[0];
  const session = data.session;
  return <>
    <Intro eyebrow="⇩  Data acquisition" title="Data Acquisition" description="Verified saved OCR demand readings and historical replay acquisition status." status="Read only · MW demand" />
    <Errors errors={errors} />
    <section className="od-kpis"><Kpi title="Latest OCR Demand" value={latest ? n(latest.demand_mw, 2) : "—"} unit="MW" foot="Saved operational OCR row" icon="bi-speedometer2" /><Kpi title="OCR Rows Saved" value={ocr.length || (loading ? "…" : "0")} foot="City South operational table" icon="bi-images" /><Kpi title="Simulated SCADA" value={session?.current_interval?.accepted_stations ?? "—"} unit="/ 31" foot="Completed replay final interval" icon="bi-check2-circle" /><Kpi title="Image Captures" value="—" foot="None verified for completed replay" icon="bi-camera" /></section>
    <Card title="Acquisition Filters" subtitle="Local view filters" icon="bi-funnel"><div className="od-filters"><label>Substation<select value="City South 132_11kV" disabled><option>City South 132_11kV</option></select></label><label>Start Date<input type="date" value={start} onChange={(e) => setStart(e.target.value)} /></label><label>End Date<input type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></label><label>Validation Status<select value="saved" disabled><option value="saved">Saved OCR rows</option></select></label></div></Card>
    <Card title="Selected Substation Information" subtitle="Acquisition scope" icon="bi-diagram-3"><div className="od-split"><div><span>Selected Substation</span><strong>City South 132_11kV</strong></div><div><span>Integration Status</span><strong>{session?.current_interval?.city_south_status || "Unavailable"}</strong></div><div><span>Historical Source Time</span><strong>{stamp(session?.current_source_timestamp)}</strong></div><div><span>Session Status</span><strong>{session?.status || "Unavailable"}</strong></div></div></Card>
    <div className="od-grid-equal"><Card title="Acquisition Summary" icon="bi-clipboard-data"><div className="od-details"><div className="od-detail"><span>Saved OCR demand rows in view</span><strong>{filtered.length}</strong></div><div className="od-detail"><span>Latest demand</span><strong>{latest ? `${n(latest.demand_mw, 2)} MW` : "Unavailable"}</strong></div><div className="od-detail"><span>Cumulative energy</span><strong>Unavailable (kWh)</strong></div></div></Card><Card title="Acquired Meter Readings" subtitle="Saved OCR demand in MW, not cumulative energy" icon="bi-graph-up"><DemandChart rows={[...filtered].reverse()} /></Card></div>
    <Card title="Acquisition Records" subtitle="Verified saved operational OCR rows" icon="bi-table"><div className="od-table-wrap"><table className="od-table"><thead><tr><th>Record ID</th><th>Timestamp</th><th>Substation</th><th>Demand</th><th>OCR confidence</th><th>Image status</th></tr></thead><tbody>{filtered.length ? filtered.map((row) => <tr key={row.reading_id}><td>{row.reading_id}</td><td>{stamp(row.timestamp)}</td><td>City South 132_11kV</td><td>{n(row.demand_mw, 2)} MW</td><td>{n(row.confidence, 2)}%</td><td>Unverified</td></tr>) : <tr><td colSpan="6">{loading ? "Loading saved records…" : "No saved OCR demand records match the selected dates."}</td></tr>}</tbody></table></div></Card>
    <div className="od-note">The original Flask acquisition view showed cumulative kWh demonstration readings. These saved LUMEN rows contain MW demand. No kWh conversion or camera image is inferred. The completed replay recorded simulated SCADA-path observations and City South remains {session?.current_interval?.city_south_status || "unverified"}.</div>
  </>;
}
