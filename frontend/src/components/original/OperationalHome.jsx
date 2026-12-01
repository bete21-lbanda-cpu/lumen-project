import { useEffect, useMemo, useRef, useState } from "react";
import { Area, AreaChart, CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { forecastApi, reportArchive, safeDemoMode } from "../../api/api";
import { useForecastRequestBusy, withForecastRequestLock } from "./forecastRequestLock";
import { cacheExportForecast } from "./forecastCsv";
import "./OperationalHome.css";

import { simulationIssue as issue } from "./simulationIssue";
const horizons = [
  { key: "hour", name: "Hour ahead", tab: "1H", steps: 4 },
  { key: "day", name: "Day ahead", tab: "24H", steps: 96 },
  { key: "week", name: "Week ahead", tab: "7D", steps: 672 },
];
const stamp = (value) => value?.replace("T", " ").slice(0, 16) || "Unavailable";
const mw = (value) => Number.isFinite(value) ? value.toFixed(2) + " MW" : "Unavailable";

export default function OperationalHome({ active, alerts, onInvestigate }) {
  const [results, setResults] = useState({});
  const inFlight = useRef(false);
  const mounted = useRef(false);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const occupied = useForecastRequestBusy();
  const [horizon, setHorizon] = useState(1);
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(4);
  const next = horizons.find(({ key }) => !results[key]);
  useEffect(() => {
    if (!active || occupied || !next || inFlight.current) return;
    inFlight.current = true;
    const start = performance.now();
    withForecastRequestLock(async () => {
      const token = safeDemoMode
        ? (await forecastApi.post("/auth/forecast-presentation-session")).data.access_token
        : localStorage.getItem("access_token");
      if (!token) throw new Error("Forecast sign-in required.");
      const { data } = await forecastApi.get("/api/forecast-comparison/historical", {
        headers: { Authorization: "Bearer " + token }, timeout: 120000,
        params: { issue, horizon: next.key, variant: "primary", scope: "aggregate", reveal_steps: next.steps },
      });
      const points = data.points;
      if (data.issue_timestamp !== issue || data.horizon !== next.key || points?.length !== next.steps
          || data.forecast_coverage?.eligible_station_count !== 31 || data.forecast_coverage?.status !== "complete"
          || points.some((point, index) => !Number.isFinite(point.forecast_mw)
            || Date.parse(point.target_timestamp + "Z") !== Date.parse(issue + "Z") + (index + 1) * 900000)) {
        throw new Error("Complete, aligned 31-station forecast unavailable.");
      }
      const peak = points.reduce((best, point) => point.forecast_mw > best.forecast_mw ? point : best);
      return { ...data, peak, elapsed: (performance.now() - start) / 1000 };
    }).catch((error) => ({
      error: error.response ? "Forecast API returned HTTP " + error.response.status + "." : error.message,
    })).then((result) => {
      inFlight.current = false;
      if (!mounted.current) return;
      if (result.points) cacheExportForecast(result);
      setResults((previous) => ({ ...previous, [next.key]: result }));
    });
  }, [active, next, occupied]);

  const selected = horizons[horizon];
  const snapshot = results[selected.key];
  const clock = new Date(Date.parse(issue + "Z") + step * 900000).toISOString().slice(0, 19);
  const rows = useMemo(() => (snapshot?.points || []).map((point, index) => ({
    time: point.target_timestamp,
    predicted: point.forecast_mw,
    actual: index < step && point.actual_status === "available" && Number.isFinite(point.actual_mw) ? point.actual_mw : null,
  })), [snapshot, step]);
  const pairs = rows.filter((point) => point.actual !== null);
  const deviation = pairs.length ? pairs.reduce((total, point) => total + point.actual - point.predicted, 0) / pairs.length : null;
  const last = pairs.at(-1);
  const remaining = rows.slice(step);
  const peakIndex = snapshot?.points?.indexOf(snapshot.peak) ?? -1;
  const maxStep = Math.max(0, ...horizons.filter(({ key }) => results[key]?.points).map(({ steps }) => steps));
  useEffect(() => {
    if (!active || !playing || step >= maxStep) return;
    const timer = setTimeout(() => setStep((value) => Math.min(value + 1, maxStep)), 1000 / speed);
    return () => clearTimeout(timer);
  }, [active, playing, maxStep, step, speed]);

  const advisory = [];
  if (!rows.length) advisory.push(["Forecast coverage unavailable", "Review the forecast status before interpreting demand."]);
  if (remaining.length > 1 && remaining[0].predicted > 0 &&
      remaining.some((point) => point.predicted >= remaining[0].predicted * 1.05)) {
    advisory.push(["Demand increase of at least 5% expected", "Review generation availability and reserve plans."]);
  }
  if (peakIndex >= step && peakIndex - step < 4) advisory.push(["Predicted peak within one historical hour", "Review plans for the forecast peak period."]);
  if (last && Math.abs(last.actual - last.predicted) >= 1) {
    advisory.push([last.actual > last.predicted ? "Revealed demand above forecast" : "Revealed demand below forecast",
      "Review the " + mw(Math.abs(last.actual - last.predicted)) + " deviation at " + stamp(last.time) + "."]);
  }

  return <div className="lumen-operational">
    <section className="od-page-intro operational-intro">
      <div><h2>Network Intelligence</h2><p>31 selected Ausgrid substations · {reportArchive ? "Archived report demonstration" : "Historical operational simulation"}</p></div>
      <div className="operational-clock"><small>SIMULATION CLOCK · PUBLISHER LOCAL</small><time>{stamp(clock)}</time></div>
    </section>
    <div className="operational-horizons">
      {horizons.map(({ key, name, steps }) => {
        const result = results[key];
        return <section key={key} className="od-card operational-forecast">
          <div className="operational-card-head"><h3>{name}</h3><small>{step >= steps ? "Historical" : "Automatic"}</small></div>
          <strong>{result?.peak ? mw(result.peak.forecast_mw) : result ? "Unavailable" : "Loading…"}</strong>
          <small>{result?.peak ? "Peak · " + stamp(result.peak.target_timestamp) : result?.error || "Preparing historical forecast"}</small>
          <div className="operational-mini">{result?.points && <ResponsiveContainer width="100%" height="100%"><AreaChart data={result.points}>
            <YAxis hide domain={["auto", "auto"]} /><Area dataKey="forecast_mw" stroke="#65d8b0" strokeWidth={2} fill="#65d8b028" isAnimationActive={false} />
          </AreaChart></ResponsiveContainer>}</div>
          <small>{result?.model && [result.model, result.selection === "alternative" ? "Fallback for " + result.requested_model : null, "31/31", reportArchive ? null : result.elapsed.toFixed(2) + " s", "Issued " + stamp(issue)].filter(Boolean).join(" · ")}</small>
        </section>;
      })}
    </div>
    <section className="od-card operational-tracking">
      <div className="operational-card-head"><div><h3>Forecast Tracking</h3><small>Archived actual demand against the original prediction</small></div>
        <div className="lumen-segments" role="group" aria-label="Tracking horizon" style={{ "--selected-index": horizon }}>
          {horizons.map(({ tab }, i) => <button key={tab} aria-pressed={i === horizon} onClick={() => setHorizon(i)}>{tab}</button>)}
        </div>
      </div>
      <div className="operational-plot">{!rows.length && <p className="operational-chart-status" role="status">{snapshot?.error || "Loading forecast and archived comparison…"}</p>}
        <ResponsiveContainer width="100%" height="100%"><LineChart data={rows}>
          <CartesianGrid vertical={false} stroke="#30445c" strokeDasharray="4 4" />
          <XAxis dataKey="time" minTickGap={35} tickFormatter={(value) => stamp(value).slice(5)} />
          <YAxis unit=" MW" width={84} domain={["auto", "auto"]} />
          <Tooltip labelFormatter={stamp} contentStyle={{ background: "#142235", borderColor: "#30445c" }} />
          <Legend />
          {step > 0 && step <= selected.steps && <ReferenceLine x={clock} stroke="#9fb5c9" strokeDasharray="4 4" />}
          <Line name="Forecast" dataKey="predicted" stroke="#84aaf3" strokeWidth={2} strokeDasharray="5 3" dot={false} isAnimationActive={false} />
          <Line name="Archived actual" dataKey="actual" stroke="#65d8b0" strokeWidth={2} dot={(props) => <circle key={props.index} cx={props.cx} cy={props.cy} r={props.index === Math.min(step, rows.length) - 1 && Number.isFinite(props.cy) ? 3 : 0} fill="#65d8b0" />} isAnimationActive={false} />
        </LineChart></ResponsiveContainer>
      </div>
      <div className="operational-controls">
        <button className="od2-secondary" disabled={!maxStep || step >= maxStep} onClick={() => setPlaying(!playing)}>{playing && step < maxStep ? "Pause" : "Play"}</button>
        <button className="od2-secondary" disabled={!maxStep || step >= maxStep} onClick={() => { setPlaying(false); setStep(step + 1); }}>Step</button>
        <input aria-label="Historical timeline" type="range" min={0} max={maxStep || 1} value={step} disabled={!maxStep}
          onChange={(event) => { setPlaying(false); setStep(Number(event.target.value)); }} />
        <select aria-label="Playback speed" value={speed} onChange={(event) => setSpeed(Number(event.target.value))}>
          {[1, 4, 10, 20].map((rate) => <option key={rate} value={rate}>{rate}×</option>)}
        </select>
        <button className="od2-secondary" onClick={() => { setPlaying(false); setStep(0); }}>Reset</button>
        <small>{pairs.length ? "Mean deviation " + (deviation >= 0 ? "+" : "") + mw(deviation) + " · " + pairs.length + " matched" : "Awaiting matched actuals"}</small>
      </div>
    </section>
    <div className="operational-bottom">
      <section className="od-card"><h3>Operational Advisories</h3>
        {advisory.length ? <ul>{advisory.map(([title, detail]) => <li key={title}><strong>{title}</strong><small>{detail}</small></li>)}</ul>
          : <p className="od-muted">No advisory threshold met for this horizon and simulation time.</p>}
      </section>
      <section className="od-card"><h3>Acquisition Alerts</h3>
        <p>City South · {alerts[0]?.label || "Checking status"}</p>
        {alerts[0] && <small>{alerts[0].reason} · <time dateTime={alerts[0].at}>{new Date(alerts[0].at).toLocaleString()}</time> · status detected</small>}
        <button className="od2-secondary operational-investigate" onClick={onInvestigate}>Investigate substation →</button>
      </section>
    </div>
  </div>;
}
