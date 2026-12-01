import archive from "./reportArchive.json";

const sameSite = import.meta.env.BASE_URL;
const source = "FY2025 Ausgrid archived observations";
const catalogue = {
  first_issue: archive.issue, last_issue: archive.issue, step_minutes: 15,
  stations: archive.stations.map(({ name, substation_id }) => ({ station_name: name, station_id: substation_id })),
};
const sumComplete = (values) => values.every(Number.isFinite) ? values.reduce((sum, value) => sum + value, 0) : null;

function forecast(path, params) {
  const horizon = params.get("horizon");
  const selected = archive.forecasts[horizon];
  if (params.get("issue") !== archive.issue || (params.get("variant") || "primary") !== "primary" || !selected) {
    throw failure(422, "The report demonstration contains primary forecasts for the single archived issue time.");
  }
  const comparison = path.startsWith("/api/forecast-comparison/");
  const individual = path.endsWith("/historical") && (comparison ? params.get("scope") === "station" : true);
  const station = params.get("station_name");
  const stationIndex = archive.stations.findIndex((item) => item.name === station);
  if (individual && stationIndex < 0) throw failure(422, "Select an archived station.");
  const forecastValues = selected.station_mw.map((row) => individual ? row[stationIndex] : sumComplete(row));
  const times = archive.actual.slice(0, forecastValues.length).map((row) => row.timestamp);
  const count = individual ? 1 : archive.stations.length;
  const scope = individual ? "station" : "Ausgrid selected-station aggregate";
  const header = { scope, model: selected.model, requested_model: selected.model,
    model_version: "stage4a", selection: "primary", issue_timestamp: archive.issue,
    variant: "primary", horizon, unit: "MW", target_timestamps: times, valid_station_count: count,
    expected_station_count: count, status: "complete" };
  if (comparison) {
    const reveal = Math.max(0, Math.min(forecastValues.length, Number(params.get("reveal_steps") || 0)));
    const points = forecastValues.map((forecast_mw, index) => {
      const observations = archive.actual[index].station_mw;
      const actual_mw = index >= reveal ? null : individual ? observations[stationIndex] : sumComplete(observations);
      return { target_timestamp: times[index], forecast_mw, actual_mw,
        actual_status: index >= reveal ? "not_revealed" : actual_mw === null ? "incomplete_station_coverage" : "available" };
    });
    return { ...header, comparison_scope: individual ? "station" : "aggregate", station_name: individual ? station : null,
      reveal: { revealed_steps: reveal, total_steps: points.length }, points,
      forecast_coverage: { eligible_station_count: count, required_station_count: count, status: "complete" } };
  }
  if (individual) return { ...header, stations: [{ station_name: station, eligible: true, predicted_mw: forecastValues }] };
  const peak = forecastValues.indexOf(Math.max(...forecastValues));
  return { ...header, predicted_mw: forecastValues,
    peak: { demand_mw: forecastValues[peak], target_timestamp: times[peak] } };
}

const archiveRows = archive.actual.slice().reverse().flatMap(({ timestamp, station_mw }, index) =>
  archive.stations.flatMap(({ substation_id, name }, column) => station_mw[column] === null ? [] : [{
    reading_id: index * 31 + column + 1, substation_id, timestamp, substation_name: name,
    feeder_name: "Station total", source, validation_status: "Quality screened", demand_mw: station_mw[column],
  }]));

function failure(status, detail) {
  return Object.assign(new Error(detail), { response: { status, data: { detail } } });
}

export async function reportArchiveAdapter(config) {
  if (config.signal?.aborted) throw new DOMException("Aborted", "AbortError");
  const url = new URL(config.url, "https://archive.invalid");
  const params = url.searchParams;
  for (const [key, value] of Object.entries(config.params || {})) if (value != null) params.set(key, value);
  const path = url.pathname;
  const limit = Math.max(1, Number(params.get("limit")) || 50);
  const offset = Math.max(0, Number(params.get("offset")) || 0);
  let data;
  if (path === "/auth/forecast-presentation-session") {
    // Interface compatibility only. This project has no authentication server or bearer credentials.
    data = { access_token: "archive-only-placeholder", expires_in: 3600 };
  } else if (path === "/api/forecast-inference/catalogue") {
    data = catalogue;
  } else if (path.startsWith("/api/forecast-inference/historical") || path === "/api/forecast-comparison/historical") {
    data = forecast(path, params);
  } else if (path === "/substations/") {
    data = archive.stations;
  } else if (path === "/api/image-acquisitions/history") {
    data = { items: archive.acquisitions.slice(offset, offset + limit), limit, offset };
  } else if (path === "/api/image-acquisitions/latest") {
    data = { measurement: archive.acquisitions[0] };
  } else if (path === "/api/image-acquisitions/preview") {
    throw failure(503, "Live camera preview is unavailable in the archived report demonstration.");
  } else if (path.endsWith("/image") && path.startsWith("/api/image-acquisitions/")) {
    const id = path.split("/")[3];
    if (!archive.acquisitions.some((row) => row.acquisition_id === id)) throw failure(404, "Image not in archive.");
    const reply = await fetch(sameSite + "report-evidence/" + encodeURIComponent(id) + ".jpg", { signal: config.signal });
    if (!reply.ok) throw failure(reply.status, "Archived image unavailable.");
    data = await reply.blob();
  } else if (path === "/demand-data/page") {
    const station = params.get("substation_id");
    const start = params.get("start_time");
    const end = params.get("end_time");
    const rows = archiveRows.filter((row) => (!station || String(row.substation_id) === station)
      && (!start || row.timestamp >= start) && (!end || row.timestamp <= end));
    data = { items: rows.slice(offset, offset + limit), has_more: offset + limit < rows.length };
  } else {
    throw failure(404, "This endpoint has no archived report fixture.");
  }
  return { data, status: 200, statusText: "OK", headers: {}, config };
}
