import stage4Evaluation from "./stage4Evaluation.json";
import { useSyncExternalStore } from "react";

const snapshots = new Map();
const listeners = new Set();
function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
const count = () => snapshots.size;
export function clearForecastExports() {
  snapshots.clear();
  listeners.forEach((listener) => listener());
}

export function cacheExportForecast(result) {
  snapshots.set(JSON.stringify([result.issue_timestamp, result.horizon, result.scope]), result);
  listeners.forEach((listener) => listener());
}

export function useCachedForecasts() {
  return useSyncExternalStore(subscribe, count) > 0;
}

export function downloadCachedForecasts() {
  const header = ["issue_time", "target_time", "demand_mw", "horizon", "station_scope", "actual_model"];
  const rows = [...snapshots.values()].flatMap((result) => result.points.map((point) => [
    result.issue_timestamp, point.target_timestamp, point.forecast_mw, result.horizon, result.scope, result.model,
  ]));
  downloadCsv("lumen-cached-forecasts.csv", header, rows);
}

export function downloadModelPerformance() {
  const rows = Object.entries(stage4Evaluation).flatMap(([scope, horizons]) =>
    Object.entries(horizons).flatMap(([steps, results]) => results.map((row) => [
      "FY2025 Ausgrid held-out", scope === "station" ? "Pooled station points" : "Selected 31-station aggregate",
      Number(steps) * 15, row.model, row.role, row.pairs, row.mae, row.rmse, row.mape,
    ])));
  downloadCsv("lumen-stage4-model-performance.csv",
    ["dataset", "scope", "horizon_minutes", "model", "role", "scored_points", "mae_mw", "rmse_mw", "mape_pct"], rows);
}

export function readPrintForecasts() {
  const results = [...snapshots.values()];
  const latest = results.at(-1);
  if (!latest) return [];
  return ["hour", "day", "week"].map((horizon) => results.find((result) =>
    result.issue_timestamp === latest.issue_timestamp && result.scope === latest.scope && result.horizon === horizon))
    .filter(Boolean);
}

function downloadCsv(filename, header, rows) {
  const quote = (value) => '"' + String(value ?? "").replaceAll('"', '""') + '"';
  const csv = [header, ...rows].map((row) => row.map(quote).join(",")).join("\r\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
