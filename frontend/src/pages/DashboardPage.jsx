import { useEffect, useMemo, useState } from "react";
import api from "../api/api";
import "./DashboardPage.css";

function DashboardPage({
    onHome,
    onForecastInputs,
    onDatabase,
    onSubstations,
    onOCRMonitoring,
    onForecasts,
    onSettings,
}) {
    /* =========================================================
       STATE
    ========================================================= */

    const [readings, setReadings] = useState([]);
    const [loadingReadings, setLoadingReadings] = useState(true);

    const [replayData, setReplayData] = useState([]);
    const [loadingReplay, setLoadingReplay] = useState(true);

    const [systemForecast, setSystemForecast] = useState(null);
    const [loadingForecast, setLoadingForecast] = useState(true);

    const [substationSummary, setSubstationSummary] = useState(null);
    const [loadingSubstations, setLoadingSubstations] = useState(true);

    const [lastUpdated, setLastUpdated] = useState(null);
    const [readErrors, setReadErrors] = useState({});


    /* =========================================================
       RAW SCADA / OCR READINGS
    ========================================================= */

    useEffect(() => {
        let cancelled = false;

        const fetchReadings = async () => {
            try {
                const response = await api.get(
                    "/demand-readings/raw?limit=24"
                );

                if (!cancelled) {
                    setReadErrors((previous) => ({ ...previous, readings: null }));
                    setReadings(
                        Array.isArray(response.data)
                            ? response.data
                            : []
                    );

                    setLoadingReadings(false);
                }
            } catch (error) {
                console.error(
                    "Unable to retrieve demand readings:",
                    error
                );

                if (!cancelled) {
                    setReadErrors((previous) => ({ ...previous, readings: error.response?.status || error.code || "network" }));
                    setLoadingReadings(false);
                }
            }
        };

        fetchReadings();

        const interval = setInterval(
            fetchReadings,
            30000
        );

        return () => {
            cancelled = true;
            clearInterval(interval);
        };
    }, []);


    /* =========================================================
       HISTORICAL REPLAY / ACTUAL SYSTEM DEMAND
    ========================================================= */

    useEffect(() => {
        let cancelled = false;

        const fetchReplayData = async () => {
            try {
                const response = await api.get(
                    "/historical-replay/recent?limit=24"
                );

                if (!cancelled) {
                    setReadErrors((previous) => ({ ...previous, replay: null }));
                    const data =
                        Array.isArray(response.data)
                            ? response.data
                            : [];

                    setReplayData(data);

                    if (data.length > 0) {
                        setLastUpdated(new Date());
                    }

                    setLoadingReplay(false);
                }
            } catch (error) {
                console.error(
                    "Unable to retrieve historical replay data:",
                    error
                );

                if (!cancelled) {
                    setReadErrors((previous) => ({ ...previous, replay: error.response?.status || error.code || "network" }));
                    setLoadingReplay(false);
                }
            }
        };

        fetchReplayData();

        const interval = setInterval(
            fetchReplayData,
            30000
        );

        return () => {
            cancelled = true;
            clearInterval(interval);
        };
    }, []);


    /* =========================================================
       LATEST SYSTEM FORECAST
    ========================================================= */

    useEffect(() => {
        let cancelled = false;

        const fetchLatestForecast = async () => {
            try {
                const response = await api.get(
                    "/system-forecasts/latest"
                );

                if (!cancelled) {
                    setReadErrors((previous) => ({ ...previous, forecast: null }));
                    setSystemForecast(response.data);
                    setLoadingForecast(false);
                }
            } catch (error) {
                if (
                    error.response &&
                    error.response.status === 404
                ) {
                    if (!cancelled) {
                        setSystemForecast(null);
                    }
                } else {
                    console.error(
                        "Unable to retrieve latest system forecast:",
                        error
                    );
                }

                if (!cancelled) {
                    if (error.response?.status !== 404) setReadErrors((previous) => ({ ...previous, forecast: error.response?.status || error.code || "network" }));
                    setLoadingForecast(false);
                }
            }
        };

        fetchLatestForecast();

        const interval = setInterval(
            fetchLatestForecast,
            30000
        );

        return () => {
            cancelled = true;
            clearInterval(interval);
        };
    }, []);


    /* =========================================================
       SUBSTATION SUMMARY
    ========================================================= */

    useEffect(() => {
        let cancelled = false;

        const fetchSubstationSummary = async () => {
            try {
                const response = await api.get(
                    "/substations/summary"
                );

                if (!cancelled) {
                    setReadErrors((previous) => ({ ...previous, substations: null }));
                    setSubstationSummary(response.data);
                    setLoadingSubstations(false);
                }
            } catch (error) {
                console.error(
                    "Unable to retrieve substation summary:",
                    error
                );

                if (!cancelled) {
                    setReadErrors((previous) => ({ ...previous, substations: error.response?.status || error.code || "network" }));
                    setLoadingSubstations(false);
                }
            }
        };

        fetchSubstationSummary();

        const interval = setInterval(
            fetchSubstationSummary,
            30000
        );

        return () => {
            cancelled = true;
            clearInterval(interval);
        };
    }, []);


    /* =========================================================
       CURRENT SYSTEM DEMAND
    ========================================================= */

    const currentDemand = useMemo(() => {
        if (
            !replayData ||
            replayData.length === 0
        ) {
            return null;
        }

        const latest =
            replayData[
                replayData.length - 1
            ];

        const demand =
            Number(latest.demand_mw);

        return Number.isFinite(demand)
            ? demand
            : null;
    }, [replayData]);


    /* =========================================================
       CURRENT DEMAND TIMESTAMP
    ========================================================= */

    const currentDemandTimestamp = useMemo(() => {
        if (
            !replayData ||
            replayData.length === 0
        ) {
            return null;
        }

        const latest =
            replayData[
                replayData.length - 1
            ];

        if (!latest.source_timestamp) {
            return null;
        }

        const date =
            new Date(
                latest.source_timestamp
            );

        return Number.isNaN(date.getTime())
            ? null
            : date;
    }, [replayData]);


    /* =========================================================
       PREDICTED DEMAND
    ========================================================= */

    const predictedDemand = useMemo(() => {
        if (!systemForecast) {
            return null;
        }

        const value =
            Number(
                systemForecast.predicted_demand_mw
            );

        return Number.isFinite(value)
            ? value
            : null;
    }, [systemForecast]);


    /* =========================================================
       FORECAST TIMESTAMP
    ========================================================= */

    const forecastTimestamp = useMemo(() => {
        if (
            !systemForecast ||
            !systemForecast.forecast_time
        ) {
            return null;
        }

        const date =
            new Date(
                systemForecast.forecast_time
            );

        return Number.isNaN(date.getTime())
            ? null
            : date;
    }, [systemForecast]);


    /* =========================================================
       SUBSTATION VALUES
    ========================================================= */

    const totalSubstations =
        substationSummary?.total ?? null;

    const activeSubstations =
        substationSummary?.active ?? null;

    const inactiveSubstations =
        substationSummary?.inactive ?? null;


    /* =========================================================
       RECENT READINGS
    ========================================================= */

    const recentReadings =
        readings.slice(0, 6);


    /* =========================================================
       FORECAST CHANGE
    ========================================================= */

    const forecastDifference = useMemo(() => {
        if (
            currentDemand === null ||
            predictedDemand === null ||
            !currentDemandTimestamp || !forecastTimestamp ||
            Math.abs(forecastTimestamp - currentDemandTimestamp) > 2 * 60 * 60 * 1000
        ) {
            return null;
        }

        return (
            predictedDemand -
            currentDemand
        );
    }, [
        currentDemand,
        predictedDemand,
        currentDemandTimestamp,
        forecastTimestamp,
    ]);


    const forecastPercentage = useMemo(() => {
        if (
            currentDemand === null ||
            predictedDemand === null ||
            currentDemand === 0 ||
            !currentDemandTimestamp || !forecastTimestamp ||
            Math.abs(forecastTimestamp - currentDemandTimestamp) > 2 * 60 * 60 * 1000
        ) {
            return null;
        }

        return (
            (
                (predictedDemand -
                    currentDemand) /
                currentDemand
            ) * 100
        );
    }, [
        currentDemand,
        predictedDemand,
        currentDemandTimestamp,
        forecastTimestamp,
    ]);


    /* =========================================================
       SYSTEM HEALTH
    ========================================================= */

    const systemHealthy =
        replayData.length > 0 &&
        (
            inactiveSubstations === null ||
            inactiveSubstations === 0
        );


    /* =========================================================
       CHART ACTUAL DATA
    ========================================================= */

    const actualChartData = useMemo(() => {
        return replayData
            .filter(
                (item) =>
                    item.source_timestamp &&
                    Number.isFinite(
                        Number(item.demand_mw)
                    )
            )
            .map((item) => ({
                timestamp:
                    new Date(
                        item.source_timestamp
                    ).getTime(),

                value:
                    Number(
                        item.demand_mw
                    ),
            }))
            .filter(
                (item) =>
                    Number.isFinite(
                        item.timestamp
                    )
            )
            .sort(
                (a, b) =>
                    a.timestamp -
                    b.timestamp
            );
    }, [replayData]);


    /* =========================================================
       CHART SCALE
    ========================================================= */

    const chartScale = useMemo(() => {
        const values = actualChartData.map(
            (point) => point.value
        );

        if (predictedDemand !== null) {
            values.push(predictedDemand);
        }

        if (values.length === 0) {
            return {
                min: 0,
                max: 800,
            };
        }

        const dataMin =
            Math.min(...values);

        const dataMax =
            Math.max(...values);

        const padding =
            Math.max(
                25,
                (dataMax - dataMin) * 0.15
            );

        let min =
            Math.floor(
                (dataMin - padding) / 50
            ) * 50;

        let max =
            Math.ceil(
                (dataMax + padding) / 50
            ) * 50;

        if (max - min < 200) {
            const middle =
                (max + min) / 2;

            min =
                Math.floor(
                    (middle - 100) / 50
                ) * 50;

            max =
                Math.ceil(
                    (middle + 100) / 50
                ) * 50;
        }

        return {
            min,
            max,
        };
    }, [
        actualChartData,
        predictedDemand,
    ]);


    /* =========================================================
       SVG Y POSITION
    ========================================================= */

    const valueToY = (value) => {
        if (
            value === null ||
            value === undefined ||
            !Number.isFinite(Number(value))
        ) {
            return null;
        }

        const range =
            chartScale.max -
            chartScale.min;

        if (range === 0) {
            return 160;
        }

        return (
            300 -
            (
                (
                    Number(value) -
                    chartScale.min
                ) /
                range
            ) * 270
        );
    };


    /* =========================================================
       ACTUAL POLYLINE
    ========================================================= */

    const actualPolyline = useMemo(() => {
        if (
            actualChartData.length === 0
        ) {
            return "";
        }

        return actualChartData
            .map((point, index) => {
                const x =
                    actualChartData.length === 1
                        ? 0
                        : (
                            index /
                            (
                                actualChartData.length -
                                1
                            )
                        ) * 780;

                const y =
                    valueToY(
                        point.value
                    );

                return `${x},${y}`;
            })
            .join(" ");
    }, [
        actualChartData,
        chartScale,
    ]);


    /* =========================================================
       FORECAST LINE
       
       This connects the final actual point directly
       to the next-hour prediction.
    ========================================================= */

    const forecastLine = useMemo(() => {
        if (
            actualChartData.length === 0 ||
            predictedDemand === null
        ) {
            return "";
        }

        const lastIndex =
            actualChartData.length - 1;

        const lastActual =
            actualChartData[lastIndex];

        const lastX =
            actualChartData.length === 1
                ? 0
                : 780;

        const lastY =
            valueToY(
                lastActual.value
            );

        const forecastX =
            900;

        const forecastY =
            valueToY(
                predictedDemand
            );

        if (
            lastY === null ||
            forecastY === null
        ) {
            return "";
        }

        return (
            `${lastX},${lastY} ` +
            `${forecastX},${forecastY}`
        );
    }, [
        actualChartData,
        predictedDemand,
        chartScale,
    ]);


    /* =========================================================
       LAST ACTUAL POINT
    ========================================================= */

    const lastActualPoint = useMemo(() => {
        if (
            actualChartData.length === 0
        ) {
            return null;
        }

        const index =
            actualChartData.length - 1;

        const point =
            actualChartData[index];

        const x =
            actualChartData.length === 1
                ? 0
                : 780;

        const y =
            valueToY(point.value);

        return {
            x,
            y,
        };
    }, [
        actualChartData,
        chartScale,
    ]);


    /* =========================================================
       LAST UPDATED
    ========================================================= */

    const lastUpdatedText =
        lastUpdated
            ? lastUpdated.toLocaleTimeString(
                [],
                {
                    hour: "2-digit",
                    minute: "2-digit",
                }
            )
            : "—";


    /* =========================================================
       DATE
    ========================================================= */

    const currentDateText =
        new Date().toLocaleDateString(
            undefined,
            {
                weekday: "short",
                day: "2-digit",
                month: "short",
                year: "numeric",
            }
        );


    /* =========================================================
       CHART TIME LABEL
    ========================================================= */

    const getChartTime = (timestamp) => {
        if (!timestamp) {
            return "—";
        }

        return new Date(
            timestamp
        ).toLocaleTimeString(
            [],
            {
                hour: "2-digit",
                minute: "2-digit",
            }
        );
    };


    /* =========================================================
       RENDER
    ========================================================= */

    return (
        <div className="dashboard-page">

            {/* =====================================================
                HEADER
            ===================================================== */}
{/* =====================================================
    HEADER
===================================================== */}

<header className="dashboard-header">

    {/* DARK IMAGE OVERLAY */}
    <div className="dashboard-header-overlay"></div>

    {/* LEFT: LUMEN + PAGE NAME */}
    <div className="dashboard-header-left">

        <button
            type="button"
            className="dashboard-brand"
            onClick={onHome}
            aria-label="Return to LUMEN home"
        >
            <img
                src="/images/lumen-logo-transparent.png"
                alt="LUMEN"
            />
        </button>

        <span className="dashboard-brand-divider"></span>

        <div className="dashboard-header-name">

            <strong>
                Electricity Demand Monitoring
            </strong>

            <span>
                System Dashboard
            </span>

        </div>

    </div>


    {/* RIGHT: TIME + NOTIFICATIONS + OPERATOR */}
    <div className="header-right">

        <div className="header-time">

            <strong>
                {new Date().toLocaleTimeString(
                    [],
                    {
                        hour: "2-digit",
                        minute: "2-digit",
                    }
                )}
            </strong>

            <span>
                {currentDateText}
            </span>

        </div>


        <button
            type="button"
            className="header-icon-button"
            aria-label="Notifications"
            title="Notifications"
        >
            <BellIcon />
        </button>


        <div className="profile">

            <div className="profile-avatar">
                OP
            </div>

            <div className="profile-information">

                <strong>
                    Operator
                </strong>

                <span>
                    System Operator
                </span>

            </div>

        </div>

    </div>

</header>
            {/* =====================================================
                APPLICATION SHELL
            ===================================================== */}

            <div className="dashboard-shell">


                {/* =================================================
                    SIDEBAR
                ================================================= */}

                <aside className="dashboard-sidebar">

                    <nav className="sidebar-nav">

                        <button
                            className="nav-item active"
                        >
                            <DashboardIcon />

                            <span>
                                Dashboard
                            </span>
                        </button>


                        <div className="nav-group">

                            <span className="nav-label">
                                Monitoring
                            </span>

                            <button
                                className="nav-item"
                                onClick={
                                    onSubstations
                                }
                            >
                                <SubstationIcon />

                                <span>
                                    Substations
                                </span>
                            </button>
                            <button
                                type="button"
                                className="nav-item"
                                onClick={onOCRMonitoring}
                            >
                                <OCRIcon />

                                <span>
                                    OCR Monitoring
                                </span>
                            </button>

                        </div>


                        <div className="nav-group">

                            <span className="nav-label">
                                Forecasting
                            </span>


                            <button
                                className="nav-item"
                                onClick={
                                    onForecasts
                                }
                            >
                                <ForecastIcon />

                                <span>
                                    Forecasts
                                </span>
                            </button>


                            <button
                                className="nav-item"
                                onClick={
                                    onForecastInputs
                                }
                            >
                                <DatabaseIcon />

                                <span>
                                    Forecast Inputs
                                </span>
                            </button>

                        </div>


                        <div className="nav-group">

                            <span className="nav-label">
                                Data
                            </span>


                            <button
                                className="nav-item"
                                onClick={
                                    onDatabase
                                }
                            >
                                <DatabaseIcon />

                                <span>
                                    Database
                                </span>
                            </button>

                        </div>

                    </nav>


                    <div className="sidebar-bottom">

                        <div className="sidebar-status">

                            <span className="status-dot"></span>

                            <div>

                                <strong>
                                    Saved data view
                                </strong>

                                <small>
                                    Live feed unverified
                                </small>

                            </div>

                        </div>


                        <button
                            className="nav-item settings-item"
                            onClick={
                                onSettings
                            }
                        >
                            <SettingsIcon />

                            <span>
                                Settings
                            </span>
                        </button>

                    </div>

                </aside>


                {/* =================================================
                    MAIN
                ================================================= */}

                <main className="dashboard-main">

                    {Object.entries(readErrors).filter(([, value]) => value).length > 0 &&
                        <p role="alert">Read-only data unavailable: {Object.entries(readErrors).filter(([, value]) => value).map(([name, value]) => `${name} (${value})`).join(", ")}. The dashboard will retry.</p>}


                    {/* =================================================
                        PAGE HEADING
                    ================================================= */}

                    <section className="page-heading">

                        <div>

                            <span className="eyebrow">
                                SYSTEM OVERVIEW
                            </span>

                            <h1>
                                Electricity Demand
                            </h1>

                            <p>
                                Saved demand and forecast data. Live telemetry is unverified.
                            </p>

                        </div>


                        <div
                            className={
                                `system-state ${
                                    systemHealthy
                                        ? "healthy"
                                        : "attention"
                                }`
                            }
                        >

                            <span></span>

                            {systemHealthy
                                ? "Historical data available"
                                : "Live status unverified"}

                        </div>

                    </section>


                    {/* =================================================
                        KPI CARDS
                    ================================================= */}

                    <section className="kpi-grid">


                        {/* CURRENT DEMAND */}

                        <article className="kpi-card">

                            <div className="kpi-top">

                                <span>
                                    Latest Saved Demand
                                </span>

                                <div className="kpi-symbol">
                                    MW
                                </div>

                            </div>


                            <div className="kpi-number">

                                {loadingReplay
                                    ? "..."
                                    : currentDemand !== null
                                        ? currentDemand.toFixed(1)
                                        : "—"}

                                <small>
                                    MW
                                </small>

                            </div>


                            <p>
                                Historical replay demand; not live telemetry
                            </p>


                            <span className="kpi-time">

                                {currentDemandTimestamp
                                    ? `Updated ${currentDemandTimestamp.toLocaleTimeString(
                                        [],
                                        {
                                            hour: "2-digit",
                                            minute: "2-digit",
                                        }
                                    )}`
                                    : "Waiting for data"}

                            </span>

                        </article>


                        {/* NEXT HOUR FORECAST */}

                        <article className="kpi-card forecast-kpi">

                            <div className="kpi-top">

                                <span>
                                    Saved Forecast
                                </span>

                                <div className="kpi-symbol">
                                    F
                                </div>

                            </div>


                            <div className="kpi-number">

                                {loadingForecast
                                    ? "..."
                                    : predictedDemand !== null
                                        ? predictedDemand.toFixed(1)
                                        : "—"}

                                <small>
                                    MW
                                </small>

                            </div>


                            <div className="forecast-change">

                                {forecastDifference !== null &&
                                forecastPercentage !== null ? (
                                    <>

                                        <span
                                            className={
                                                forecastDifference >= 0
                                                    ? "change-up"
                                                    : "change-down"
                                            }
                                        >
                                            {forecastDifference >= 0
                                                ? "↑"
                                                : "↓"}{" "}
                                            {Math.abs(
                                                forecastDifference
                                            ).toFixed(1)}{" "}
                                            MW
                                        </span>

                                        <span className="change-percent">

                                            {forecastPercentage >= 0
                                                ? "+"
                                                : ""}

                                            {forecastPercentage.toFixed(
                                                1
                                            )}

                                            %

                                        </span>

                                    </>
                                ) : (
                                    <span className="muted">
                                        {predictedDemand !== null && currentDemand !== null
                                            ? "Saved values have different timestamps"
                                            : "Forecast unavailable"}
                                    </span>
                                )}

                            </div>


                            <p>
                                Legacy saved forecast; not a live prediction
                            </p>


                            <span className="kpi-time">

                                {forecastTimestamp
                                    ? `Forecast for ${forecastTimestamp.toLocaleTimeString(
                                        [],
                                        {
                                            hour: "2-digit",
                                            minute: "2-digit",
                                        }
                                    )}`
                                    : "Waiting for forecast"}

                            </span>

                        </article>


                        {/* FREQUENCY */}

                        <article className="kpi-card">

                            <div className="kpi-top">

                                <span>
                                    System Frequency
                                </span>

                                <div className="kpi-symbol">
                                    Hz
                                </div>

                            </div>


                            <div className="kpi-number">

                                —

                                <small>
                                    Hz
                                </small>

                            </div>


                            <div className="frequency-state">

                                <span></span>

                                No verified frequency feed

                            </div>


                            <p>
                                Live frequency unavailable
                            </p>

                        </article>

                    </section>


                    {/* =================================================
                        CHART + HEALTH
                    ================================================= */}

                    <section className="overview-grid">


                        {/* DEMAND TREND */}

                        <article className="dashboard-card chart-card">

                            <div className="card-heading">

                                <div>

                                    <h2>
                                        Demand Trend
                                    </h2>

                                    <p>
                                        Actual system demand
                                        with the next-hour
                                        forecast
                                    </p>

                                </div>


                                <div className="chart-legend">

                                    <span>
                                        <i className="legend-dot actual"></i>
                                        Actual
                                    </span>

                                    <span>
                                        <i className="legend-dot predicted"></i>
                                        Forecast
                                    </span>

                                </div>

                            </div>


                            <div className="chart-wrapper">

                                <div className="chart-y-axis">

                                    <span>
                                        {chartScale.max}
                                    </span>

                                    <span>
                                        {Math.round(
                                            chartScale.min +
                                            (
                                                chartScale.max -
                                                chartScale.min
                                            ) * 0.75
                                        )}
                                    </span>

                                    <span>
                                        {Math.round(
                                            chartScale.min +
                                            (
                                                chartScale.max -
                                                chartScale.min
                                            ) * 0.5
                                        )}
                                    </span>

                                    <span>
                                        {Math.round(
                                            chartScale.min +
                                            (
                                                chartScale.max -
                                                chartScale.min
                                            ) * 0.25
                                        )}
                                    </span>

                                    <span>
                                        {chartScale.min}
                                    </span>

                                </div>


                                <div className="chart-area">

                                    <div className="chart-grid">

                                        <span></span>
                                        <span></span>
                                        <span></span>
                                        <span></span>
                                        <span></span>

                                    </div>


                                    <svg
                                        viewBox="0 0 900 320"
                                        preserveAspectRatio="none"
                                        className="demand-chart"
                                    >

                                        {/* ACTUAL */}

                                        {actualPolyline && (
                                            <polyline
                                                className="actual-line"
                                                points={
                                                    actualPolyline
                                                }
                                                fill="none"
                                            />
                                        )}


                                        {/* FORECAST */}

                                        {forecastLine && (
                                            <polyline
                                                className="forecast-line"
                                                points={
                                                    forecastLine
                                                }
                                                fill="none"
                                            />
                                        )}


                                        {/* CURRENT ACTUAL POINT */}

                                        {lastActualPoint &&
                                        lastActualPoint.y !== null && (
                                            <circle
                                                className="actual-point"
                                                cx={
                                                    lastActualPoint.x
                                                }
                                                cy={
                                                    lastActualPoint.y
                                                }
                                                r="5"
                                            />
                                        )}


                                        {/* FORECAST POINT */}

                                        {predictedDemand !== null && (
                                            <circle
                                                className="forecast-point"
                                                cx="900"
                                                cy={
                                                    valueToY(
                                                        predictedDemand
                                                    )
                                                }
                                                r="5"
                                            />
                                        )}

                                    </svg>


                                    {/* CURRENT VALUE */}

                                    {currentDemand !== null && (
                                        <div className="chart-current">

                                            <span></span>

                                            <div>

                                                <strong>
                                                    Current
                                                </strong>

                                                <b>
                                                    {currentDemand.toFixed(
                                                        1
                                                    )}{" "}
                                                    MW
                                                </b>

                                            </div>

                                        </div>
                                    )}


                                    {/* FORECAST VALUE */}

                                    {predictedDemand !== null && (
                                        <div className="chart-forecast-label">

                                            <strong>
                                                Forecast
                                            </strong>

                                            <b>
                                                {predictedDemand.toFixed(
                                                    1
                                                )}{" "}
                                                MW
                                            </b>

                                        </div>
                                    )}


                                    {/* X AXIS */}

                                    <div className="chart-x-axis">

                                        {actualChartData.length > 0 ? (
                                            <>
                                                <span>
                                                    {getChartTime(
                                                        actualChartData[0]
                                                            .timestamp
                                                    )}
                                                </span>

                                                <span>
                                                    {getChartTime(
                                                        actualChartData[
                                                            Math.min(
                                                                actualChartData.length -
                                                                    1,
                                                                Math.floor(
                                                                    actualChartData.length *
                                                                        0.25
                                                                )
                                                            )
                                                        ].timestamp
                                                    )}
                                                </span>

                                                <span>
                                                    {getChartTime(
                                                        actualChartData[
                                                            Math.min(
                                                                actualChartData.length -
                                                                    1,
                                                                Math.floor(
                                                                    actualChartData.length *
                                                                        0.5
                                                                )
                                                            )
                                                        ].timestamp
                                                    )}
                                                </span>

                                                <span>
                                                    {getChartTime(
                                                        actualChartData[
                                                            Math.min(
                                                                actualChartData.length -
                                                                    1,
                                                                Math.floor(
                                                                    actualChartData.length *
                                                                        0.75
                                                                )
                                                            )
                                                        ].timestamp
                                                    )}
                                                </span>

                                                <span>
                                                    {forecastTimestamp
                                                        ? getChartTime(
                                                            forecastTimestamp
                                                        )
                                                        : getChartTime(
                                                            actualChartData[
                                                                actualChartData.length -
                                                                    1
                                                            ].timestamp
                                                        )}
                                                </span>
                                            </>
                                        ) : (
                                            <>
                                                <span>—</span>
                                                <span>—</span>
                                                <span>—</span>
                                                <span>—</span>
                                                <span>—</span>
                                            </>
                                        )}

                                    </div>

                                </div>

                            </div>


                            <div className="chart-footer">

                                <span>
                                    Last 24 hours
                                </span>

                                <span>
                                    {forecastTimestamp
                                        ? `Forecast: ${forecastTimestamp.toLocaleTimeString(
                                            [],
                                            {
                                                hour: "2-digit",
                                                minute: "2-digit",
                                            }
                                        )}`
                                        : "Forecast unavailable"}
                                </span>

                            </div>

                        </article>


                        {/* SYSTEM HEALTH */}

                        <article className="dashboard-card health-card">

                            <div className="card-heading">

                                <div>

                                    <h2>
                                        System Health
                                    </h2>

                                    <p>
                                        Current monitoring status
                                    </p>

                                </div>

                            </div>


                            <div className="health-total">

                                <strong>
                                    {loadingSubstations
                                        ? "..."
                                        : totalSubstations ??
                                          "—"}
                                </strong>

                                <span>
                                        Substations configured
                                </span>

                            </div>


                            <div className="health-row">

                                <div>

                                    <span className="health-dot green"></span>

                                    <span>
                                        Active
                                    </span>

                                </div>

                                <strong>
                                    {activeSubstations ??
                                        "—"}
                                </strong>

                            </div>


                            <div className="health-row">

                                <div>

                                    <span
                                        className={
                                            `health-dot ${
                                                inactiveSubstations >
                                                0
                                                    ? "amber"
                                                    : "green"
                                            }`
                                        }
                                    ></span>

                                    <span>
                                        Inactive
                                    </span>

                                </div>

                                <strong>
                                    {inactiveSubstations ??
                                        "—"}
                                </strong>

                            </div>


                            <div className="health-divider"></div>


                            <div className="health-check">

                                <span className="health-dot green"></span>

                                <div>

                                    <strong>
                                        Monitoring data
                                    </strong>

                                    <small>
                                        {replayData.length > 0
                                            ? "Historical data available"
                                            : "No replay data"}
                                    </small>

                                </div>

                            </div>


                            <div className="health-check">

                                <span
                                    className={
                                        `health-dot ${
                                            systemForecast
                                                ? "green"
                                                : "amber"
                                        }`
                                    }
                                ></span>

                                <div>

                                    <strong>
                                        Forecasting
                                    </strong>

                                    <small>
                                        {systemForecast
                                            ? "Saved forecast available"
                                            : "No saved forecast"}
                                    </small>

                                </div>

                            </div>


                            <div className="health-divider"></div>


                            <div className="health-freshness">

                                <span>
                                    Last data update
                                </span>

                                <strong>
                                    {lastUpdatedText}
                                </strong>

                            </div>


                            <button
                                className="card-action"
                                onClick={
                                    onSubstations
                                }
                            >

                                <span>
                                    View Substations
                                </span>

                                <span>
                                    →
                                </span>

                            </button>

                        </article>

                    </section>


                    {/* =================================================
                        RECENT READINGS
                    ================================================= */}

                    <section className="dashboard-card readings-card">

                        <div className="card-heading">

                            <div>

                                <h2>
                                    Recent Readings
                                </h2>

                                <p>
                                    Latest demand measurements
                                    received by the system
                                </p>

                            </div>


                            <button
                                className="text-action"
                                onClick={
                                    onDatabase
                                }
                            >
                                View all readings →
                            </button>

                        </div>


                        <div className="table-container">

                            <table className="readings-table">

                                <thead>

                                    <tr>

                                        <th>
                                            Time
                                        </th>

                                        <th>
                                            Substation
                                        </th>

                                        <th>
                                            Feeder
                                        </th>

                                        <th>
                                            Demand
                                        </th>

                                        <th>
                                            Source
                                        </th>

                                        <th>
                                            Status
                                        </th>

                                    </tr>

                                </thead>


                                <tbody>

                                    {loadingReadings && (
                                        <tr>

                                            <td
                                                colSpan="6"
                                                className="table-message"
                                            >
                                                Loading latest
                                                readings...
                                            </td>

                                        </tr>
                                    )}


                                    {!loadingReadings &&
                                        recentReadings.length ===
                                            0 && (
                                            <tr>

                                                <td
                                                    colSpan="6"
                                                    className="table-message"
                                                >
                                                    No demand readings
                                                    available.
                                                </td>

                                            </tr>
                                        )}


                                    {!loadingReadings &&
                                        recentReadings.map(
                                            (
                                                reading,
                                                index
                                            ) => (
                                                <tr
                                                    key={
                                                        reading.reading_id ||
                                                        `${reading.timestamp}-${reading.feeder}-${index}`
                                                    }
                                                >

                                                    <td className="muted">

                                                        {reading.timestamp
                                                            ? new Date(
                                                                reading.timestamp
                                                            ).toLocaleTimeString(
                                                                [],
                                                                {
                                                                    hour: "2-digit",
                                                                    minute: "2-digit",
                                                                }
                                                            )
                                                            : "—"}

                                                    </td>


                                                    <td className="strong-cell">

                                                        {reading.substation ||
                                                            "—"}

                                                    </td>


                                                    <td>

                                                        {reading.feeder ||
                                                            "—"}

                                                    </td>


                                                    <td className="demand-cell">

                                                        {Number.isFinite(
                                                            Number(
                                                                reading.demand_mw
                                                            )
                                                        )
                                                            ? Number(
                                                                reading.demand_mw
                                                            ).toFixed(
                                                                2
                                                            )
                                                            : "—"}

                                                        <span>
                                                            {" "}
                                                            MW
                                                        </span>

                                                    </td>


                                                    <td>

                                                        <span
                                                            className={
                                                                `source-tag ${
                                                                    reading.source ===
                                                                    "OCR"
                                                                        ? "ocr"
                                                                        : "scada"
                                                                }`
                                                            }
                                                        >

                                                            {reading.source ||
                                                                "SCADA"}

                                                        </span>

                                                    </td>


                                                    <td>

                                                        <span className="reading-status">

                                                            <i></i>

                                                            {reading.status ||
                                                                "Active"}

                                                        </span>

                                                    </td>

                                                </tr>
                                            )
                                        )}

                                </tbody>

                            </table>

                        </div>


                        <div className="table-footer">

                            <span>
                                Auto-refreshing every
                                5 seconds
                            </span>

                            <span>
                                Last dashboard update:
                                {" "}
                                {lastUpdatedText}
                            </span>

                        </div>

                    </section>


                    {/* FOOTER */}

                    <footer className="dashboard-footer">

                        <span>
                            ESCOM Demand Monitoring &
                            Forecasting System
                        </span>

                        <span>
                            Final Year Project
                        </span>

                    </footer>

                </main>

            </div>

        </div>
    );
}


/* =========================================================
   ICONS
========================================================= */

function DashboardIcon() {
    return (
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
        >
            <rect
                x="4"
                y="4"
                width="6"
                height="6"
                rx="1"
            />

            <rect
                x="14"
                y="4"
                width="6"
                height="6"
                rx="1"
            />

            <rect
                x="4"
                y="14"
                width="6"
                height="6"
                rx="1"
            />

            <rect
                x="14"
                y="14"
                width="6"
                height="6"
                rx="1"
            />
        </svg>
    );
}


function SubstationIcon() {
    return (
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
        >
            <path d="M4 19h16" />
            <path d="M7 19V9" />
            <path d="M12 19V5" />
            <path d="M17 19v-7" />

            <circle
                cx="7"
                cy="9"
                r="1.5"
            />

            <circle
                cx="12"
                cy="5"
                r="1.5"
            />

            <circle
                cx="17"
                cy="12"
                r="1.5"
            />
        </svg>
    );
}


function ForecastIcon() {
    return (
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
        >
            <path d="M4 19h16" />
            <path d="M5 16l4-5 3 2 6-7" />
            <path d="M15 6h3v3" />
        </svg>
    );
}


function DatabaseIcon() {
    return (
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
        >
            <ellipse
                cx="12"
                cy="5"
                rx="7"
                ry="3"
            />

            <path d="M5 5v7c0 2 3 3 7 3s7-1 7-3V5" />

            <path d="M5 12v7c0 2 3 3 7 3s7-1 7-3v-7" />
        </svg>
    );
}


function SettingsIcon() {
    return (
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
        >
            <circle
                cx="12"
                cy="12"
                r="3"
            />

            <path d="M19 12a7 7 0 0 0-.1-1.2l2-1.5-2-3.4-2.3 1a7 7 0 0 0-2-1.2L14.3 3h-4.6l-.4 2.7a7 7 0 0 0-2 1.2l-2.3-1-2 3.4 2 1.5A7 7 0 0 0 5 12c0 .4 0 .8.1 1.2l-2 1.5 2 3.4 2.3-1a7 7 0 0 0 2 1.2l.4 2.7h4.6l.4-2.7a7 7 0 0 0 2-1.2l2.3 1 2-3.4-2-1.5c.1-.4.1-.8.1-1.2z" />
        </svg>
    );
}


function BellIcon() {
    return (
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
        >
            <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" />

            <path d="M10 21h4" />
        </svg>
    );
}
function OCRIcon() {
    return (
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
        >
            <rect
                x="3"
                y="5"
                width="18"
                height="14"
                rx="2"
            />
            <circle
                cx="12"
                cy="12"
                r="3"
            />
            <path d="M7 9h.01M17 15h.01" />
        </svg>
    );
}

export default DashboardPage;
