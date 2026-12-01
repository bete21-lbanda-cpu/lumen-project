import { useCallback, useEffect, useState } from "react";
import api from "../api/api";
import ReplayStatusPanel from "../components/ReplayStatusPanel";
import "./OCRPage.css";

const FEEDER_ID = 13;
const REFRESH_INTERVAL = 10000;

function formatTimestamp(timestamp) {
    if (!timestamp) return "—";

    const date = new Date(timestamp);

    if (Number.isNaN(date.getTime())) return "—";

    return date.toLocaleString([], {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
    });
}

function formatTime(timestamp) {
    if (!timestamp) return "—";

    const date = new Date(timestamp);

    if (Number.isNaN(date.getTime())) return "—";

    return date.toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
    });
}

function DashboardIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect x="3" y="3" width="7" height="7" />
            <rect x="14" y="3" width="7" height="7" />
            <rect x="3" y="14" width="7" height="7" />
            <rect x="14" y="14" width="7" height="7" />
        </svg>
    );
}

function SubstationIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 20V9l8-5 8 5v11" />
            <path d="M8 20v-6h8v6M12 4v5M9 9h6" />
        </svg>
    );
}

function OCRIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect x="3" y="5" width="18" height="14" rx="2" />
            <circle cx="12" cy="12" r="3" />
            <path d="M7 9h.01M17 15h.01" />
        </svg>
    );
}

function ForecastIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 17l5-5 4 3 7-8M17 7h3v3" />
        </svg>
    );
}

function DatabaseIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <ellipse cx="12" cy="5" rx="8" ry="3" />
            <path d="M4 5v7c0 2 3.6 3 8 3s8-1 8-3V5" />
            <path d="M4 12v7c0 2 3.6 3 8 3s8-1 8-3v-7" />
        </svg>
    );
}

function SettingsIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="3" />
            <path d="M19 13.5a7.8 7.8 0 0 0 0-3l2-1.5-2-3-2.3.8a8 8 0 0 0-2.5-1.5L14 3h-4l-.3 2.3a8 8 0 0 0-2.5 1.5L5 6 3 9l2 1.5a7.8 7.8 0 0 0 0 3L3 15l2 3 2.3-.8a8 8 0 0 0 2.5 1.5L10 21h4l.3-2.3a8 8 0 0 0 2.5-1.5L19 18l2-3z" />
        </svg>
    );
}

function OCRPage({
    onBack,
    onHome,
    onSubstations,
    onForecasts,
    onForecastInputs,
    onDatabase,
    onSettings,
}) {
    const [readings, setReadings] = useState([]);
    const [loading, setLoading] = useState(true);
    const [refreshing, setRefreshing] = useState(false);
    const [error, setError] = useState("");
    const [lastChecked, setLastChecked] = useState(null);

    const fetchReadings = useCallback(async (isManual = false) => {
        if (isManual) {
            setRefreshing(true);
        }

        try {
            const response = await api.get("/api/ocr/readings", {
                params: {
                    feeder_id: FEEDER_ID,
                    limit: 10,
                },
            });

            if (!Array.isArray(response.data)) {
                throw new Error(
                    "The OCR endpoint returned an unexpected response."
                );
            }

            setReadings(response.data);
            setError("");
            setLastChecked(new Date());
        } catch (err) {
            console.error("Unable to retrieve OCR readings:", err);

            setError(
                err.response?.data?.detail ||
                "Unable to retrieve OCR readings. Check that the backend and database are available."
            );
        } finally {
            setLoading(false);
            setRefreshing(false);
        }
    }, []);

    useEffect(() => {
        fetchReadings();

        const interval = setInterval(() => {
            fetchReadings();
        }, REFRESH_INTERVAL);

        return () => clearInterval(interval);
    }, [fetchReadings]);

    const latestReading = readings.length > 0 ? readings[0] : null;

    const latestDemand = latestReading
        ? Number(latestReading.demand_mw)
        : null;

    const confidence = latestReading
        ? Number(latestReading.confidence)
        : null;

    const validDemand =
        latestDemand !== null && Number.isFinite(latestDemand);

    const validConfidence =
        confidence !== null && Number.isFinite(confidence);

    const confidenceLabel = validConfidence
        ? `${confidence.toFixed(2)}%`
        : "—";

    const confidenceClass = !validConfidence
        ? "ocr-neutral"
        : confidence >= 90
            ? "ocr-good"
            : confidence >= 70
                ? "ocr-warning"
                : "ocr-low";

    return (
        <div className="ocr-page">
            <aside className="ocr-sidebar">
                <div className="ocr-sidebar-brand">
                    <img
                        src="/images/lumen-logo-transparent.png"
                        alt="LUMEN"
                        className="ocr-logo"
                    />
                </div>

<button
    type="button"
    className="ocr-nav-item ocr-dashboard-link"
    onClick={onHome || onBack}
>
    <DashboardIcon />
    <span>Dashboard</span>
</button>

                <div className="ocr-nav-group">
                    <div className="ocr-nav-heading">MONITORING</div>

                    <button
                        type="button"
                        className="ocr-nav-item"
                        onClick={onSubstations}
                    >
                        <SubstationIcon />
                        <span>Substations</span>
                    </button>

                    <button
                        type="button"
                        className="ocr-nav-item active"
                        aria-current="page"
                    >
                        <OCRIcon />
                        <span>OCR Monitoring</span>
                    </button>
                </div>

                <div className="ocr-nav-group">
                    <div className="ocr-nav-heading">FORECASTING</div>

                    <button
                        type="button"
                        className="ocr-nav-item"
                        onClick={onForecasts}
                    >
                        <ForecastIcon />
                        <span>Forecasts</span>
                    </button>

                    <button
                        type="button"
                        className="ocr-nav-item"
                        onClick={onForecastInputs}
                    >
                        <DatabaseIcon />
                        <span>Forecast Inputs</span>
                    </button>
                </div>

                <div className="ocr-nav-group">
                    <div className="ocr-nav-heading">DATA</div>

                    <button
                        type="button"
                        className="ocr-nav-item"
                        onClick={onDatabase}
                    >
                        <DatabaseIcon />
                        <span>Database</span>
                    </button>
                </div>

                <div className="ocr-sidebar-bottom">
                    <div className="ocr-system-status">
                        <span className="ocr-system-status-dot" />
                        <div>
                            <strong>OCR History</strong>
                            <small>Feeder {FEEDER_ID}</small>
                        </div>
                    </div>

                    <button
                        type="button"
                        className="ocr-nav-item"
                        onClick={onSettings}
                    >
                        <SettingsIcon />
                        <span>Settings</span>
                    </button>
                </div>
            </aside>

            <main className="ocr-main">
                <ReplayStatusPanel />
                <section className="ocr-page-heading">
                    <div className="ocr-heading-copy">
                        <span className="ocr-eyebrow">
                            MONITORING / IMAGE-BASED READINGS
                        </span>

                        <h1>OCR Monitoring</h1>

                        <p>
                            Review meter readings extracted by the OCR
                            pipeline and saved to the LUMEN database.
                        </p>
                    </div>

                    <div className="ocr-heading-actions">
                        <span className="ocr-date">
                            {new Date().toLocaleDateString([], {
                                weekday: "short",
                                day: "2-digit",
                                month: "short",
                                year: "numeric",
                            })}
                        </span>

                        <button
                            type="button"
                            className="ocr-refresh-button"
                            onClick={() => fetchReadings(true)}
                            disabled={refreshing}
                        >
                            <span>{refreshing ? "↻" : "⟳"}</span>
                            {refreshing
                                ? "Refreshing…"
                                : "Refresh readings"}
                        </button>
                    </div>
                </section>

                <section className="ocr-location-strip">
                    <div className="ocr-location-item">
                        <span>MONITORED LOCATION</span>
                        <strong>City South 132_11kV</strong>
                    </div>

                    <div className="ocr-location-divider" />

                    <div className="ocr-location-item">
                        <span>FEEDER ID</span>
                        <strong>{FEEDER_ID}</strong>
                    </div>

                    <div className="ocr-location-divider" />

                    <div className="ocr-location-item">
                        <span>READING SOURCE</span>
                        <strong>ESP32 OCR</strong>
                    </div>
                </section>

                {error && (
                    <div className="ocr-error" role="alert">
                        <div>
                            <strong>Reading history unavailable</strong>
                            <p>{error}</p>
                        </div>

                        <button
                            type="button"
                            onClick={() => fetchReadings(true)}
                            disabled={refreshing}
                        >
                            Try again
                        </button>
                    </div>
                )}

                <section className="ocr-primary-grid">
                    <article className="ocr-card ocr-camera-card">
                        <div className="ocr-card-heading">
                            <div>
                                <h2>Camera view</h2>
                                <p>ESP32-CAM meter capture</p>
                            </div>

                            <span className="ocr-status-pill unavailable">
                                <i />
                                Stream not connected
                            </span>
                        </div>

                        <div className="ocr-camera-frame">
                            <div className="ocr-camera-icon">
                                <svg viewBox="0 0 64 64" aria-hidden="true">
                                    <rect
                                        x="8"
                                        y="17"
                                        width="48"
                                        height="34"
                                        rx="5"
                                    />
                                    <circle cx="32" cy="34" r="10" />
                                    <circle cx="32" cy="34" r="4" />
                                    <path d="M19 17l4-7h14l4 7" />
                                </svg>
                            </div>

                            <strong>Live camera feed unavailable</strong>

                            <p>
                                The OCR history API is connected, but no
                                camera-stream endpoint is configured in the
                                current backend.
                            </p>

                            <span className="ocr-camera-caption">
                                ESP32-CAM · City South · Feeder 13
                            </span>
                        </div>

                        <div className="ocr-camera-footer">
                            <span>
                                <i />
                                Video status: not verified
                            </span>
                            <span>Live video integration pending</span>
                        </div>
                    </article>

                    <div className="ocr-side-stack">
                        <article className="ocr-card ocr-reading-card">
                            <div className="ocr-card-heading">
                                <div>
                                    <h2>Latest OCR reading</h2>
                                    <p>Most recent saved record</p>
                                </div>

                                <span className="ocr-reading-symbol">
                                    MW
                                </span>
                            </div>

                            {loading ? (
                                <div className="ocr-empty-state">
                                    Loading latest reading…
                                </div>
                            ) : latestReading && validDemand ? (
                                <>
                                    <div className="ocr-demand-value">
                                        {latestDemand.toFixed(2)}
                                        <span>MW</span>
                                    </div>

                                    <div className="ocr-reading-time">
                                        Saved at{" "}
                                        {formatTimestamp(
                                            latestReading.timestamp
                                        )}
                                    </div>

                                    <div className="ocr-reading-divider" />

                                    <div className="ocr-confidence-row">
                                        <span>OCR confidence</span>
                                        <strong className={confidenceClass}>
                                            {confidenceLabel}
                                        </strong>
                                    </div>

                                    <div className="ocr-confidence-track">
                                        <span
                                            className={confidenceClass}
                                            style={{
                                                width: `${
                                                    validConfidence
                                                        ? Math.min(
                                                            100,
                                                            Math.max(
                                                                0,
                                                                confidence
                                                            )
                                                        )
                                                        : 0
                                                }%`,
                                            }}
                                        />
                                    </div>

                                    <div className="ocr-record-footer">
                                        <span>Reading ID</span>
                                        <strong>
                                            {latestReading.reading_id ?? "—"}
                                        </strong>
                                    </div>
                                </>
                            ) : (
                                <div className="ocr-empty-state">
                                    <strong>No OCR readings found</strong>
                                    <span>
                                        A saved reading for feeder {FEEDER_ID}
                                        will appear here when available.
                                    </span>
                                </div>
                            )}
                        </article>

                        <article className="ocr-card ocr-pipeline-card">
                            <div className="ocr-card-heading">
                                <div>
                                    <h2>Processing pipeline</h2>
                                    <p>Integration stage overview</p>
                                </div>
                            </div>

                            <div className="ocr-pipeline-step">
                                <span className="ocr-step-number complete">
                                    01
                                </span>
                                <div>
                                    <strong>Image capture and OCR</strong>
                                    <small>Previously tested successfully</small>
                                </div>
                                <span className="ocr-step-state">
                                    Tested
                                </span>
                            </div>

                            <div className="ocr-pipeline-step">
                                <span className="ocr-step-number complete">
                                    02
                                </span>
                                <div>
                                    <strong>Database persistence</strong>
                                    <small>Reading history endpoint</small>
                                </div>
                                <span
                                    className={`ocr-step-state ${
                                        error ? "pending" : ""
                                    }`}
                                >
                                    {error ? "Check" : "Available"}
                                </span>
                            </div>

                            <div className="ocr-pipeline-step">
                                <span className="ocr-step-number pending">
                                    03
                                </span>
                                <div>
                                    <strong>Live video stream</strong>
                                    <small>Stream endpoint not configured</small>
                                </div>
                                <span className="ocr-step-state pending">
                                    Pending
                                </span>
                            </div>
                        </article>
                    </div>
                </section>

                <section className="ocr-card ocr-history-card">
                    <div className="ocr-card-heading ocr-history-heading">
                        <div>
                            <h2>Recent OCR readings</h2>
                            <p>
                                Latest saved records for City South feeder 13
                            </p>
                        </div>

                        <span className="ocr-record-count">
                            {readings.length} record
                            {readings.length === 1 ? "" : "s"}
                        </span>
                    </div>

                    <div className="ocr-table-wrap">
                        <table className="ocr-table">
                            <thead>
                                <tr>
                                    <th>Reading ID</th>
                                    <th>Timestamp</th>
                                    <th>Demand</th>
                                    <th>Confidence</th>
                                    <th>Source</th>
                                </tr>
                            </thead>

                            <tbody>
                                {loading && (
                                    <tr>
                                        <td
                                            colSpan="5"
                                            className="ocr-table-message"
                                        >
                                            Loading OCR history…
                                        </td>
                                    </tr>
                                )}

                                {!loading && readings.length === 0 && (
                                    <tr>
                                        <td
                                            colSpan="5"
                                            className="ocr-table-message"
                                        >
                                            {error
                                                ? "History could not be loaded. Use Refresh readings to try again."
                                                : "No OCR records are available for this feeder."}
                                        </td>
                                    </tr>
                                )}

                                {!loading &&
                                    readings.map((reading, index) => {
                                        const demand = Number(
                                            reading.demand_mw
                                        );

                                        const rowConfidence = Number(
                                            reading.confidence
                                        );

                                        const rowConfidenceClass =
                                            !Number.isFinite(rowConfidence)
                                                ? "ocr-neutral"
                                                : rowConfidence >= 90
                                                    ? "ocr-good"
                                                    : rowConfidence >= 70
                                                        ? "ocr-warning"
                                                        : "ocr-low";

                                        return (
                                            <tr
                                                key={
                                                    reading.reading_id ??
                                                    `${reading.timestamp}-${index}`
                                                }
                                            >
                                                <td className="ocr-id-cell">
                                                    {reading.reading_id ?? "—"}
                                                </td>

                                                <td>
                                                    {formatTimestamp(
                                                        reading.timestamp
                                                    )}
                                                </td>

                                                <td className="ocr-table-demand">
                                                    {Number.isFinite(demand)
                                                        ? `${demand.toFixed(2)} MW`
                                                        : "—"}
                                                </td>

                                                <td>
                                                    <span
                                                        className={`ocr-table-confidence ${rowConfidenceClass}`}
                                                    >
                                                        {Number.isFinite(
                                                            rowConfidence
                                                        )
                                                            ? `${rowConfidence.toFixed(2)}%`
                                                            : "—"}
                                                    </span>
                                                </td>

                                                <td>
                                                    <span className="ocr-source-tag">
                                                        esp32_ocr
                                                    </span>
                                                </td>
                                            </tr>
                                        );
                                    })}
                            </tbody>
                        </table>
                    </div>

                    <div className="ocr-table-footer">
                        <span>
                            History refreshes every 10 seconds
                        </span>
                        <span>
                            Last checked:{" "}
                            {lastChecked ? formatTime(lastChecked) : "—"}
                        </span>
                    </div>
                </section>

                <footer className="ocr-footer">
                    <span>
                        ESCOM Demand Monitoring &amp; Forecasting System
                    </span>
                    <span>LUMEN · OCR Monitoring</span>
                </footer>
            </main>
        </div>
    );
}

export default OCRPage;
