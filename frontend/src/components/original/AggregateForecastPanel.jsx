import { useCallback, useEffect, useRef, useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { forecastApi, safeDemoMode } from "../../api/api";
import { saveAggregateForecastSummary } from "./forecastSummary";
import { useForecastRequestBusy, withForecastRequestLock } from "./forecastRequestLock";
import "./AggregateForecastPanel.css";

import { simulationIssue } from "./simulationIssue";

const stationCache = new Map();
export function clearStationForecasts() { stationCache.clear(); }
const route = "/api/forecast-inference/historical-aggregate";
const stamp = (value) => String(value || "Unavailable").replace("T", " ");
const mw = (value) => value == null || !Number.isFinite(Number(value)) ? "Unavailable" : `${Number(value).toFixed(3)} MW`;

function failureMessage(error) {
  if (typeof error.response?.data?.detail === "string") return error.response.data.detail;
  if (error.response?.status === 401) return "Forecast access expired. Reconnect to generate another forecast.";
  if (error.response?.status === 403) return "Forecast access is not authorized for this connection.";
  return "Forecast generation failed. Check the local backend and try again.";
}

export default function AggregateForecastPanel({ fixedStation } = {}) {
  const [token, setToken] = useState(() => safeDemoMode ? null : localStorage.getItem("access_token"));
  const [presentation, setPresentation] = useState(safeDemoMode ? "loading" : "operator");
  const [sessionAttempt, setSessionAttempt] = useState(0);
  const [catalogue, setCatalogue] = useState(null);
  const [catalogueAttempt, setCatalogueAttempt] = useState(0);
  const [issue, setIssue] = useState("");
  const [horizon, setHorizon] = useState(fixedStation ? "day" : "hour");
  const [scope, setScope] = useState("aggregate");
  const [station, setStation] = useState("");
  const [variant, setVariant] = useState("primary");
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [showTable, setShowTable] = useState(false);
  const active = useRef(null);
  const attempted = useRef("");
  const forecastBusy = useForecastRequestBusy();
  const plot = useRef(null);
  const summary = useRef(null);
  const individual = Boolean(fixedStation) || scope === "station";
  useEffect(() => {
    if (!result || !plot.current || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const timing = getComputedStyle(plot.current);
    const easing = timing.getPropertyValue("--ease-out").trim() || "ease-out";
    const chartAnimation = plot.current.animate([{ opacity: 0.38 }, { opacity: 1 }], {
      duration: parseFloat(timing.getPropertyValue("--duration-chart")) || 420, easing,
    });
    const metricAnimation = summary.current?.animate([{ opacity: 0.55 }, { opacity: 1 }], {
      duration: parseFloat(timing.getPropertyValue("--duration-metric")) || 300, easing,
    });
    return () => { chartAnimation.cancel(); metricAnimation?.cancel(); };
  }, [result]);

  useEffect(() => () => active.current?.abort(), []);

  useEffect(() => {
    if (!safeDemoMode) return undefined;
    const controller = new AbortController();
    let renewal;
    const authorize = async () => {
      try {
        const { data } = await forecastApi.post("/auth/forecast-presentation-session", null, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setToken(data.access_token);
        setPresentation("active");
        renewal = setTimeout(authorize, Math.max(1, data.expires_in - 30) * 1000);
      } catch (failure) {
        if (controller.signal.aborted) return;
        setToken(null);
        setPresentation(failure.response?.status === 404 ? "operator" : "error");
      }
    };
    void authorize();
    return () => { controller.abort(); clearTimeout(renewal); };
  }, [sessionAttempt]);

  useEffect(() => {
    if (!token) return undefined;
    const controller = new AbortController();
    forecastApi.get("/api/forecast-inference/catalogue", {
      headers: { Authorization: `Bearer ${token}` }, signal: controller.signal,
    }).then(({ data }) => {
      if (controller.signal.aborted) return;
      setCatalogue(data);
      const demoIssue = simulationIssue.slice(0, 16);
      setIssue((current) => current || (demoIssue >= data.first_issue.slice(0, 16) && demoIssue <= data.last_issue.slice(0, 16) ? demoIssue : data.first_issue.slice(0, 16)));
      setStation((current) => current || data.stations?.[0]?.station_name || "");
    }).catch((failure) => {
      if (controller.signal.aborted) return;
      if ([401, 403].includes(failure.response?.status) && presentation === "active") {
        setToken(null);
        setPresentation("error");
      }
      setError(failureMessage(failure));
    });
    return () => controller.abort();
  }, [token, catalogueAttempt, presentation]);

  const withRequest = useCallback(async (request, onSuccess) => {
    if (active.current) return;
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setError("");
    try {
      const response = await request(controller.signal);
      if (controller.signal.aborted) return;
      onSuccess(response.data);
    } catch (failure) {
      if (controller.signal.aborted) return;
      if (token && failure.response?.status === 401) {
        setToken(null);
        if (presentation === "active") {
          setPresentation("loading");
          setSessionAttempt((current) => current + 1);
        }
      }
      setError(failureMessage(failure));
    } finally {
      if (!controller.signal.aborted) {
        active.current = null;
        setBusy(false);
      }
    }
  }, [token, presentation]);

  function signIn(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    form.reset();
    void withRequest((signal) => forecastApi.post("/auth/login", {
      username: String(fields.get("username")).trim(), password: fields.get("password"),
    }, { signal }), (session) => {
      if (!["admin", "operator"].includes(session.role)) {
        setError("An operator or admin account is required for forecasting.");
        return;
      }
      setToken(session.access_token);
      setPresentation("operator");
    });
  }

  const generate = useCallback((event) => {
    event?.preventDefault();
    if (active.current || forecastBusy) return;
    const requestedIssue = issue + ":00";
    const cacheKey = JSON.stringify([fixedStation, requestedIssue, horizon]);
    if (fixedStation && stationCache.has(cacheKey)) {
      setError("");
      setResult(stationCache.get(cacheKey));
      return;
    }
    void withRequest((signal) => withForecastRequestLock(() => forecastApi.get(individual ? "/api/forecast-inference/historical" : route, {
      headers: { Authorization: `Bearer ${token}` },
      signal,
      timeout: 80000,
      params: { issue: requestedIssue, horizon, variant: horizon === "hour" || fixedStation ? "primary" : variant, ...(individual && { station_name: fixedStation || station }) },
    })), (data) => {
      if (!individual) {
        setResult(data);
        saveAggregateForecastSummary(data);
        return;
      }
      const selected = data.stations?.[0];
      if (!selected || selected.station_name !== (fixedStation || station)) {
        throw new Error("Forecast response station mismatch");
      }
      const values = selected.predicted_mw;
      const peak = selected.eligible ? values.reduce((best, value, index) =>
        Number.isFinite(value) && (!best || value > best.demand_mw)
          ? { demand_mw: value, target_timestamp: data.target_timestamps[index] } : best, null) : null;
      const prediction = { ...data, scope: selected.station_name, status: selected.eligible ? "complete" : "unavailable",
        predicted_mw: values, peak, individual: true, expected_station_count: 1, stationStatus: selected.status };
      if (fixedStation && peak && values.length === 96 && values.every(Number.isFinite)) stationCache.set(cacheKey, prediction);
      setResult(prediction);
    });
  }, [fixedStation, forecastBusy, horizon, individual, issue, station, token, variant, withRequest]);

  useEffect(() => {
    if (!fixedStation || !token || !catalogue || issue !== simulationIssue.slice(0, 16) || busy || forecastBusy) return;
    if (attempted.current === fixedStation) return;
    attempted.current = fixedStation;
    generate();
  }, [fixedStation, token, catalogue, issue, busy, forecastBusy, generate]);

  const points = result?.target_timestamps?.map((time, index) => ({
    time,
    value: result.predicted_mw[index],
  })) || [];
  const horizonNames = { hour: "Hour ahead", day: "Day ahead", week: "Week ahead" };
  const resultHorizon = result?.horizon?.replace(/^next_/, "");
  const pending = result && (result.issue_timestamp?.slice(0, 16) !== issue || resultHorizon !== horizon
    || result.variant !== (horizon === "hour" || fixedStation ? "primary" : variant)
    || Boolean(result.individual) !== individual || (individual && result.scope !== (fixedStation || station)));
  const complete = result?.status === "complete" && points.length > 0 && points.every((point) => Number.isFinite(point.value));

  return <section className="od-card od2-card od3-aggregate" aria-labelledby="aggregate-forecast-title">
    <div className="od2-card-head">
      <div><h3 id="aggregate-forecast-title">{fixedStation ? "Day-ahead Forecast" : "Forecast Configuration"}</h3><p>{fixedStation || "Ausgrid historical demand · 31-station aggregate or individual substation"}</p></div>
      <span>{result?.model ? `${result.model} · ${result.model_version}` : "Frozen historical models"}</span>
    </div>
    <div className="od2-card-body">
      {error && <p className="od-error" role="alert">{error}</p>}
      {presentation === "loading" ? <p role="status">Preparing local forecast access…</p>
        : presentation === "error" ? <div className="od3-access-error"><p role="alert">Password-free forecast access is unavailable. Check the loopback backend presentation setting.</p><button className="od2-secondary" onClick={() => { setPresentation("loading"); setSessionAttempt((value) => value + 1); }}>Retry forecast access</button></div>
          : !token ? <>
            <p>Operator sign-in is required to generate a forecast.</p>
            <form className="od2-filter-grid od3-aggregate-form" onSubmit={signIn}>
              <label>Operator username<input name="username" autoComplete="username" required disabled={busy} /></label>
              <label>Operator password<input name="password" type="password" autoComplete="current-password" required disabled={busy} /></label>
              <div className="od2-actions"><button className="od2-primary" type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button></div>
            </form>
          </> : !catalogue ? <div className="od3-access-error"><p role="status">{error || "Loading verified station scope…"}</p><button className="od2-secondary" onClick={() => { setError(""); setCatalogueAttempt((value) => value + 1); }}>Retry station list</button></div>
            : <>
              <form className="od2-filter-grid od3-aggregate-form" onSubmit={generate}>
                {!fixedStation && <label>Forecast scope<select value={scope} onChange={(event) => setScope(event.target.value)} disabled={busy}><option value="aggregate">31 selected substations</option><option value="station">Individual station</option></select></label>}
                {!fixedStation && individual && <label>Substation<select value={station} onChange={(event) => setStation(event.target.value)} disabled={busy} required>{catalogue.stations.map((row) => <option key={row.station_name}>{row.station_name}</option>)}</select></label>}
                <label>Historical issue time<input type="datetime-local" value={issue} min={catalogue.first_issue.slice(0, 16)} max={catalogue.last_issue.slice(0, 16)} step={catalogue.step_minutes * 60} onChange={(event) => setIssue(event.target.value)} disabled={busy || forecastBusy} required /></label>
                {!fixedStation && <div className="lumen-field"><span>Forecast horizon</span><div className="lumen-segments" role="group" aria-label="Forecast horizon" style={{ "--selected-index": ["hour", "day", "week"].indexOf(horizon) }}>
                  {Object.entries(horizonNames).map(([key, label]) => <button type="button" key={key} aria-pressed={horizon === key} onClick={() => setHorizon(key)} disabled={busy}>{label}</button>)}
                </div></div>}
                {!fixedStation && horizon !== "hour" && <label>Forecast variant<select value={variant} onChange={(event) => setVariant(event.target.value)} disabled={busy}><option value="primary">Primary</option><option value="peak_emphasis">Peak Emphasis</option></select></label>}
                <div className="od2-actions"><button className="od2-primary" type="submit" disabled={busy || forecastBusy || !token}>{busy ? "Generating…" : forecastBusy ? "Another forecast is running…" : "Generate Forecast"}</button></div>
              </form>
              <p className="od-muted">Issue and target timestamps are Ausgrid publisher-local quarter-hour labels. {fixedStation ? "The default historical forecast loads automatically. Change the issue time to generate a custom forecast." : "Results are generated only when requested."}</p>
            </>}

      <div className="lumen-result-notice" role="status">{busy
        ? result ? "Generating forecast · showing the previous result" : "Generating forecast…"
        : pending ? "Configuration changed · showing the previous result" : ""}</div>
      {result && <div className="od3-result" aria-live="polite">
        <div className={`od3-status od3-status-${result.status}`}>{result.status === "complete" ? (result.individual ? "Station eligible" : "Complete coverage") : result.status === "partial" ? "Aggregate unavailable · partial eligibility" : result.individual ? "Station forecast unavailable" : "Aggregate unavailable · no eligible stations"}</div>
        <div className="od3-result-grid" ref={summary}>
          <div><span>Eligible stations</span><strong>{result.valid_station_count}/{result.expected_station_count}</strong></div>
          <div><span>Forecast peak</span><strong>{complete ? mw(result.peak?.demand_mw) : "Unavailable"}</strong></div>
          <div><span>Peak target time</span><strong>{complete ? stamp(result.peak?.target_timestamp) : "Unavailable"}</strong></div>
        </div>
        <p className="od-muted">{result.scope} · {horizonNames[resultHorizon] || result.horizon} · Actual: {result.model || "Unavailable"} {result.model_version} · Requested: {result.requested_model || result.model || "Unavailable"}{result.selection === "alternative" ? " · Fallback used" : ""} · {result.variant === "primary" ? "Primary" : "Peak Emphasis"} · issue {stamp(result.issue_timestamp)} · {points.length} quarter-hour targets.</p>
        {!complete && <div className="od3-coverage" role="status">
          {result.individual ? (result.stationStatus === "missing_issue_observation" ? "No trusted observation at this issue time." : "Insufficient usable station history.") : "Full-horizon totals and peak require all 31 stations to be eligible."}
          {result.unavailable_stations?.length > 0 && <details><summary>Unavailable stations ({result.unavailable_stations.length})</summary><p>{result.unavailable_stations.join(", ")}</p></details>}
        </div>}
      </div>}
        <div ref={plot} className="od-chart od3-aggregate-chart lumen-demand-chart" aria-label="Predicted demand in MW">
          {!complete ? <div className="od-empty">{result ? "No complete forecast curve is available." : "Generate a forecast to display the demand curve."}</div> :
          <ResponsiveContainer width="100%" height="100%"><LineChart data={points}>
            <CartesianGrid vertical={false} stroke="#2d3748" strokeDasharray="3 3" />
            <XAxis dataKey="time" tickFormatter={(value) => stamp(value).slice(5, 16)} stroke="#9ca3af" minTickGap={28} />
            <YAxis stroke="#9ca3af" width={68} unit=" MW" domain={["auto", "auto"]} />
            <Tooltip labelFormatter={stamp} formatter={(value) => [mw(value), "Predicted demand"]} contentStyle={{ background: "#161b22", borderColor: "#2d3748" }} />
            {result.peak && <ReferenceDot x={result.peak.target_timestamp} y={result.peak.demand_mw} r={5} fill="#60a5fa" stroke="#e5edf7" label={{ value: "Peak", fill: "#e5edf7", position: "top" }} />}
            <Line dataKey="value" name="Forecast demand" strokeDasharray="5 3" stroke="#60a5fa" strokeWidth={2} dot={false} isAnimationActive={false} />
          </LineChart></ResponsiveContainer>}
        </div>
        {complete && <details className="od3-values" onToggle={(event) => setShowTable(event.currentTarget.open)}>
          <summary>Forecast values ({points.length})</summary>
          {showTable && <div className="od-table-wrap"><table className="od-table"><thead><tr><th>Target time · publisher local</th><th>Predicted demand</th></tr></thead><tbody>{points.map((point) => <tr key={point.time}><td>{stamp(point.time)}</td><td>{mw(point.value)}</td></tr>)}</tbody></table></div>}
        </details>}
    </div>
  </section>;
}
