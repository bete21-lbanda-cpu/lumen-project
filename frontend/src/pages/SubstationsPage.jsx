import { useEffect, useMemo, useState } from "react";

import api from "../api/api";

import "../styles.css";

import "./SubstationsPage.css";


function SubstationsPage({
    onBack,
    onForecasts,
    onForecastInputs,
    onDatabase,
    onOCRMonitoring,
    onSettings,
    onViewSubstation,
}) {


    const [substations, setSubstations] = useState([]);

    const [loading, setLoading] = useState(true);

    const [error, setError] = useState("");

    const [searchTerm, setSearchTerm] = useState("");



    /* =========================================================
       FETCH SUBSTATIONS
    ========================================================= */

    useEffect(() => {


        let cancelled = false;


        const fetchSubstations = async () => {


            try {


                setError("");


                const response = await api.get(
                    "/substations/?metadata_only=true"
                );


                if (!cancelled) {


                    setSubstations(

                        Array.isArray(response.data)

                            ? response.data

                            : []

                    );

                }


            } catch (err) {


                console.error(
                    "Unable to retrieve substations:",
                    err
                );


                if (!cancelled) {


                    setError(
                        "Unable to retrieve substation data."
                    );

                }


            } finally {


                if (!cancelled) {

                    setLoading(false);

                }

            }


        };


        fetchSubstations();


        const interval = setInterval(
            fetchSubstations,
            30000
        );


        return () => {


            cancelled = true;


            clearInterval(interval);

        };


    }, []);



    /* =========================================================
       SEARCH
    ========================================================= */

    const filteredSubstations = useMemo(() => {


        const search =
            searchTerm
                .toLowerCase()
                .trim();


        if (!search) {

            return substations;

        }


        return substations.filter(
            (substation) => {


                return (

                    substation.name
                        ?.toLowerCase()
                        .includes(search)

                    ||

                    substation.region
                        ?.toLowerCase()
                        .includes(search)

                );

            }
        );

    }, [

        substations,

        searchTerm,

    ]);



    /* =========================================================
       SUMMARY
    ========================================================= */

    const totalCount =
        substations.length;


    const activeCount =
        substations.filter(
            (substation) =>
                String(
                    substation.status
                ).toLowerCase() === "active"

        ).length;


    const inactiveCount =
        substations.filter(
            (substation) =>
                String(
                    substation.status
                ).toLowerCase() !== "active"

        ).length;



    /* =========================================================
       FORMAT DEMAND
    ========================================================= */

    const formatDemand = (demand) => {

        if (demand == null) return "—";


        const value = Number(demand);


        if (!Number.isFinite(value)) {

            return "—";

        }


        return value.toFixed(2);

    };



    /* =========================================================
       VIEW SUBSTATION
    ========================================================= */

    const handleViewSubstation = (substation) => {


        if (onViewSubstation) {


            onViewSubstation(
                substation.name
            );

        }

    };



    return (

        <div className="substations-page">


            {/* =================================================
                APPLICATION SHELL
            ================================================= */}

            <div className="substations-shell">


                {/* =================================================
                    SIDEBAR
                ================================================= */}

                <aside className="substations-sidebar">


                    {/* LUMEN BRAND */}

                    <div className="substations-sidebar-brand">

                        <img
                            src="/images/lumen-logo-transparent.png"
                            alt="LUMEN"
                            className="substations-logo"
                        />

                    </div>


                    <nav className="substations-navigation">


                        {/* DASHBOARD */}

                        <button
                            className="substations-nav-item"
                            onClick={onBack}
                        >

                            <DashboardIcon />

                            <span>
                                Dashboard
                            </span>

                        </button>



                        {/* MONITORING */}

                        <div className="substations-nav-section">

                            <span className="substations-nav-label">
                                Monitoring
                            </span>


                            <button
                                className="substations-nav-item active"
                            >

                                <SubstationIcon />

                                <span>
                                    Substations
                                </span>

                            </button>

                            <button
    type="button"
    className="substations-nav-item"
    onClick={onOCRMonitoring}
>
    <OCRIcon />
    <span>OCR Monitoring</span>
</button>

                        </div>



                        {/* FORECASTING */}

                        <div className="substations-nav-section">

                            <span className="substations-nav-label">
                                Forecasting
                            </span>


                            <button
                                className="substations-nav-item"
                                onClick={onForecasts}
                            >

                                <ForecastIcon />

                                <span>
                                    Forecasts
                                </span>

                            </button>


                            <button
                                className="substations-nav-item"
                                onClick={onForecastInputs}
                            >

                                <InputsIcon />

                                <span>
                                    Forecast Inputs
                                </span>

                            </button>

                        </div>



                        {/* DATA */}

                        <div className="substations-nav-section">

                            <span className="substations-nav-label">
                                Data
                            </span>


                            <button
                                className="substations-nav-item"
                                onClick={onDatabase}
                            >

                                <DatabaseIcon />

                                <span>
                                    Database
                                </span>

                            </button>

                        </div>


                    </nav>



                    {/* SIDEBAR FOOTER */}

                    <div className="substations-sidebar-footer">


                        <div className="substations-online">

                            <span className="online-dot"></span>


                            <div>

                                <strong>
                                    Reference data loaded
                                </strong>

                                <small>
                                    Live feed unverified
                                </small>

                            </div>

                        </div>


                        <button
                            className="substations-nav-item"
                            onClick={onSettings}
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

                <main className="substations-main">


                    {/* =================================================
                        PAGE HEADER
                    ================================================= */}

                    <section className="substations-page-heading">


                        <div>


                            <span className="substations-eyebrow">
                                NETWORK MONITORING
                            </span>


                            <h1>
                                Substations
                            </h1>


                            <p>
                                Browse saved substation reference data. Current feeder demand and live monitoring are unverified.
                            </p>


                        </div>


                        <div className="substations-system-state">

                            <span></span>

                            Reference data available

                        </div>


                    </section>



                    {/* =================================================
                        SUMMARY CARDS
                    ================================================= */}

                    <section className="substations-summary-grid">


                        <article className="substations-summary-card">


                            <div className="summary-icon">

                                <SubstationIcon />

                            </div>


                            <div>

                                <span>
                                    Total Substations
                                </span>


                                <strong>

                                    {loading
                                        ? "..."
                                        : totalCount}

                                </strong>

                            </div>


                        </article>



                        <article className="substations-summary-card">


                            <div className="summary-icon green">

                                <StatusIcon />

                            </div>


                            <div>

                                <span>
                                    Active
                                </span>


                                <strong className="green-number">

                                    {loading
                                        ? "..."
                                        : activeCount}

                                </strong>

                            </div>


                        </article>



                        <article className="substations-summary-card">


                            <div className="summary-icon amber">

                                <WarningIcon />

                            </div>


                            <div>

                                <span>
                                    Inactive
                                </span>


                                <strong className="amber-number">

                                    {loading
                                        ? "..."
                                        : inactiveCount}

                                </strong>

                            </div>


                        </article>


                    </section>



                    {/* =================================================
                        SUBSTATION NETWORK
                    ================================================= */}

                    <section className="substations-table-card">


                        <div className="substations-table-header">


                            <div>

                                <h2>
                                    Substation Network
                                </h2>

                                <p>
                                    Saved substation names, regions, and feeder counts. Live readings are unavailable in this view.
                                </p>

                            </div>


                            <div className="substations-result-count">

                                {filteredSubstations.length}

                                {" "}

                                {
                                    filteredSubstations.length === 1
                                        ? "Substation"
                                        : "Substations"
                                }

                            </div>


                        </div>



                        {/* SEARCH */}

                        <div className="substations-toolbar">


                            <div className="substations-search">


                                <SearchIcon />


                                <input
                                    type="text"
                                    placeholder="Search by substation name or region..."
                                    value={searchTerm}
                                    onChange={(event) =>
                                        setSearchTerm(
                                            event.target.value
                                        )
                                    }
                                />


                                {searchTerm && (

                                    <button
                                        className="clear-search"
                                        onClick={() =>
                                            setSearchTerm("")
                                        }
                                    >

                                        ×

                                    </button>

                                )}


                            </div>


                        </div>



                        {/* LOADING */}

                        {loading && (

                            <div className="substations-message">

                                <span className="loading-dot"></span>

                                Loading substations...

                            </div>

                        )}



                        {/* ERROR */}

                        {!loading && error && (

                            <div className="substations-error">

                                {error}

                            </div>

                        )}



                        {/* EMPTY */}

                        {!loading &&
                            !error &&
                            filteredSubstations.length === 0 && (

                                <div className="substations-message">

                                    No substations match
                                    your search.

                                </div>

                            )}



                        {/* TABLE */}

                        {!loading &&
                            !error &&
                            filteredSubstations.length > 0 && (

                                <div className="substations-table-wrapper">


                                    <table className="substations-table">


                                        <thead>

                                            <tr>

                                                <th>
                                                    Substation
                                                </th>

                                                <th>
                                                    Region
                                                </th>

                                                <th>
                                                    Current Demand
                                                </th>

                                                <th>
                                                    Feeders
                                                </th>

                                                <th>
                                                    Source
                                                </th>

                                                <th>
                                                    Latest Reading
                                                </th>

                                                <th>
                                                    Status
                                                </th>

                                                <th>
                                                    Action
                                                </th>

                                            </tr>

                                        </thead>


                                        <tbody>

                                            {filteredSubstations.map(
                                                (substation) => (

                                                    <tr
                                                        key={
                                                            substation.substation_id
                                                        }
                                                    >


                                                        <td>


                                                            <div className="substation-name">


                                                                <span
                                                                    className={
                                                                        String(
                                                                            substation.status
                                                                        ).toLowerCase() ===
                                                                            "active"
                                                                            ? "row-status-dot"
                                                                            : "row-status-dot inactive"
                                                                    }
                                                                ></span>


                                                                <div>


                                                                    <strong>

                                                                        {
                                                                            substation.name
                                                                        }

                                                                    </strong>


                                                                    <small>
                                                                        Configured substation
                                                                    </small>


                                                                </div>


                                                            </div>


                                                        </td>



                                                        <td>

                                                            {
                                                                substation.region ||
                                                                "—"
                                                            }

                                                        </td>



                                                        <td>


                                                            <strong className="substation-demand">

                                                                {formatDemand(
                                                                    substation.demand
                                                                )}

                                                                <small>
                                                                    MW
                                                                </small>

                                                            </strong>


                                                        </td>



                                                        <td>


                                                            <span className="feeder-count">

                                                                {
                                                                    substation.feederCount ??
                                                                    0
                                                                }

                                                            </span>


                                                        </td>



                                                        <td>


                                                            <SourceBadge
                                                                source={
                                                                    substation.source
                                                                }
                                                            />


                                                        </td>



                                                        <td className="substation-time">


                                                            {
                                                                substation.latestTimestamp

                                                                    ? new Date(
                                                                        substation.latestTimestamp
                                                                    ).toLocaleString(
                                                                        [],
                                                                        {
                                                                            day: "2-digit",
                                                                            month: "short",
                                                                            hour: "2-digit",
                                                                            minute: "2-digit",
                                                                        }
                                                                    )

                                                                    : "Live reading unverified"
                                                            }


                                                        </td>



                                                        <td>


                                                            <StatusBadge
                                                                status={
                                                                    substation.status
                                                                }
                                                            />


                                                        </td>



                                                        <td>


                                                            <button
                                                                className="view-substation-button"
                                                                onClick={() =>
                                                                    handleViewSubstation(
                                                                        substation
                                                                    )
                                                                }
                                                            >

                                                                View

                                                                <span>
                                                                    →
                                                                </span>

                                                            </button>


                                                        </td>


                                                    </tr>

                                                )
                                            )}

                                        </tbody>


                                    </table>


                                </div>

                            )}



                        <div className="substations-table-footer">

                            <span>
                                Data refreshes automatically
                            </span>

                            <span>

                                {filteredSubstations.length}

                                {" "}

                                results

                            </span>

                        </div>


                    </section>



                    {/* =================================================
                        FOOTER
                    ================================================= */}

                    <footer className="substations-footer">

                        <span>
                            ESCOM Demand Monitoring & Forecasting System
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
   SOURCE BADGE
========================================================= */

function SourceBadge({ source }) {


    const value = source || "—";


    const isOCR =
        value
            .toLowerCase()
            .includes("ocr");


    return (

        <span
            className={
                isOCR
                    ? "source-badge ocr"
                    : "source-badge scada"
            }
        >

            {value}

        </span>

    );

}


/* =========================================================
   STATUS BADGE
========================================================= */

function StatusBadge({ status }) {


    const active =
        String(status)
            .toLowerCase() === "active";


    return (

        <span
            className={
                active
                    ? "status-badge active"
                    : "status-badge inactive"
            }
        >

            <span></span>

            {status || "Unknown"}

        </span>

    );

}


/* =========================================================
   ICONS
========================================================= */

function DashboardIcon() {


    return (

        <svg viewBox="0 0 24 24">

            <rect x="4" y="4" width="6" height="6" rx="1" />

            <rect x="14" y="4" width="6" height="6" rx="1" />

            <rect x="4" y="14" width="6" height="6" rx="1" />

            <rect x="14" y="14" width="6" height="6" rx="1" />

        </svg>

    );

}


function SubstationIcon() {


    return (

        <svg viewBox="0 0 24 24">

            <path d="M4 19h16" />

            <path d="M7 19V9" />

            <path d="M12 19V5" />

            <path d="M17 19v-7" />

            <circle cx="7" cy="9" r="1.5" />

            <circle cx="12" cy="5" r="1.5" />

            <circle cx="17" cy="12" r="1.5" />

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
}function InputsIcon() {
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

        <svg viewBox="0 0 24 24">

            <path d="M4 19h16" />

            <path d="M5 16l4-5 3 2 6-7" />

            <path d="M15 6h3v3" />

        </svg>

    );

}


function DatabaseIcon() {


    return (

        <svg viewBox="0 0 24 24">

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

        <svg viewBox="0 0 24 24">

            <circle
                cx="12"
                cy="12"
                r="3"
            />

            <path d="M19 12a7 7 0 0 0-.1-1.2l2-1.5-2-3.4-2.3 1-2-1.2L14.3 3h-4.6l-.4 2.7-2 1.2-2.3-1-2.3 3.4 2 1.5A7 7 0 0 0 5 12c0 .4 0 .8.1 1.2l-2 1.5 2 3.4 2.3-1 2-1.2.4 2.7h4.6l.4-2.7 2-1.2 2.3 1 2.3-3.4-2-1.5c.1-.4.1-.8.1-1.2z" />

        </svg>

    );

}


function StatusIcon() {


    return (

        <svg viewBox="0 0 24 24">

            <path d="M5 12l4 4L19 6" />

        </svg>

    );

}


function WarningIcon() {


    return (

        <svg viewBox="0 0 24 24">

            <path d="M12 4l9 16H3L12 4z" />

            <path d="M12 9v5" />

            <path d="M12 17h.01" />

        </svg>

    );

}


function SearchIcon() {


    return (

        <svg viewBox="0 0 24 24">

            <circle
                cx="10.5"
                cy="10.5"
                r="6.5"
            />

            <path d="M16 16l5 5" />

        </svg>

    );

}


export default SubstationsPage;
