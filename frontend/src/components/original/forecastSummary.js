const STORAGE_KEY = "lumen:last-aggregate-forecast:v1";
const UPDATE_EVENT = "lumen:aggregate-forecast-updated";

export function readAggregateForecastSummary() {
  try {
    const value = JSON.parse(window.sessionStorage.getItem(STORAGE_KEY) || "null");
    if (!value || typeof value !== "object" || value.expected_station_count !== 31) return null;
    return value;
  } catch {
    return null;
  }
}

export function saveAggregateForecastSummary(result) {
  const summary = {
    scope: result.scope,
    status: result.status,
    issue_timestamp: result.issue_timestamp,
    horizon: result.horizon,
    variant: result.variant,
    model: result.model,
    model_version: result.model_version,
    expected_station_count: result.expected_station_count,
    valid_station_count: result.valid_station_count,
    peak: result.peak,
  };
  try {
    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(summary));
    window.dispatchEvent(new Event(UPDATE_EVENT));
  } catch {
    // Forecast generation remains valid when browser storage is unavailable.
  }
}

export function aggregateForecastUpdateEvent() {
  return UPDATE_EVENT;
}
