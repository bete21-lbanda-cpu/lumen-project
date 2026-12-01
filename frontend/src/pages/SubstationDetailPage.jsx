import { useEffect, useMemo, useState } from "react";

import api from "../api/api";

import "../styles.css";
import "./SubstationDetailPage.css";

function SubstationDetailPage({
    substationName,
    onBack,
}) {

    /* =========================================================
       STATE
    ========================================================= */

    const [readings, setReadings] =
        useState([]);

    const [loading, setLoading] =
        useState(true);

    const [error, setError] =
        useState("");

    const [hoveredPoint, setHoveredPoint] =
        useState(null);


    /* =========================================================
       FETCH DATA
       
       Data flow:
       
       PostgreSQL
            ↓
       FastAPI
            ↓
       /demand-readings/raw
            ↓
       React
       
       The page refreshes every 5 seconds so that the
       demonstration can reflect newly available readings.
    ========================================================= */

    useEffect(() => {

        let cancelled = false;


        const fetchReadings = async () => {

            try {

                setError("");


                const response =
                    await api.get(
                        "/demand-readings/raw"
                    );


                if (!cancelled) {

                    setReadings(
                        Array.isArray(
                            response.data
                        )
                            ? response.data
                            : []
                    );

                }

            } catch (err) {

                console.error(
                    "Failed to load substation data:",
                    err
                );


                if (!cancelled) {

                    setError(
                        "Unable to load substation data."
                    );

                }

            } finally {

                if (!cancelled) {

                    setLoading(false);

                }

            }

        };


        /* Initial request */
        fetchReadings();


        /* -----------------------------------------------------
           Refresh every 5 seconds.

           This is part of the historical-data replay
           demonstration and does NOT represent a live
           SCADA connection.
        ----------------------------------------------------- */

        const interval =
            setInterval(
                fetchReadings,
                5000
            );


        return () => {

            cancelled = true;

            clearInterval(
                interval
            );

        };

    }, []);


    /* =========================================================
       FILTER SELECTED SUBSTATION
    ========================================================= */

    const substationReadings =
        useMemo(() => {

            if (!substationName) {
                return [];
            }


            return readings.filter(
                (reading) =>
                    reading.substation ===
                    substationName
            );

        }, [
            readings,
            substationName,
        ]);


    /* =========================================================
       LATEST READING
    ========================================================= */

    const latestReading =
        useMemo(() => {

            if (
                substationReadings.length ===
                0
            ) {

                return null;

            }


            return [
                ...substationReadings,
            ].sort(
                (a, b) =>
                    new Date(b.timestamp) -
                    new Date(a.timestamp)
            )[0];

        }, [
            substationReadings,
        ]);


    /* =========================================================
       FEEDERS
    ========================================================= */

    const feeders =
        useMemo(() => {

            return [
                ...new Set(
                    substationReadings
                        .map(
                            (reading) =>
                                reading.feeder
                        )
                        .filter(Boolean)
                ),
            ].sort();

        }, [
            substationReadings,
        ]);


    /* =========================================================
       CURRENT SUBSTATION DEMAND
       
       We take the latest available reading from each
       feeder and sum those feeder values.
    ========================================================= */

    const currentDemand =
        useMemo(() => {

            if (
                substationReadings.length ===
                0
            ) {

                return 0;

            }


            const latestByFeeder =
                new Map();


            [
                ...substationReadings,
            ]
                .sort(
                    (a, b) =>
                        new Date(b.timestamp) -
                        new Date(a.timestamp)
                )
                .forEach(
                    (reading) => {

                        const feederKey =
                            reading.feeder ||
                            "unknown";


                        if (
                            !latestByFeeder.has(
                                feederKey
                            )
                        ) {

                            latestByFeeder.set(
                                feederKey,
                                reading
                            );

                        }

                    }
                );


            return [
                ...latestByFeeder.values(),
            ].reduce(
                (
                    total,
                    reading
                ) =>
                    total +
                    Number(
                        reading.demand_mw ||
                        0
                    ),
                0
            );

        }, [
            substationReadings,
        ]);


    /* =========================================================
       BUILD SUBSTATION TIME SERIES
       
       The database contains feeder-level readings.
       
       Readings belonging to the same timestamp are
       aggregated to produce total substation demand.
    ========================================================= */

    const demandTrend =
        useMemo(() => {

            const timestampGroups =
                new Map();


            substationReadings.forEach(
                (reading) => {

                    if (
                        !reading.timestamp
                    ) {

                        return;

                    }


                    const timestamp =
                        new Date(
                            reading.timestamp
                        ).getTime();


                    if (
                        Number.isNaN(
                            timestamp
                        )
                    ) {

                        return;

                    }


                    if (
                        !timestampGroups.has(
                            timestamp
                        )
                    ) {

                        timestampGroups.set(
                            timestamp,
                            0
                        );

                    }


                    timestampGroups.set(
                        timestamp,
                        timestampGroups.get(
                            timestamp
                        ) +
                            Number(
                                reading.demand_mw ||
                                0
                            )
                    );

                }
            );


            return Array.from(
                timestampGroups.entries()
            )
                .map(
                    ([
                        timestamp,
                        demand,
                    ]) => ({
                        timestamp,
                        demand,
                    })
                )
                .sort(
                    (a, b) =>
                        a.timestamp -
                        b.timestamp
                )
                .slice(-12);

        }, [
            substationReadings,
        ]);


    /* =========================================================
       CHART CALCULATIONS
    ========================================================= */

    const chart =
        useMemo(() => {

            if (
                demandTrend.length ===
                0
            ) {

                return null;

            }


            const width = 760;

            const height = 300;

            const paddingLeft = 58;

            const paddingRight = 25;

            const paddingTop = 25;

            const paddingBottom = 45;


            const chartWidth =
                width -
                paddingLeft -
                paddingRight;


            const chartHeight =
                height -
                paddingTop -
                paddingBottom;


            const values =
                demandTrend.map(
                    (point) =>
                        point.demand
                );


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


            const extra =
                range === 0
                    ? Math.max(
                        dataMax * 0.1,
                        1
                    )
                    : range * 0.15;


            const minValue =
                Math.max(
                    0,
                    dataMin - extra
                );


            const maxValue =
                dataMax + extra;


            const valueRange =
                maxValue -
                minValue;


            const points =
                demandTrend.map(
                    (
                        point,
                        index
                    ) => {

                        const x =
                            demandTrend.length ===
                            1

                                ? paddingLeft +
                                  chartWidth /
                                      2

                                : paddingLeft +
                                  (index /
                                      (demandTrend.length -
                                          1)) *
                                      chartWidth;


                        const y =
                            paddingTop +
                            chartHeight -
                            ((point.demand -
                                minValue) /
                                valueRange) *
                                chartHeight;


                        return {
                            ...point,
                            x,
                            y,
                        };

                    }
                );


            const path =
                points
                    .map(
                        (
                            point,
                            index
                        ) =>
                            `${
                                index ===
                                0
                                    ? "M"
                                    : "L"
                            } ${
                                point.x
                            } ${
                                point.y
                            }`
                    )
                    .join(" ");


            /* Y-axis labels */

            const yLabels =
                Array.from(
                    {
                        length: 5,
                    },
                    (
                        _,
                        index
                    ) => {

                        const value =
                            minValue +
                            ((maxValue -
                                minValue) *
                                index) /
                                4;


                        const y =
                            paddingTop +
                            chartHeight -
                            (index / 4) *
                                chartHeight;


                        return {
                            value,
                            y,
                        };

                    }
                );


            return {
                width,
                height,
                paddingLeft,
                paddingRight,
                paddingTop,
                paddingBottom,
                points,
                path,
                yLabels,
            };

        }, [
            demandTrend,
        ]);


    /* =========================================================
       STATUS
    ========================================================= */

    const status =
        latestReading?.status
            ?.toLowerCase() ===
        "inactive"
            ? "Inactive"
            : "Active";


    /* =========================================================
       DATA SOURCES
    ========================================================= */

    const sources =
        useMemo(() => {

            return [
                ...new Set(
                    substationReadings
                        .map(
                            (reading) =>
                                reading.source
                        )
                        .filter(Boolean)
                ),
            ];

        }, [
            substationReadings,
        ]);


    /* =========================================================
       FORMAT DEMAND
    ========================================================= */

    const formatDemand =
        (value) => {

            const number =
                Number(value);


            if (
                !Number.isFinite(
                    number
                )
            ) {

                return "—";

            }


            return number.toFixed(2);

        };


    /* =========================================================
       LOADING
    ========================================================= */

    if (loading) {

        return (

            <div className="substation-detail-page">

                <div className="substation-detail-loading">

                    Loading substation information...

                </div>

            </div>

        );

    }


    /* =========================================================
       ERROR
    ========================================================= */

    if (error) {

        return (

            <div className="substation-detail-page">

                <div className="substation-detail-error">

                    <h2>
                        Unable to load data
                    </h2>


                    <p>
                        {error}
                    </p>


                    <button
                        className="detail-back-button"
                        onClick={onBack}
                    >

                        ← Back to Substations

                    </button>

                </div>

            </div>

        );

    }


    /* =========================================================
       PAGE
    ========================================================= */

    return (

        <div className="substation-detail-page">


            {/* =====================================================
                HEADER
            ===================================================== */}

            <header className="substation-detail-header">


                <div>

                    <button
                        className="detail-back-button"
                        onClick={onBack}
                    >

                        ← Back to Substations

                    </button>


                    <div className="substation-detail-title">

                        <span className="detail-label">
                            SUBSTATION
                        </span>


                        <h1>
                            {substationName}
                        </h1>


                        <p>
                            Substation demand and monitoring
                            overview
                        </p>

                    </div>

                </div>


                <div className="detail-header-status">

                    <span
                        className={`status-dot ${
                            status === "Active"
                                ? "status-active"
                                : "status-inactive"
                        }`}
                    ></span>


                    {status}

                </div>


            </header>



            {/* =====================================================
                NO DATA
            ===================================================== */}

            {substationReadings.length ===
            0 ? (

                <div className="substation-no-data">

                    <h2>
                        No readings available
                    </h2>


                    <p>
                        There are currently no demand
                        readings available for this
                        substation.
                    </p>

                </div>

            ) : (

                <>


                    {/* =================================================
                        KPI CARDS
                    ================================================= */}

                    <section className="substation-detail-kpis">


                        {/* CURRENT DEMAND */}

                        <div className="detail-kpi-card">

                            <span className="detail-kpi-label">
                                CURRENT DEMAND
                            </span>


                            <strong>

                                {formatDemand(
                                    currentDemand
                                )}

                                <small>
                                    {" "}MW
                                </small>

                            </strong>


                            <p>
                                Latest available demand
                            </p>

                        </div>



                        {/* FEEDERS */}

                        <div className="detail-kpi-card">

                            <span className="detail-kpi-label">
                                FEEDERS
                            </span>


                            <strong>
                                {feeders.length}
                            </strong>


                            <p>
                                Monitored feeders
                            </p>

                        </div>



                        {/* DATA SOURCE */}

                        <div className="detail-kpi-card">

                            <span className="detail-kpi-label">
                                DATA SOURCE
                            </span>


                            <strong className="detail-kpi-source">

                                {sources.length >
                                0

                                    ? sources.join(
                                        " + "
                                    )

                                    : "Unknown"}

                            </strong>


                            <p>
                                Current monitoring source
                            </p>

                        </div>



                        {/* STATUS */}

                        <div className="detail-kpi-card">

                            <span className="detail-kpi-label">
                                STATUS
                            </span>


                            <strong
                                className={
                                    status ===
                                    "Active"

                                        ? "detail-active-text"

                                        : "detail-inactive-text"
                                }
                            >

                                {status}

                            </strong>


                            <p>
                                Database status
                            </p>

                        </div>


                    </section>



                    {/* =================================================
                        DEMAND TREND + LATEST READING
                    ================================================= */}

                    <section className="substation-detail-grid">


                        {/* =================================================
                            DEMAND TREND
                        ================================================= */}

                        <div className="substation-detail-card demand-trend-card">


                            <div className="detail-card-header">

                                <div>

                                    <h2>
                                        Demand Trend
                                    </h2>


                                    <p>
                                        Total substation demand over
                                        the latest available readings
                                    </p>

                                </div>


                                <span className="trend-unit">
                                    MW
                                </span>

                            </div>


                            {chart ? (

                                <div className="demand-line-chart">

                                    <svg
                                        viewBox={`0 0 ${chart.width} ${chart.height}`}
                                        preserveAspectRatio="none"
                                        className="demand-chart-svg"
                                    >


                                        {/* ==========================
                                            HORIZONTAL GRID LINES
                                        ========================== */}

                                        {chart.yLabels.map(
                                            (
                                                label,
                                                index
                                            ) => (

                                                <g
                                                    key={`grid-${index}`}
                                                >

                                                    <line
                                                        x1={
                                                            chart.paddingLeft
                                                        }
                                                        x2={
                                                            chart.width -
                                                            chart.paddingRight
                                                        }
                                                        y1={
                                                            label.y
                                                        }
                                                        y2={
                                                            label.y
                                                        }
                                                        className="chart-grid-line"
                                                    />


                                                    <text
                                                        x={
                                                            chart.paddingLeft -
                                                            10
                                                        }
                                                        y={
                                                            label.y +
                                                            4
                                                        }
                                                        textAnchor="end"
                                                        className="chart-axis-label"
                                                    >

                                                        {label.value.toFixed(
                                                            1
                                                        )}

                                                    </text>

                                                </g>

                                            )
                                        )}



                                        {/* ==========================
                                            X AXIS
                                        ========================== */}

                                        <line
                                            x1={
                                                chart.paddingLeft
                                            }
                                            x2={
                                                chart.width -
                                                chart.paddingRight
                                            }
                                            y1={
                                                chart.height -
                                                chart.paddingBottom
                                            }
                                            y2={
                                                chart.height -
                                                chart.paddingBottom
                                            }
                                            className="chart-axis-line"
                                        />



                                        {/* ==========================
                                            DEMAND LINE
                                        ========================== */}

                                        <path
                                            d={
                                                chart.path
                                            }
                                            className="demand-line"
                                            fill="none"
                                        />



                                        {/* ==========================
                                            DATA POINTS
                                        ========================== */}

                                        {chart.points.map(
                                            (
                                                point,
                                                index
                                            ) => (

                                                <g
                                                    key={`point-${index}`}
                                                    onMouseEnter={() =>
                                                        setHoveredPoint(
                                                            point
                                                        )
                                                    }
                                                    onMouseLeave={() =>
                                                        setHoveredPoint(
                                                            null
                                                        )
                                                    }
                                                >

                                                    <circle
                                                        cx={
                                                            point.x
                                                        }
                                                        cy={
                                                            point.y
                                                        }
                                                        r="5"
                                                        className="demand-point"
                                                    />


                                                    <circle
                                                        cx={
                                                            point.x
                                                        }
                                                        cy={
                                                            point.y
                                                        }
                                                        r="14"
                                                        className="demand-hover-area"
                                                    />

                                                </g>

                                            )
                                        )}



                                        {/* ==========================
                                            X AXIS LABELS
                                        ========================== */}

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
                                                        key={`time-${index}`}
                                                        x={
                                                            point.x
                                                        }
                                                        y={
                                                            chart.height -
                                                            15
                                                        }
                                                        textAnchor="middle"
                                                        className="chart-time-label"
                                                    >

                                                        {date.toLocaleTimeString(
                                                            [],
                                                            {
                                                                hour: "2-digit",
                                                                minute: "2-digit",
                                                            }
                                                        )}

                                                    </text>

                                                );

                                            }
                                        )}

                                    </svg>



                                    {/* ==========================
                                        TOOLTIP
                                    ========================== */}

                                    {hoveredPoint && (

                                        <div
                                            className="demand-chart-tooltip"
                                            style={{
                                                left: `${
                                                    (hoveredPoint.x /
                                                        chart.width) *
                                                    100
                                                }%`,
                                                top: `${
                                                    (hoveredPoint.y /
                                                        chart.height) *
                                                    100
                                                }%`,
                                            }}
                                        >

                                            <strong>

                                                {hoveredPoint.demand.toFixed(
                                                    2
                                                )}{" "}
                                                MW

                                            </strong>


                                            <span>

                                                {new Date(
                                                    hoveredPoint.timestamp
                                                ).toLocaleString()}

                                            </span>

                                        </div>

                                    )}

                                </div>

                            ) : (

                                <div className="chart-empty">

                                    No trend data available.

                                </div>

                            )}

                        </div>



                        {/* =================================================
                            LATEST READING
                        ================================================= */}

                        <div className="substation-detail-card">


                            <div className="detail-card-header">

                                <div>

                                    <h2>
                                        Latest Reading
                                    </h2>


                                    <p>
                                        Most recent measurement received
                                    </p>

                                </div>

                            </div>


                            <div className="latest-reading-box">


                                <div>

                                    <span>
                                        Demand
                                    </span>


                                    <strong>

                                        {formatDemand(
                                            latestReading?.demand_mw
                                        )}{" "}
                                        MW

                                    </strong>

                                </div>


                                <div>

                                    <span>
                                        Feeder
                                    </span>


                                    <strong>
                                        {latestReading?.feeder ||
                                            "Unknown"}
                                    </strong>

                                </div>


                                <div>

                                    <span>
                                        Source
                                    </span>


                                    <strong>
                                        {latestReading?.source ||
                                            "Unknown"}
                                    </strong>

                                </div>


                                <div>

                                    <span>
                                        Validation
                                    </span>


                                    <strong>
                                        {latestReading?.validation_status ||
                                            "Unknown"}
                                    </strong>

                                </div>


                                <div>

                                    <span>
                                        Timestamp
                                    </span>


                                    <strong>

                                        {latestReading?.timestamp

                                            ? new Date(
                                                latestReading.timestamp
                                            ).toLocaleString()

                                            : "Unknown"}

                                    </strong>

                                </div>


                            </div>


                        </div>


                    </section>



                    {/* =================================================
                        FEEDERS
                    ================================================= */}

                    <section className="substation-detail-card feeders-card">


                        <div className="detail-card-header">

                            <div>

                                <h2>
                                    Feeders
                                </h2>


                                <p>
                                    Feeders currently represented in
                                    the database for this substation
                                </p>

                            </div>

                        </div>


                        <div className="feeder-list">


                            {feeders.map(
                                (feeder) => {

                                    const feederReadings =
                                        substationReadings.filter(
                                            (reading) =>
                                                reading.feeder ===
                                                feeder
                                        );


                                    const latestFeederReading =
                                        [
                                            ...feederReadings,
                                        ].sort(
                                            (a, b) =>
                                                new Date(
                                                    b.timestamp
                                                ) -
                                                new Date(
                                                    a.timestamp
                                                )
                                        )[0];


                                    return (

                                        <div
                                            className="feeder-row"
                                            key={feeder}
                                        >


                                            {/* FEEDER NAME */}

                                            <div className="feeder-name">

                                                <span className="feeder-indicator"></span>


                                                <strong>
                                                    {feeder}
                                                </strong>

                                            </div>



                                            {/* DEMAND */}

                                            <div className="feeder-demand">

                                                <span>
                                                    Demand
                                                </span>


                                                <strong>

                                                    {formatDemand(
                                                        latestFeederReading?.demand_mw
                                                    )}{" "}
                                                    MW

                                                </strong>

                                            </div>



                                            {/* SOURCE */}

                                            <div className="feeder-source">

                                                <span>
                                                    Source
                                                </span>


                                                <strong>
                                                    {latestFeederReading?.source ||
                                                        "Unknown"}
                                                </strong>

                                            </div>



                                            {/* STATUS */}

                                            <div className="feeder-status">

                                                <span
                                                    className={`status-pill ${
                                                        latestFeederReading?.status
                                                            ?.toLowerCase() ===
                                                        "inactive"
                                                            ? "inactive"
                                                            : "active"
                                                    }`}
                                                >

                                                    {latestFeederReading?.status ||
                                                        "Active"}

                                                </span>

                                            </div>


                                        </div>

                                    );

                                }
                            )}


                        </div>


                    </section>


                </>

            )}


        </div>

    );

}


export default SubstationDetailPage;