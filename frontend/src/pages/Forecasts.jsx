import { useEffect, useMemo, useState } from "react";
import api from "../api/api";
import "./ForecastsPage.css";

/* =========================================================
   SIDEBAR ICONS
========================================================= */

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
            <path d="M8 20v-6h8v6" />
            <path d="M12 4v5" />
            <path d="M9 9h6" />
        </svg>
    );
}
function OCRIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect x="3" y="5" width="18" height="14" rx="2" />
            <circle cx="12" cy="12" r="3" />
            <path d="M7 5l1.5-2h7L17 5" />
        </svg>
    );
}

function InputsIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 6h16" />
            <path d="M4 12h16" />
            <path d="M4 18h16" />
            <circle cx="9" cy="6" r="2" />
            <circle cx="15" cy="12" r="2" />
            <circle cx="11" cy="18" r="2" />
        </svg>
    );
}

function ForecastIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 17l5-5 4 3 7-8" />
            <path d="M17 7h3v3" />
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


/* =========================================================
   FORECASTS PAGE
========================================================= */

function Forecasts({
    onHome,
    onForecastInputs,
    onDatabase,
    onSubstations,
    onOCRMonitoring,
    onSettings,
}) {

    const [forecasts, setForecasts] = useState([]);
    const [evaluation, setEvaluation] = useState(null);
    const [replayedActuals, setReplayedActuals] = useState([]);

    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");


    /* =====================================================
       LOAD FORECAST DATA
    ===================================================== */

    useEffect(() => {

        let cancelled = false;

        const fetchForecastData = async () => {

            try {

                setError("");

                const forecastResponse =
                    await api.get("/system-forecasts/");

                let evaluationData = null;

                try {

                    const evaluationResponse =
                        await api.get("/forecast-evaluation/");

                    evaluationData =
                        evaluationResponse.data;

                } catch (err) {

                    console.warn(
                        "Forecast evaluation unavailable:",
                        err
                    );

                }

                let actualData = [];

                try {

                    const actualResponse =
                        await api.get(
                            "/historical-replay/recent?limit=168"
                        );

                    actualData =
                        Array.isArray(actualResponse.data)
                            ? actualResponse.data
                            : [];

                } catch (err) {

                    console.warn(
                        "Historical replay unavailable:",
                        err
                    );

                }

                if (!cancelled) {

                    setForecasts(
                        Array.isArray(forecastResponse.data)
                            ? forecastResponse.data
                            : []
                    );

                    setEvaluation(evaluationData);

                    setReplayedActuals(actualData);
                }

            } catch (err) {

                console.error(
                    "Unable to retrieve forecast data:",
                    err
                );

                if (!cancelled) {
                    setError(
                        "Unable to retrieve forecast data."
                    );
                }

            } finally {

                if (!cancelled) {
                    setLoading(false);
                }

            }
        };

        fetchForecastData();

        const interval =
            setInterval(
                fetchForecastData,
                30000
            );

        return () => {

            cancelled = true;

            clearInterval(interval);

        };

    }, []);


    /* =====================================================
       LATEST FORECAST
    ===================================================== */

    const latestForecast =
        useMemo(() => {

            if (
                forecasts.length === 0
            ) {
                return null;
            }

            return [...forecasts].sort(
                (a, b) =>
                    new Date(
                        b.forecast_time
                    ) -
                    new Date(
                        a.forecast_time
                    )
            )[0];

        }, [forecasts]);


    /* =====================================================
       RECENT FORECASTS
    ===================================================== */

    const recentForecasts =
        useMemo(() => {

            return [...forecasts]
                .sort(
                    (a, b) =>
                        new Date(
                            b.forecast_time
                        ) -
                        new Date(
                            a.forecast_time
                        )
                )
                .slice(0, 12);

        }, [forecasts]);


    /* =====================================================
       ACTUAL DEMAND LOOKUP
    ===================================================== */

    const actualLookup =
        useMemo(() => {

            const lookup = new Map();

            replayedActuals.forEach(
                (actual) => {

                    if (
                        actual.source_timestamp
                    ) {

                        lookup.set(
                            new Date(
                                actual.source_timestamp
                            ).getTime(),

                            Number(
                                actual.demand_mw
                            )
                        );

                    }

                }
            );

            return lookup;

        }, [replayedActuals]);


    /* =====================================================
       LATEST ACTUAL
    ===================================================== */

    const latestActual =
        useMemo(() => {

            if (
                replayedActuals.length === 0
            ) {
                return null;
            }

            return [...replayedActuals].sort(
                (a, b) =>
                    new Date(
                        b.source_timestamp
                    ) -
                    new Date(
                        a.source_timestamp
                    )
            )[0];

        }, [replayedActuals]);


    /* =====================================================
       CHART DATA
    ===================================================== */

    const chartData =
        useMemo(() => {

            return [...forecasts]
                .sort(
                    (a, b) =>
                        new Date(
                            a.forecast_time
                        ) -
                        new Date(
                            b.forecast_time
                        )
                )
                .slice(-12)
                .map(
                    (forecast) => {

                        const timestamp =
                            new Date(
                                forecast.forecast_time
                            ).getTime();

                        return {
                            timestamp,

                            forecast:
                                Number(
                                    forecast.predicted_demand_mw
                                ),

                            actual:
                                actualLookup.get(
                                    timestamp
                                ),
                        };

                    }
                );

        }, [
            forecasts,
            actualLookup,
        ]);


    /* =====================================================
       CHART
    ===================================================== */

    const chart =
        useMemo(() => {

            if (
                chartData.length === 0
            ) {
                return null;
            }

            const width = 900;
            const height = 360;

            const left = 65;
            const right = 25;
            const top = 25;
            const bottom = 50;

            const chartWidth =
                width -
                left -
                right;

            const chartHeight =
                height -
                top -
                bottom;

            const values = [];

            chartData.forEach(
                (point) => {

                    if (
                        Number.isFinite(
                            point.forecast
                        )
                    ) {
                        values.push(
                            point.forecast
                        );
                    }

                    if (
                        Number.isFinite(
                            point.actual
                        )
                    ) {
                        values.push(
                            point.actual
                        );
                    }

                }
            );

            if (
                values.length === 0
            ) {
                return null;
            }

            const dataMin =
                Math.min(
                    ...values
                );

            const dataMax =
                Math.max(
                    ...values
                );

            const range =
                dataMax -
                dataMin;

            const padding =
                range === 0
                    ? Math.max(
                          dataMax * 0.1,
                          10
                      )
                    : range * 0.15;

            const minValue =
                Math.max(
                    0,
                    dataMin - padding
                );

            const maxValue =
                dataMax + padding;

            const valueRange =
                maxValue -
                minValue;

            const points =
                chartData.map(
                    (
                        point,
                        index
                    ) => {

                        const x =
                            chartData.length === 1
                                ? left +
                                  chartWidth / 2
                                : left +
                                  (
                                      index /
                                      (
                                          chartData.length -
                                          1
                                      )
                                  ) *
                                  chartWidth;

                        const forecastY =
                            top +
                            chartHeight -
                            (
                                (
                                    point.forecast -
                                    minValue
                                ) /
                                valueRange
                            ) *
                            chartHeight;

                        let actualY =
                            null;

                        if (
                            Number.isFinite(
                                point.actual
                            )
                        ) {

                            actualY =
                                top +
                                chartHeight -
                                (
                                    (
                                        point.actual -
                                        minValue
                                    ) /
                                    valueRange
                                ) *
                                chartHeight;

                        }

                        return {
                            ...point,
                            x,
                            forecastY,
                            actualY,
                        };

                    }
                );

            const forecastPath =
                points
                    .map(
                        (
                            point,
                            index
                        ) =>
                            `${
                                index === 0
                                    ? "M"
                                    : "L"
                            } ${point.x} ${
                                point.forecastY
                            }`
                    )
                    .join(" ");

            const actualPoints =
                points.filter(
                    (point) =>
                        point.actualY !==
                        null
                );

            const actualPath =
                actualPoints.length
                    ? actualPoints
                          .map(
                              (
                                  point,
                                  index
                              ) =>
                                  `${
                                      index === 0
                                          ? "M"
                                          : "L"
                                  } ${
                                      point.x
                                  } ${
                                      point.actualY
                                  }`
                          )
                          .join(" ")
                    : "";

            return {
                width,
                height,
                left,
                right,
                top,
                bottom,
                points,
                forecastPath,
                actualPath,
                minValue,
                maxValue,
            };

        }, [chartData]);


    /* =====================================================
       FORMATTERS
    ===================================================== */

    const formatNumber = (
        value,
        decimals = 1
    ) => {

        const number =
            Number(value);

        if (
            !Number.isFinite(
                number
            )
        ) {
            return "—";
        }

        return number.toFixed(
            decimals
        );
    };


    const formatDateTime = (
        value
    ) => {

        if (!value) {
            return "—";
        }

        const date =
            new Date(value);

        if (
            Number.isNaN(
                date.getTime()
            )
        ) {
            return "—";
        }

        return date.toLocaleString();
    };


    /* =====================================================
       PAGE
    ===================================================== */

    return (

        <div className="forecasts-page">

            {/* =================================================
               SIDEBAR
            ================================================= */}

            <aside className="forecasts-sidebar">

                {/* LUMEN LOGO */}

                <div className="forecasts-sidebar-brand">

                    <img
                        src="/images/lumen-logo-transparent.png"
                        alt="LUMEN"
                        className="forecasts-logo"
                    />

                </div>


                {/* DASHBOARD */}

                <button
                    className="forecasts-nav-item"
                    onClick={onHome}
                    type="button"
                >

                    <DashboardIcon />

                    <span>
                        Dashboard
                    </span>

                </button>


                {/* MONITORING */}

                <div className="forecasts-nav-group">

                    <div className="forecasts-nav-heading">
                        MONITORING
                    </div>

                    <button
                        className="forecasts-nav-item"
                        onClick={onSubstations}
                        type="button"
                    >

                        <SubstationIcon />

                        <span>
                            Substations
                        </span>

                    </button>
<button
    className="forecasts-nav-item"
    onClick={onOCRMonitoring}
    type="button"
>
    <OCRIcon />
    <span>OCR Monitoring</span>
</button>

                </div>


                {/* FORECASTING */}

                <div className="forecasts-nav-group">

                    <div className="forecasts-nav-heading">
                        FORECASTING
                    </div>

                    <button
                        className="forecasts-nav-item active"
                        type="button"
                    >

                        <ForecastIcon />

                        <span>
                            Forecasts
                        </span>

                    </button>

                    <button
                        className="forecasts-nav-item"
                        onClick={onForecastInputs}
                        type="button"
                    >

                        <InputsIcon />



                        <span>
                            Forecast Inputs
                        </span>

                    </button>

                </div>


                {/* DATA */}

                <div className="forecasts-nav-group">

                    <div className="forecasts-nav-heading">
                        DATA
                    </div>

                    <button
                        className="forecasts-nav-item"
                        onClick={onDatabase}
                        type="button"
                    >

                        <DatabaseIcon />

                        <span>
                            Database
                        </span>

                    </button>

                </div>


                {/* SIDEBAR BOTTOM */}

                <div className="forecasts-sidebar-bottom">

                    <div className="forecasts-system-status">

                        <span></span>

                        <div>

                            <strong>
                                System Online
                            </strong>

                            <small>
                                Monitoring active
                            </small>

                        </div>

                    </div>

                    <button
                        className="forecasts-nav-item"
                        onClick={onSettings}
                        type="button"
                    >

                        <SettingsIcon />

                        <span>
                            Settings
                        </span>

                    </button>

                </div>

            </aside>


            {/* =================================================
               MAIN CONTENT
            ================================================= */}

            <main className="forecasts-main">


                {/* PAGE HEADER */}

                <section className="forecasts-page-heading">

                    <div>

                        <span>
                            FORECASTING
                        </span>

                        <h1>
                            Load Forecasting
                        </h1>

                        <p>
                            Saved legacy LSTM forecasts and model evaluation. Live inference is not connected.
                        </p>

                    </div>

                    <div className="forecasts-online">

                        <span></span>

                        Saved forecasts only

                    </div>

                </section>


                {/* SUMMARY CARDS */}

                <section className="forecasts-summary-grid">


                    <article className="forecasts-summary-card">

                        <div className="forecasts-card-top">

                            <span>
                                NEXT-HOUR FORECAST
                            </span>

                            <b>
                                MW
                            </b>

                        </div>

                        <div className="forecasts-big-number">

                            {loading
                                ? "..."
                                : latestForecast
                                ? formatNumber(
                                      latestForecast.predicted_demand_mw
                                  )
                                : "—"}

                            <small>
                                MW
                            </small>

                        </div>

                        <p>
                            Saved historical prediction
                        </p>

                        <div className="forecasts-card-detail">

                            {latestForecast
                                ? `Forecast for ${formatDateTime(
                                      latestForecast.forecast_time
                                  )}`
                                : "No forecast available"}

                        </div>

                    </article>


                    <article className="forecasts-summary-card">

                        <div className="forecasts-card-top">

                            <span>
                                LATEST SAVED DEMAND
                            </span>

                            <b>
                                MW
                            </b>

                        </div>

                        <div className="forecasts-big-number">

                            {loading
                                ? "..."
                                : latestActual
                                ? formatNumber(
                                      latestActual.demand_mw
                                  )
                                : "—"}

                            <small>
                                MW
                            </small>

                        </div>

                        <p>
                            Historical replay value, not live demand
                        </p>

                        <div className="forecasts-card-detail">

                            {latestActual
                                ? `Updated ${formatDateTime(
                                      latestActual.source_timestamp
                                  )}`
                                : "No actual demand available"}

                        </div>

                    </article>


                    <article className="forecasts-summary-card">

                        <div className="forecasts-card-top">

                            <span>
                                FORECAST MODEL
                            </span>

                            <b>
                                AI
                            </b>

                        </div>

                        <div className="forecasts-model-name">

                            {latestForecast?.model_version ||
                                "LSTM"}

                        </div>

                        <p>
                            Current forecasting model
                        </p>

                        <div className="forecasts-card-detail">

                            {forecasts.length}
                            {" "}
                            forecast records available

                        </div>

                    </article>


                </section>


                {/* =================================================
                   DEMAND FORECAST CHART
                ================================================= */}

                <section className="forecasts-chart-card">

                    <div className="forecasts-section-header">

                        <div>

                            <h2>
                                Demand Forecast
                            </h2>

                            <p>
                                Recent actual system demand
                                compared with predicted demand.
                            </p>

                        </div>

                        <div className="forecasts-legend">

                            <span>
                                <i className="actual"></i>
                                Actual
                            </span>

                            <span>
                                <i className="forecast"></i>
                                Forecast
                            </span>

                        </div>

                    </div>


                    <div className="forecasts-chart-area">

                        {chart ? (

                            <svg
                                viewBox={`0 0 ${chart.width} ${chart.height}`}
                                className="forecasts-chart"
                                role="img"
                                aria-label="Actual versus predicted electricity demand"
                            >

                                {[0, 1, 2, 3, 4].map(
                                    (index) => {

                                        const y =
                                            chart.top +
                                            (
                                                index /
                                                4
                                            ) *
                                            (
                                                chart.height -
                                                chart.top -
                                                chart.bottom
                                            );

                                        const value =
                                            chart.maxValue -
                                            (
                                                index /
                                                4
                                            ) *
                                            (
                                                chart.maxValue -
                                                chart.minValue
                                            );

                                        return (

                                            <g key={index}>

                                                <line
                                                    x1={
                                                        chart.left
                                                    }
                                                    x2={
                                                        chart.width -
                                                        chart.right
                                                    }
                                                    y1={y}
                                                    y2={y}
                                                    className="forecasts-grid-line"
                                                />

                                                <text
                                                    x={
                                                        chart.left -
                                                        10
                                                    }
                                                    y={
                                                        y + 4
                                                    }
                                                    textAnchor="end"
                                                    className="forecasts-axis-label"
                                                >

                                                    {value.toFixed(
                                                        0
                                                    )}

                                                </text>

                                            </g>

                                        );

                                    }
                                )}


                                <path
                                    d={
                                        chart.forecastPath
                                    }
                                    className="forecasts-line forecast-line"
                                />


                                {chart.actualPath && (

                                    <path
                                        d={
                                            chart.actualPath
                                        }
                                        className="forecasts-line actual-line"
                                    />

                                )}


                                {chart.points.map(
                                    (
                                        point,
                                        index
                                    ) => (

                                        <circle
                                            key={
                                                `forecast-${index}`
                                            }
                                            cx={
                                                point.x
                                            }
                                            cy={
                                                point.forecastY
                                            }
                                            r="4"
                                            className="forecast-point"
                                        />

                                    )
                                )}


                                {chart.points
                                    .filter(
                                        (
                                            point
                                        ) =>
                                            point.actualY !==
                                            null
                                    )
                                    .map(
                                        (
                                            point,
                                            index
                                        ) => (

                                            <circle
                                                key={
                                                    `actual-${index}`
                                                }
                                                cx={
                                                    point.x
                                                }
                                                cy={
                                                    point.actualY
                                                }
                                                r="4"
                                                className="actual-point"
                                            />

                                        )
                                    )}


                                {chart.points.map(
                                    (
                                        point,
                                        index
                                    ) => {

                                        const date =
                                            new Date(
                                                point.timestamp
                                            );

                                        return (

                                            <text
                                                key={
                                                    `time-${index}`
                                                }
                                                x={
                                                    point.x
                                                }
                                                y={
                                                    chart.height -
                                                    15
                                                }
                                                textAnchor="middle"
                                                className="forecasts-time-label"
                                            >

                                                {date.toLocaleTimeString(
                                                    [],
                                                    {
                                                        hour:
                                                            "2-digit",
                                                        minute:
                                                            "2-digit",
                                                    }
                                                )}

                                            </text>

                                        );

                                    }
                                )}

                            </svg>

                        ) : (

                            <div className="forecasts-empty">

                                {loading
                                    ? "Loading forecast data..."
                                    : "No forecast data available."}

                            </div>

                        )}

                    </div>

                </section>


                {/* =================================================
                   ACCURACY
                ================================================= */}

                <section className="forecasts-accuracy-section">

                    <div className="forecasts-section-title">

                        <span>
                            MODEL PERFORMANCE
                        </span>

                        <h2>
                            Forecast Accuracy
                        </h2>

                    </div>


                    <div className="forecasts-metrics-grid">


                        <article className="forecasts-metric">

                            <span>
                                MAE
                            </span>

                            <strong>

                                {evaluation?.mae_mw !==
                                    null &&
                                evaluation?.mae_mw !==
                                    undefined
                                    ? formatNumber(
                                          evaluation.mae_mw
                                      )
                                    : "—"}

                                <small>
                                    MW
                                </small>

                            </strong>

                            <p>
                                Mean Absolute Error
                            </p>

                        </article>


                        <article className="forecasts-metric">

                            <span>
                                RMSE
                            </span>

                            <strong>

                                {evaluation?.rmse_mw !==
                                    null &&
                                evaluation?.rmse_mw !==
                                    undefined
                                    ? formatNumber(
                                          evaluation.rmse_mw
                                      )
                                    : "—"}

                                <small>
                                    MW
                                </small>

                            </strong>

                            <p>
                                Root Mean Square Error
                            </p>

                        </article>


                        <article className="forecasts-metric">

                            <span>
                                MAPE
                            </span>

                            <strong>

                                {evaluation?.mape_percent !==
                                    null &&
                                evaluation?.mape_percent !==
                                    undefined
                                    ? formatNumber(
                                          evaluation.mape_percent
                                      )
                                    : "—"}

                                <small>
                                    %
                                </small>

                            </strong>

                            <p>
                                Mean Absolute Percentage Error
                            </p>

                        </article>


                        <article className="forecasts-metric">

                            <span>
                                EVALUATED
                            </span>

                            <strong>
                                {evaluation?.evaluated_count ??
                                    "—"}
                            </strong>

                            <p>
                                Forecasts with actual demand
                            </p>

                        </article>


                    </div>

                </section>


                {/* =================================================
                   HISTORY
                ================================================= */}

                <section className="forecasts-history-card">

                    <div className="forecasts-section-header">

                        <div>

                            <h2>
                                Forecast History
                            </h2>

                            <p>
                                Recently generated system
                                demand forecasts.
                            </p>

                        </div>


                        <div className="forecasts-history-count">

                            <strong>
                                {forecasts.length}
                            </strong>

                            <span>
                                forecasts
                            </span>

                        </div>

                    </div>


                    {error ? (

                        <div className="forecasts-error">
                            {error}
                        </div>

                    ) : recentForecasts.length === 0 ? (

                        <div className="forecasts-empty">

                            {loading
                                ? "Loading forecast records..."
                                : "No forecast records available."}

                        </div>

                    ) : (

                        <div className="forecasts-table-wrap">

                            <table>

                                <thead>

                                    <tr>

                                        <th>
                                            Forecast Time
                                        </th>

                                        <th>
                                            Predicted
                                        </th>

                                        <th>
                                            Actual
                                        </th>

                                        <th>
                                            Error
                                        </th>

                                        <th>
                                            APE
                                        </th>

                                        <th>
                                            Model
                                        </th>

                                    </tr>

                                </thead>


                                <tbody>

                                    {recentForecasts.map(
                                        (
                                            forecast
                                        ) => {

                                            const actual =
                                                actualLookup.get(
                                                    new Date(
                                                        forecast.forecast_time
                                                    ).getTime()
                                                );

                                            const predicted =
                                                Number(
                                                    forecast.predicted_demand_mw
                                                );

                                            const hasActual =
                                                Number.isFinite(
                                                    actual
                                                );

                                            const errorValue =
                                                hasActual
                                                    ? actual -
                                                      predicted
                                                    : null;

                                            const ape =
                                                hasActual &&
                                                actual !== 0
                                                    ? (
                                                          Math.abs(
                                                              errorValue
                                                          ) /
                                                          Math.abs(
                                                              actual
                                                          )
                                                      ) *
                                                      100
                                                    : null;

                                            return (

                                                <tr
                                                    key={
                                                        forecast.system_forecast_id ??
                                                        `${forecast.forecast_time}-${predicted}`
                                                    }
                                                >

                                                    <td>
                                                        {formatDateTime(
                                                            forecast.forecast_time
                                                        )}
                                                    </td>

                                                    <td className="forecast-table-number">

                                                        {formatNumber(
                                                            predicted
                                                        )}
                                                        {" "}
                                                        MW

                                                    </td>

                                                    <td>

                                                        {hasActual
                                                            ? `${formatNumber(
                                                                  actual
                                                              )} MW`
                                                            : "Pending"}

                                                    </td>

                                                    <td>

                                                        {hasActual
                                                            ? `${formatNumber(
                                                                  errorValue
                                                              )} MW`
                                                            : "—"}

                                                    </td>

                                                    <td>

                                                        {ape !==
                                                        null
                                                            ? `${formatNumber(
                                                                  ape
                                                              )}%`
                                                            : "—"}

                                                    </td>

                                                    <td>

                                                        {forecast.model_version ||
                                                            "—"}

                                                    </td>

                                                </tr>

                                            );

                                        }
                                    )}

                                </tbody>

                            </table>

                        </div>

                    )}

                </section>


                {/* =================================================
                   EVALUATION NOTE
                ================================================= */}

                <section className="forecasts-note">

                    <div className="forecasts-note-icon">
                        i
                    </div>

                    <div>

                        <strong>
                            Evaluation note
                        </strong>

                        <p>
                            The accuracy measures shown above
                            are based on forecasts for which
                            corresponding actual demand is
                            available from the historical
                            replay. These operational results
                            should be distinguished from the
                            formal model evaluation used during
                            model selection.
                        </p>

                    </div>

                </section>


            </main>

        </div>

    );
}

export default Forecasts;
