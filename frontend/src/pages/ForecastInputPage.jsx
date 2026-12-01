
import { useEffect, useMemo, useState } from "react";
import api from "../api/api";
import "./ForecastInputPage.css";

/* ============================================================
   ICONS
   ============================================================ */

function DashboardIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true" className="fip-nav-icon">
            <rect x="3" y="3" width="7" height="7" rx="1" />
            <rect x="14" y="3" width="7" height="7" rx="1" />
            <rect x="3" y="14" width="7" height="7" rx="1" />
            <rect x="14" y="14" width="7" height="7" rx="1" />
        </svg>
    );
}

function OCRIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true" className="fip-nav-icon">
            <rect x="3" y="5" width="18" height="14" rx="2" />
            <circle cx="12" cy="12" r="3" />
            <path d="M7 5l1.5-2h7L17 5" />
        </svg>
    );
}

function SubstationsIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true" className="fip-nav-icon">
            <path d="M12 3v18" />
            <path d="M5 21h14" />
            <path d="M7 21V9l5-4 5 4v12" />
            <path d="M9 12h6" />
            <path d="M9 15h6" />
            <path d="M9 18h6" />
        </svg>
    );
}

function ForecastsIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true" className="fip-nav-icon">
            <path d="M4 19V5" />
            <path d="M4 19h17" />
            <path d="M7 15l4-4 3 2 6-7" />
            <path d="M17 6h3v3" />
        </svg>
    );
}

function InputsIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true" className="fip-nav-icon">
            <path d="M4 6h16" />
            <path d="M4 12h16" />
            <path d="M4 18h16" />
            <circle cx="9" cy="6" r="2" />
            <circle cx="15" cy="12" r="2" />
            <circle cx="11" cy="18" r="2" />
        </svg>
    );
}

function DatabaseIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true" className="fip-nav-icon">
            <ellipse cx="12" cy="5" rx="8" ry="3" />
            <path d="M4 5v7c0 1.7 3.6 3 8 3s8-1.3 8-3V5" />
            <path d="M4 12v7c0 1.7 3.6 3 8 3s8-1.3 8-3v-7" />
        </svg>
    );
}

function SettingsIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true" className="fip-nav-icon">
            <circle cx="12" cy="12" r="3" />
            <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-1.7 1.7-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-2.4v-.2a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L8 17l.1-.1A1.7 1.7 0 0 0 8.4 15a1.7 1.7 0 0 0-1.6-1H6.6v-2.4h.2a1.7 1.7 0 0 0 1.6-1A1.7 1.7 0 0 0 8.1 9L8 8.9l1.7-1.7.1.1a1.7 1.7 0 0 0 1.9.3 1.7 1.7 0 0 0 1-1.6v-.2h2.4V6a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 9l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.2v2.4H21a1.7 1.7 0 0 0-1.6.6Z" />
        </svg>
    );
}

/* ============================================================
   FEATURE ITEM
   ============================================================ */

function FeatureItem({ name, value, description }) {
    return (
        <div className="fip-feature-card">
            <div className="fip-feature-name">{name}</div>
            <div className="fip-feature-value">{value}</div>
            <div className="fip-feature-description">{description}</div>
        </div>
    );
}

/* ============================================================
   FORECAST INPUT PAGE
   ============================================================ */

export default function ForecastInputPage({
    onBack,
    onSubstations,
    onOCRMonitoring,
    onForecasts,
    onDatabase,
    onSettings,
}) {
    /* STATE */

    const [inputs, setInputs] = useState([]);
    const [latestForecast, setLatestForecast] = useState(null);

    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [forecastError, setForecastError] = useState("");

    /* LOAD DATA */

    useEffect(() => {
        let cancelled = false;

        const loadReplayData = async () => {
            try {
                const response = await api.get(
                    "/historical-replay/recent",
                    {
                        params: {
                            limit: 24,
                        },
                    }
                );

                const data = Array.isArray(response.data)
                    ? response.data
                    : [];

                const sortedData = [...data].sort(
                    (a, b) =>
                        new Date(a.source_timestamp) -
                        new Date(b.source_timestamp)
                );

                if (!cancelled) {
                    setInputs(sortedData);
                    setError("");
                }
            } catch (err) {
                console.error("Unable to retrieve LSTM replay data:", err);

                if (!cancelled) {
                    setError(
                        "Unable to retrieve the current LSTM input data from PostgreSQL."
                    );
                }
            } finally {
                if (!cancelled) {
                    setLoading(false);
                }
            }
        };

        const loadLatestForecast = async () => {
            try {
                const response = await api.get("/system-forecasts/latest");

                if (!cancelled) {
                    setLatestForecast(response.data);
                    setForecastError("");
                }
            } catch (err) {
                console.warn("Latest forecast unavailable:", err);

                if (!cancelled) {
                    setLatestForecast(null);
                    setForecastError(
                        "Latest forecast is currently unavailable."
                    );
                }
            }
        };

        loadReplayData();
        loadLatestForecast();

        const interval = setInterval(() => {
            loadReplayData();
            loadLatestForecast();
        }, 30000);

        return () => {
            cancelled = true;
            clearInterval(interval);
        };
    }, []);

    /* CONSTRUCT FIVE LSTM FEATURES */

    const lstmInputs = useMemo(() => {
        return inputs
            .map((observation) => {
                const date = new Date(observation.source_timestamp);

                if (Number.isNaN(date.getTime())) {
                    return null;
                }

                /*
                 * Convert JavaScript day numbering (Sunday = 0)
                 * to Monday = 0 through Sunday = 6.
                 */

                const dayOfWeek = (date.getDay() + 6) % 7;
                const hour = date.getHours();
                const month = date.getMonth() + 1;
                const isWeekend = dayOfWeek >= 5 ? 1 : 0;

                return {
                    id: observation.id,
                    source_timestamp: observation.source_timestamp,
                    hourly_demand_mw: Number(observation.demand_mw),
                    hour,
                    day_of_week: dayOfWeek,
                    month,
                    is_weekend: isWeekend,
                };
            })
            .filter(Boolean)
            .sort(
                (a, b) =>
                    new Date(a.source_timestamp) -
                    new Date(b.source_timestamp)
            );
    }, [inputs]);

    /* CONTINUITY CHECK */

    const continuityCheck = useMemo(() => {
        if (lstmInputs.length < 2) {
            return {
                valid: lstmInputs.length === 1,
                gaps: 0,
            };
        }

        let gaps = 0;

        for (let i = 1; i < lstmInputs.length; i++) {
            const previous = new Date(
                lstmInputs[i - 1].source_timestamp
            );

            const current = new Date(
                lstmInputs[i].source_timestamp
            );

            const differenceHours =
                (current - previous) / (1000 * 60 * 60);

            if (Math.abs(differenceHours - 1) > 0.001) {
                gaps++;
            }
        }

        return {
            valid: gaps === 0,
            gaps,
        };
    }, [lstmInputs]);

    /* WINDOW INFORMATION */

    const windowStart =
        lstmInputs.length > 0
            ? lstmInputs[0].source_timestamp
            : null;

    const windowEnd =
        lstmInputs.length > 0
            ? lstmInputs[lstmInputs.length - 1].source_timestamp
            : null;

    const expectedForecastTime = windowEnd
        ? new Date(new Date(windowEnd).getTime() + 60 * 60 * 1000)
        : null;

    /* HELPERS */

    const formatNumber = (value, decimals = 2) => {
        const number = Number(value);

        if (!Number.isFinite(number)) {
            return "—";
        }

        return number.toFixed(decimals);
    };

    const formatDateTime = (value) => {
        if (!value) {
            return "—";
        }

        const date = new Date(value);

        if (Number.isNaN(date.getTime())) {
            return "—";
        }

        return date.toLocaleString();
    };

    /* RENDER */

    return (
        <div className="fip-page">
            {/* SIDEBAR */}

            <aside className="fip-sidebar">
                <div className="fip-sidebar-brand">
                    <img
                        src="/images/lumen-logo-transparent.png"
                        alt="LUMEN"
                        className="fip-logo"
                    />
                </div>

                <nav className="fip-navigation">
                    {/* DASHBOARD */}

                    <button
                        type="button"
                        className="fip-nav-item"
                        onClick={() => {
                            if (onBack) {
                                onBack();
                            }
                        }}
                    >
                        <DashboardIcon />
                        <span>Dashboard</span>
                    </button>

                    {/* MONITORING */}

                    <div className="fip-nav-section">
                        <div className="fip-nav-section-title">
                            Monitoring
                        </div>

                        <button
                            type="button"
                            className="fip-nav-item"
                            onClick={() => {
                                if (onSubstations) {
                                    onSubstations();
                                }
                            }}
                        >
                            <SubstationsIcon />
                            <span>Substations</span>
                        </button>

                        <button
                            type="button"
                            className="fip-nav-item"
                            onClick={() => onOCRMonitoring?.()}
                        >
                            <OCRIcon />
                            <span>OCR Monitoring</span>
                        </button>
                    </div>

                    {/* FORECASTING */}

                    <div className="fip-nav-section">
                        <div className="fip-nav-section-title">
                            Forecasting
                        </div>

                        <button
                            type="button"
                            className="fip-nav-item"
                            onClick={() => {
                                if (onForecasts) {
                                    onForecasts();
                                }
                            }}
                        >
                            <ForecastsIcon />
                            <span>Forecasts</span>
                        </button>

                        <button
                            type="button"
                            className="fip-nav-item fip-nav-item-active"
                            aria-current="page"
                        >
                            <InputsIcon />
                            <span>Forecast Inputs</span>
                        </button>
                    </div>

                    {/* DATA */}

                    <div className="fip-nav-section">
                        <div className="fip-nav-section-title">Data</div>

                        <button
                            type="button"
                            className="fip-nav-item"
                            onClick={() => {
                                if (onDatabase) {
                                    onDatabase();
                                }
                            }}
                        >
                            <DatabaseIcon />
                            <span>Database</span>
                        </button>
                    </div>
                </nav>

                {/* SIDEBAR BOTTOM */}

                <div className="fip-sidebar-bottom">
                    <div className="fip-system-status">
                        <span className="fip-status-dot"></span>
                        <div>
                            <strong>System Online</strong>
                            <small>Monitoring active</small>
                        </div>
                    </div>

                    <button
                        type="button"
                        className="fip-nav-item fip-settings-item"
                        onClick={() => {
                            if (onSettings) {
                                onSettings();
                            }
                        }}
                    >
                        <SettingsIcon />
                        <span>Settings</span>
                    </button>
                </div>
            </aside>

            {/* MAIN CONTENT */}

            <main className="fip-main">
                {/* PAGE HEADING */}

                <section className="fip-page-heading">
                    <div>
                        <div className="fip-eyebrow">FORECASTING</div>

                        <h1>Forecasting Inputs</h1>

                        <p>
                            Data currently prepared for the LSTM demand
                            forecasting model.
                        </p>
                    </div>

                    <div className="fip-operational-status">
                        <span></span>
                        System Operational
                    </div>
                </section>

                {/* SUMMARY */}

                <section className="fip-summary-grid">
                    <div className="fip-summary-card">
                        <div className="fip-summary-label">INPUT WINDOW</div>
                        <div className="fip-summary-value">
                            {lstmInputs.length} hours
                        </div>
                    </div>

                    <div className="fip-summary-card">
                        <div className="fip-summary-label">DATA CONTINUITY</div>
                        <div
                            className={
                                lstmInputs.length >= 24 &&
                                continuityCheck.valid
                                    ? "fip-summary-value fip-value-good"
                                    : "fip-summary-value"
                            }
                        >
                            {lstmInputs.length < 24
                                ? "Waiting"
                                : continuityCheck.valid
                                  ? "✓ Passed"
                                  : `✕ ${continuityCheck.gaps} gap(s)`}
                        </div>
                    </div>

                    <div className="fip-summary-card">
                        <div className="fip-summary-label">NEXT FORECAST</div>
                        <div className="fip-summary-value fip-date-value">
                            {formatDateTime(expectedForecastTime)}
                        </div>
                    </div>

                    <div className="fip-summary-card">
                        <div className="fip-summary-label">
                            LATEST LSTM FORECAST
                        </div>
                        <div className="fip-summary-value">
                            {latestForecast
                                ? `${formatNumber(
                                      latestForecast.predicted_demand_mw
                                  )} MW`
                                : "—"}
                        </div>
                    </div>
                </section>

                {/* WINDOW DETAILS */}

                <section className="fip-window-card">
                    <div className="fip-window-heading">
                        <div>
                            <h2>Input Window</h2>
                            <p>
                                The latest historical sequence available to
                                the forecasting model.
                            </p>
                        </div>

                        <div className="fip-window-count">
                            {lstmInputs.length} / 24
                        </div>
                    </div>

                    <div className="fip-window-details">
                        <div>
                            <span>Window Start</span>
                            <strong>{formatDateTime(windowStart)}</strong>
                        </div>

                        <div>
                            <span>Window End</span>
                            <strong>{formatDateTime(windowEnd)}</strong>
                        </div>

                        <div>
                            <span>Model Input</span>
                            <strong>24 hourly observations</strong>
                        </div>
                    </div>
                </section>

                {/* FEATURES */}

                <section className="fip-section-card">
                    <div className="fip-section-header">
                        <div>
                            <h2>LSTM Input Features</h2>
                            <p>
                                Five features are provided at each hourly
                                time step.
                            </p>
                        </div>
                    </div>

                    <div className="fip-feature-grid">
                        <FeatureItem
                            name="Hourly Demand"
                            value="MW"
                            description="Measured system demand"
                        />

                        <FeatureItem
                            name="Hour"
                            value="0–23"
                            description="Hour of the day"
                        />

                        <FeatureItem
                            name="Day of Week"
                            value="0–6"
                            description="Monday to Sunday"
                        />

                        <FeatureItem
                            name="Month"
                            value="1–12"
                            description="Calendar month"
                        />

                        <FeatureItem
                            name="Weekend"
                            value="0 / 1"
                            description="Weekend indicator"
                        />
                    </div>
                </section>

                {/* LOADING */}

                {loading && (
                    <div className="fip-message-card">
                        Loading legacy LSTM input window...
                    </div>
                )}

                {/* ERROR */}

                {!loading && error && (
                    <div className="fip-error-card">{error}</div>
                )}

                {/* INSUFFICIENT DATA */}

                {!loading && !error && lstmInputs.length < 24 && (
                    <div className="fip-message-card">
                        <strong>
                            No complete legacy LSTM input window is available. Stage 1C replay data is not wired into this input view.
                        </strong>

                        <p>
                            Currently available: {lstmInputs.length} of 24
                            required hourly observations.
                        </p>
                    </div>
                )}

                {/* CONTINUITY WARNING */}

                {!loading &&
                    !error &&
                    lstmInputs.length >= 24 &&
                    !continuityCheck.valid && (
                        <div className="fip-error-card">
                            The current 24-hour window contains{" "}
                            {continuityCheck.gaps} time gap(s). This window
                            should not be supplied to the LSTM until
                            continuity is restored.
                        </div>
                    )}

                {/* FORECAST WARNING */}

                {!loading && !error && forecastError && (
                    <div className="fip-message-card">{forecastError}</div>
                )}

                {/* DATA TABLE */}

                {!loading && !error && lstmInputs.length > 0 && (
                    <section className="fip-table-card">
                        <div className="fip-table-header">
                            <div>
                                <h2>24-Hour LSTM Input Window</h2>
                                <p>
                                    Historical observations currently
                                    available from the replay database.
                                </p>
                            </div>

                            <div className="fip-table-badge">
                                {lstmInputs.length} records
                            </div>
                        </div>

                        <div className="fip-table-wrapper">
                            <table className="fip-table">
                                <thead>
                                    <tr>
                                        <th>Time</th>
                                        <th>Demand MW</th>
                                        <th>Hour</th>
                                        <th>Day</th>
                                        <th>Month</th>
                                        <th>Weekend</th>
                                        <th>Sequence</th>
                                    </tr>
                                </thead>

                                <tbody>
                                    {lstmInputs.map((input, index) => (
                                        <tr
                                            key={
                                                input.id ??
                                                `${input.source_timestamp}-${index}`
                                            }
                                        >
                                            <td className="fip-timestamp">
                                                {formatDateTime(
                                                    input.source_timestamp
                                                )}
                                            </td>

                                            <td className="fip-demand">
                                                {formatNumber(
                                                    input.hourly_demand_mw
                                                )}
                                            </td>

                                            <td>{input.hour}</td>
                                            <td>{input.day_of_week}</td>
                                            <td>{input.month}</td>
                                            <td>{input.is_weekend}</td>
                                            <td>{index + 1} / 24</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    </section>
                )}

                {/* TECHNICAL NOTE */}

                <section className="fip-note-card">
                    <div className="fip-note-title">
                        Model Input Readiness
                    </div>

                    <p>
                        The LSTM forecasting model requires a complete
                        sequence of 24 consecutive hourly observations. The
                        input window above is checked for both data
                        availability and hourly continuity before forecasting.
                    </p>
                </section>

                {/* FOOTER */}

                <footer className="fip-footer">
                    <span>
                        ESCOM Demand Monitoring &amp; Forecasting System
                    </span>

                    <span>LSTM forecasting input interface</span>
                </footer>
            </main>
        </div>
    );
}
