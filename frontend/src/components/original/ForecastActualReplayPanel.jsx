import { useEffect, useMemo, useRef, useState } from "react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { forecastApi, safeDemoMode } from "../../api/api";
import { useForecastRequestBusy, withForecastRequestLock } from "./forecastRequestLock";
import "./ForecastActualReplayPanel.css";

const route = "/api/forecast-comparison/historical";
const defaultIssue = "2024-05-30T06:00";
const finite = (value) => value !== null && value !== undefined && Number.isFinite(Number(value));
const displayStamp = (value) => value ? String(value).replace("T", " ") : "Unavailable";
const mw = (value) => finite(value) ? `${Number(value).toFixed(3)} MW` : "Unavailable";
const metric = (value, suffix = " MW") => finite(value) ? `${Number(value).toFixed(3)}${suffix}` : "—";
function fixedChartDomain(points, includeActual = false) {
  const values = points.flatMap((point) => [point.forecast_mw, ...(includeActual ? [point.actual_mw] : [])])
    .filter(finite).map(Number);
  if (!values.length) return ["auto", "auto"];
  const low = Math.min(...values);
  const high = Math.max(...values);
  const padding = Math.max((high - low) * 0.06, Math.max(Math.abs(low), Math.abs(high)) * 0.01, 0.5);
  return [Math.floor(low - padding), Math.ceil(high + padding)];
}

function errorText(error) {
  if (typeof error.response?.data?.detail === "string") return error.response.data.detail;
  if (error.response?.status === 401) return "Forecast authorization expired. Reconnect to continue.";
  if (error.response?.status === 403) return "Forecast access is not authorized for this local connection.";
  if (error.response?.status === 422) return "The issue time or model selection is not valid for this forecast.";
  return "Historical replay request failed. Check the local LUMEN backend and retry.";
}

function computeMetrics(points) {
  const pairs = points.filter((point) => point.actual_status === "available" && finite(point.actual_mw) && finite(point.forecast_mw));
  const errors = pairs.map((point) => Number(point.forecast_mw) - Number(point.actual_mw));
  const absolute = errors.reduce((sum, value) => sum + Math.abs(value), 0);
  const squared = errors.reduce((sum, value) => sum + value * value, 0);
  const percentPairs = pairs.filter((point) => Number(point.actual_mw) !== 0);
  const percent = percentPairs.reduce((sum, point) => sum + Math.abs((Number(point.forecast_mw) - Number(point.actual_mw)) / Number(point.actual_mw)) * 100, 0);
  return {
    valid: pairs.length,
    missing: points.filter((point) => !finite(point.actual_mw)).length,
    forecastUnavailable: points.filter((point) => !finite(point.forecast_mw)).length,
    mae: pairs.length ? absolute / pairs.length : null,
    rmse: pairs.length ? Math.sqrt(squared / pairs.length) : null,
    mape: percentPairs.length ? percent / percentPairs.length : null,
    mapeCount: percentPairs.length,
  };
}

function sameForecast(forecast, comparison) {
  if (!forecast || !comparison || forecast.points?.length !== comparison.points?.length) return false;
  return forecast.points.every((point, index) => {
    const other = comparison.points[index];
    return point.target_timestamp === other.target_timestamp
      && ((point.forecast_mw === null && other.forecast_mw === null)
        || (finite(point.forecast_mw) && finite(other.forecast_mw)
          && Math.abs(Number(point.forecast_mw) - Number(other.forecast_mw)) <= 1e-9));
  });
}

export default function ForecastActualReplayPanel({ activeTab = true, onAnalysis } = {}) {
  const [token, setToken] = useState(() => safeDemoMode ? null : localStorage.getItem("access_token"));
  const [presentation, setPresentation] = useState(safeDemoMode ? "loading" : "operator");
  const [sessionAttempt, setSessionAttempt] = useState(0);
  const [catalogue, setCatalogue] = useState(null);
  const [catalogueAttempt, setCatalogueAttempt] = useState(0);
  const [scope, setScope] = useState("aggregate");
  const [station, setStation] = useState("");
  const [issue, setIssue] = useState("");
  const [horizon, setHorizon] = useState("hour");
  const [variant, setVariant] = useState("primary");
  const [forecast, setForecast] = useState(null);
  const [chartDomain, setChartDomain] = useState(null);
  const [actualSnapshot, setActualSnapshot] = useState(null);
  const [revealed, setRevealed] = useState(0);
  const [speed, setSpeed] = useState(4);
  const [playState, setPlayState] = useState("empty");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const active = useRef(null);
  const alive = useRef(true);
  const forecastBusy = useForecastRequestBusy();
  const totalSteps = forecast?.points?.length || 0;
  const revealedPoints = useMemo(() => actualSnapshot?.points?.slice(0, revealed) || [], [actualSnapshot, revealed]);
  const metrics = useMemo(() => computeMetrics(revealedPoints), [revealedPoints]);
  useEffect(() => {
    if (!onAnalysis) return;
    if (!forecast || !metrics.valid) { onAnalysis(null); return; }
    const matched = revealedPoints.filter((point) => point.actual_status === "available" && finite(point.actual_mw) && finite(point.forecast_mw));
    const peak = (field) => matched.reduce((best, point) => Number(point[field]) > Number(best[field]) ? point : best);
    onAnalysis({
      metrics, scope: forecast.station_name || forecast.scope, horizon: forecast.horizon, issue: forecast.issue_timestamp,
      model: forecast.model, requested: forecast.requested_model, selection: forecast.selection,
      deviation: matched.reduce((sum, point) => sum + Number(point.forecast_mw) - Number(point.actual_mw), 0) / matched.length,
      forecastPeak: peak("forecast_mw"), actualPeak: peak("actual_mw"),
    });
  }, [forecast, metrics, revealedPoints, onAnalysis]);
  const replayComplete = Boolean(totalSteps && actualSnapshot && revealed >= totalSteps);
  const chartRows = useMemo(() => (forecast?.points || []).map((point, index) => {
    const actual = index < revealed ? actualSnapshot?.points?.[index] : null;
    return {
      time: point.target_timestamp,
      forecast: finite(point.forecast_mw) ? Number(point.forecast_mw) : null,
      actual: actual?.actual_status === "available" && finite(actual.actual_mw) ? Number(actual.actual_mw) : null,
    };
  }), [forecast, actualSnapshot, revealed]);
  const eligibility = forecast?.forecast_coverage?.eligible_station_count !== undefined
    ? `${forecast.forecast_coverage.eligible_station_count}/31 stations eligible`
    : forecast?.forecast_coverage?.eligible !== undefined
      ? (forecast.forecast_coverage.eligible ? "Station eligible" : "Station ineligible")
      : "Eligibility unavailable";

  useEffect(() => {
    alive.current = true;
    return () => { alive.current = false; active.current?.abort(); };
  }, []);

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
      setIssue((current) => current || (defaultIssue >= data.first_issue.slice(0, 16) && defaultIssue <= data.last_issue.slice(0, 16) ? defaultIssue : data.first_issue.slice(0, 16)));
      setStation((current) => current || data.stations.find((row) => row.station_id === 11)?.station_name || data.stations[0]?.station_name || "");
    }).catch((failure) => {
      if (controller.signal.aborted) return;
      if ([401, 403].includes(failure.response?.status) && presentation === "active") {
        setToken(null);
        setPresentation("error");
      }
      setError(errorText(failure));
    });
    return () => controller.abort();
  }, [token, catalogueAttempt, presentation]);

  useEffect(() => {
    if (!activeTab || playState !== "playing" || !actualSnapshot) return undefined;
    if (revealed >= totalSteps && totalSteps > 0) return undefined;
    const timer = setTimeout(() => {
      setRevealed((current) => Math.min(current + 1, totalSteps));
    }, 1000 / Number(speed));
    return () => clearTimeout(timer);
  }, [activeTab, playState, actualSnapshot, revealed, totalSteps, speed]);

  function invalidate(nextValue) {
    setPlayState("empty");
    setForecast(null);
    setChartDomain(null);
    setActualSnapshot(null);
    setRevealed(0);
    setError("");
    if (active.current) active.current.abort();
    nextValue();
  }

  async function requestComparison(revealSteps, signal) {
    const params = {
      issue: `${issue}:00`, horizon, variant: horizon === "hour" ? "primary" : variant,
      scope, reveal_steps: revealSteps,
    };
    if (scope === "station") params.station_name = station;
    const { data } = await withForecastRequestLock(() => forecastApi.get(route, {
      headers: { Authorization: `Bearer ${token}` }, params, signal, timeout: 120000,
    }));
    return data;
  }

  async function runRequest(action, requiresToken = true) {
    if ((requiresToken && !token) || active.current) return null;
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setError("");
    try {
      return await action(controller.signal);
    } catch (failure) {
      if (controller.signal.aborted) return null;
      if (failure.response?.status === 401 && safeDemoMode) {
        setToken(null);
        setPresentation("loading");
        setSessionAttempt((current) => current + 1);
      }
      setError(failure.message?.includes("already running") ? failure.message : errorText(failure));
      return null;
    } finally {
      if (active.current === controller) active.current = null;
      if (alive.current) setBusy(false);
    }
  }

  async function generate(event) {
    event.preventDefault();
    setPlayState(forecast ? "paused" : "empty");
    const data = await runRequest((signal) => requestComparison(0, signal));
    if (!data || !alive.current) return;
    if (data.reveal?.revealed_steps !== 0 || data.points?.some((point) => point.actual_mw !== null || point.actual_status !== "not_revealed")) {
      setError("The API did not return a forecast-only response; no replay was displayed.");
      return;
    }
    setActualSnapshot(null);
    setRevealed(0);
    setForecast(data);
    setChartDomain(fixedChartDomain(data.points));
    setPlayState("ready");
  }

  async function loadActualSnapshot() {
    if (actualSnapshot) return actualSnapshot;
    if (!forecast || busy) return null;
    const data = await runRequest((signal) => requestComparison(totalSteps, signal));
    if (!data || !alive.current) return null;
    if (!sameForecast(forecast, data) || data.reveal?.revealed_steps !== totalSteps) {
      setError("The comparison response did not match the displayed forecast. Replay was stopped to avoid mixing results.");
      setPlayState("ready");
      return null;
    }
    setChartDomain(fixedChartDomain(data.points, true));
    setActualSnapshot(data);
    return data;
  }

  async function startReplay() {
    const snapshot = await loadActualSnapshot();
    if (!snapshot || !alive.current) return;
    if (revealed >= totalSteps) setRevealed(0);
    setPlayState("playing");
  }

  async function stepForward() {
    let snapshot = actualSnapshot;
    if (!snapshot) snapshot = await loadActualSnapshot();
    if (!snapshot || !alive.current) return;
    setPlayState("paused");
    setRevealed((current) => Math.min(current + 1, totalSteps));
  }

  async function revealAll() {
    let snapshot = actualSnapshot;
    if (!snapshot) snapshot = await loadActualSnapshot();
    if (!snapshot || !alive.current) return;
    setRevealed(totalSteps);
    setPlayState("paused");
  }

  function resetReplay() {
    setPlayState(forecast ? "ready" : "empty");
    setRevealed(0);
    setError("");
  }

  function signIn(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    form.reset();
    void runRequest((signal) => forecastApi.post("/auth/login", {
      username: String(fields.get("username")).trim(), password: fields.get("password"),
    }, { signal }), false).then((session) => {
      if (!session) return;
      if (!["admin", "operator"].includes(session.data?.role)) {
        setError("An operator or admin account is required for historical forecasting.");
        return;
      }
      localStorage.setItem("access_token", session.data.access_token);
      setToken(session.data.access_token);
      setPresentation("operator");
    });
  }

  return <section className="od-card od2-card od3f-replay" aria-labelledby="od3f-replay-title">
    <div className="od2-card-head od3f-replay-head">
      <div><h3 id="od3f-replay-title">Forecast vs Actual — Historical Replay</h3><p>Retrospective comparison · Ausgrid historical archive · not live ESCOM telemetry</p></div>
      <span>{forecast ? `${forecast.model} · ${forecast.model_version}` : "Frozen historical models"}</span>
    </div>
    <div className="od2-card-body">
      {error && <p className="od-error" role="alert">{error}</p>}
      {presentation === "loading" ? <p role="status">Preparing local forecast access…</p>
        : presentation === "error" ? <div className="od3f-replay-auth-error"><p role="alert">Password-free forecast access is unavailable. Check the loopback backend presentation setting.</p><button className="od2-secondary" type="button" onClick={() => { setPresentation("loading"); setSessionAttempt((value) => value + 1); }}>Retry access</button></div>
          : !token ? <form className="od2-filter-grid od3f-replay-form" onSubmit={signIn}>
            <label>Operator username<input name="username" autoComplete="username" required disabled={busy} /></label>
            <label>Operator password<input name="password" type="password" autoComplete="current-password" required disabled={busy} /></label>
            <div className="od2-actions"><button className="od2-primary" type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button></div>
          </form>
            : !catalogue ? <div className="od3f-replay-auth-error"><p role="status">{error || "Loading the verified model station list…"}</p><button className="od2-secondary" type="button" onClick={() => { setError(""); setCatalogueAttempt((value) => value + 1); }}>Retry station list</button></div>
              : <>
                <form className="od2-filter-grid od3f-replay-form" onSubmit={generate}>
                  <label>Forecast scope<select value={scope} disabled={busy || forecastBusy} onChange={(event) => invalidate(() => setScope(event.target.value))}><option value="aggregate">31-Station Aggregate</option><option value="station">Individual Station</option></select></label>
                  {scope === "station" && <label>Forecast station<select value={station} disabled={busy || forecastBusy} onChange={(event) => invalidate(() => setStation(event.target.value))}>{catalogue.stations.map((row) => <option key={row.station_name} value={row.station_name}>{row.station_name}</option>)}</select></label>}
                  <label>Historical issue time<input type="datetime-local" value={issue} min={catalogue.first_issue.slice(0, 16)} max={catalogue.last_issue.slice(0, 16)} step={catalogue.step_minutes * 60} required disabled={busy || forecastBusy} onChange={(event) => invalidate(() => setIssue(event.target.value))} /></label>
                  <label>Forecast horizon<select value={horizon} disabled={busy || forecastBusy} onChange={(event) => invalidate(() => setHorizon(event.target.value))}><option value="hour">Next Hour</option><option value="day">Next Day</option><option value="week">Next Week</option></select></label>
                  {horizon !== "hour" && <label>Forecast variant<select value={variant} disabled={busy || forecastBusy} onChange={(event) => invalidate(() => setVariant(event.target.value))}><option value="primary">Primary</option><option value="peak_emphasis">Peak Emphasis</option></select></label>}
                  <div className="od2-actions"><button className="od2-primary" type="submit" disabled={busy || forecastBusy || !token}>{busy ? "Generating…" : forecastBusy ? "Forecast worker busy…" : "Generate Forecast"}</button></div>
                </form>
                <p className="od-muted od3f-replay-note">Issue and target labels are publisher-local quarter-hour timestamps (timezone offset unspecified). The forecast is shown first; actual observations remain hidden until replay.</p>
              </>}

      {busy && <p role="status">{forecast ? "Loading the historical comparison snapshot…" : "Generating forecast from the frozen model worker…"}</p>}
      {forecast && <div className="od3f-replay-result" aria-live="polite">
        <div className="od3f-replay-meta"><span>{forecast.scope}</span><span>{eligibility}</span><span>{forecast.points.length} × 15-minute targets</span><span>Issue {displayStamp(forecast.issue_timestamp)}</span></div>
        <div className="od3f-replay-controls">
          <button type="button" className="od2-primary" disabled={busy || playState === "playing" || replayComplete} onClick={() => void startReplay()}>{replayComplete ? "Replay Complete" : playState === "paused" ? "Resume" : "Start Replay"}</button>
          <button type="button" className="od2-secondary" disabled={busy || replayComplete || playState !== "playing"} onClick={() => setPlayState("paused")}>Pause</button>
          <button type="button" className="od2-secondary" disabled={busy || !totalSteps || revealed >= totalSteps} onClick={() => void stepForward()}>Step Forward</button>
          <button type="button" className="od2-secondary" disabled={busy || !totalSteps || replayComplete} onClick={() => void revealAll()}>Reveal All</button>
          <button type="button" className="od2-secondary" disabled={busy || !forecast} onClick={resetReplay}>Reset</button>
          <label className="od3f-speed">Speed<select value={speed} disabled={busy} onChange={(event) => setSpeed(Number(event.target.value))}><option value="1">1×</option><option value="4">4×</option><option value="10">10×</option><option value="20">20×</option></select></label>
        </div>
        <div className="od3f-progress"><div><span>Replay progress</span><strong>{revealed}/{totalSteps} intervals</strong></div><progress max={totalSteps || 1} value={revealed} /><p>Simulated replay time: {revealed ? displayStamp(actualSnapshot?.points?.[revealed - 1]?.target_timestamp) : "Not started"}</p></div>
        <div className="od3f-metrics" aria-label="Metrics for currently revealed valid pairs">
          <div><span>MAE · revealed pairs</span><strong>{metric(metrics.mae)}</strong></div>
          <div><span>RMSE · revealed pairs</span><strong>{metric(metrics.rmse)}</strong></div>
          <div><span>MAPE · nonzero actuals</span><strong>{metric(metrics.mape, "%")}</strong></div>
          <div><span>Valid pairs</span><strong>{metrics.valid}</strong></div>
          <div><span>Missing / excluded actuals</span><strong>{metrics.missing}</strong></div>
        </div>
        <div className="od-chart od3f-replay-chart" aria-label="Historical forecast and progressively revealed actual demand in megawatts">
          <ResponsiveContainer width="100%" height="100%"><LineChart data={chartRows}>
            <CartesianGrid vertical={false} stroke="#2d3748" strokeDasharray="3 3" />
            <XAxis dataKey="time" tickFormatter={(value) => displayStamp(value).slice(5, 16)} stroke="#9ca3af" minTickGap={28} />
            <YAxis stroke="#9ca3af" width={68} unit=" MW" domain={chartDomain || ["auto", "auto"]} />
            <Tooltip labelFormatter={displayStamp} formatter={(value, name) => [mw(value), name === "Forecast" ? "Forecast" : "Archived actual"]} contentStyle={{ background: "#161b22", borderColor: "#2d3748" }} />
            <Legend />
            <Line dataKey="forecast" name="Forecast" strokeDasharray="5 3" stroke="#60a5fa" strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
            <Line dataKey="actual" name="Archived actual" stroke="#00a651" strokeWidth={2} dot={{ r: 2 }} connectNulls={false} isAnimationActive={false} />
          </LineChart></ResponsiveContainer>
        </div>
        <p className="od3f-replay-foot">Actual model: {forecast.model || "Unavailable"} · Requested: {forecast.requested_model || forecast.model || "Unavailable"}{forecast.selection === "alternative" ? " · Fallback used" : ""} · {forecast.model_version} · Source: FY2025 frozen Ausgrid observations with quality_v3 screening. Actual data is fetched once when replay first starts and revealed incrementally in browser memory; this is a presentation control, not a data-secrecy boundary. It is retrospective evaluation, not independently verified physical telemetry.</p>
      </div>}
    </div>
  </section>;
}
