import { useEffect, useMemo, useState } from "react";
import api from "../api/api";
import "./DatabasePage.css";

/* ============================================================
   ICONS
   ============================================================ */

function DashboardIcon() {
    return (
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
            className="db-nav-icon"
        >
            <rect x="3" y="3" width="7" height="7" rx="1" />
            <rect x="14" y="3" width="7" height="7" rx="1" />
            <rect x="3" y="14" width="7" height="7" rx="1" />
            <rect x="14" y="14" width="7" height="7" rx="1" />
        </svg>
    );
}

function SubstationsIcon() {
    return (
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
            className="db-nav-icon"
        >
            <path d="M12 3v18" />
            <path d="M5 21h14" />
            <path d="M7 21V9l5-4 5 4v12" />
            <path d="M9 12h6" />
            <path d="M9 15h6" />
            <path d="M9 18h6" />
        </svg>
    );
}

function OCRIcon() {
    return (
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
            className="db-nav-icon"
        >
            <rect x="3" y="5" width="18" height="14" rx="2" />
            <circle cx="12" cy="12" r="3" />
            <path d="M7 9h.01M17 15h.01" />
        </svg>
    );
}

function ForecastsIcon() {
    return (
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
            className="db-nav-icon"
        >
            <path d="M4 19V5" />
            <path d="M4 19h17" />
            <path d="M7 15l4-4 3 2 6-7" />
            <path d="M17 6h3v3" />
        </svg>
    );
}

function InputsIcon() {
    return (
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
            className="db-nav-icon"
        >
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
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
            className="db-nav-icon"
        >
            <ellipse cx="12" cy="5" rx="8" ry="3" />
            <path d="M4 5v7c0 1.7 3.6 3 8 3s8-1.3 8-3V5" />
            <path d="M4 12v7c0 1.7 3.6 3 8 3s8-1.3 8-3v-7" />
        </svg>
    );
}

function SettingsIcon() {
    return (
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
            className="db-nav-icon"
        >
            <circle cx="12" cy="12" r="3" />
            <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-1.7 1.7-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.6v.2h-2.4v-.2a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1L8 17l.1-.1A1.7 1.7 0 0 0 8.4 15a1.7 1.7 0 0 0-1.6-1H6.6v-2.4h.2a1.7 1.7 0 0 0 1.6-1A1.7 1.7 0 0 0 8.1 9L8 8.9l1.7-1.7.1.1a1.7 1.7 0 0 0 1.9.3 1.7 1.7 0 0 0 1-1.6v-.2h2.4V6a1.7 1.7 0 0 0 1 1.6 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 9l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.6 1h.2v2.4H21a1.7 1.7 0 0 0-1.6.6Z" />
        </svg>
    );
}

function SearchIcon() {
    return (
        <svg
            viewBox="0 0 24 24"
            aria-hidden="true"
            className="db-search-icon"
        >
            <circle
                cx="10.5"
                cy="10.5"
                r="6.5"
            />
            <path d="M16 16l5 5" />
        </svg>
    );
}

/* ============================================================
   SUMMARY CARD
   ============================================================ */

function SummaryCard({
    title,
    value,
    description,
    icon,
}) {
    return (
        <article className="db-summary-card">
            <div className="db-summary-icon">
                {icon}
            </div>

            <div className="db-summary-text">
                <span>{title}</span>

                <strong>{value}</strong>

                <small>{description}</small>
            </div>
        </article>
    );
}

/* ============================================================
   SOURCE BADGE
   ============================================================ */

function SourceBadge({ source }) {
    const value = source || "Unknown";

    const isOCR = value
        .toLowerCase()
        .includes("ocr");

    return (
        <span
            className={
                isOCR
                    ? "db-source db-source-ocr"
                    : "db-source db-source-scada"
            }
        >
            {value}
        </span>
    );
}

/* ============================================================
   VALIDATION BADGE
   ============================================================ */

function ValidationBadge({ status }) {
    const value = status || "Unknown";

    const accepted =
        value.toLowerCase() === "accepted";

    return (
        <span
            className={
                accepted
                    ? "db-validation db-validation-accepted"
                    : "db-validation db-validation-flagged"
            }
        >
            <span className="db-badge-dot"></span>
            {value}
        </span>
    );
}

/* ============================================================
   STATUS BADGE
   ============================================================ */

function StatusBadge({ status }) {
    const value = status || "Unknown";

    const active =
        value.toLowerCase() === "active";

    return (
        <span
            className={
                active
                    ? "db-status db-status-active"
                    : "db-status db-status-inactive"
            }
        >
            <span className="db-badge-dot"></span>
            {value}
        </span>
    );
}

/* ============================================================
   DATABASE PAGE
   ============================================================ */
export default function DatabasePage({
    onBack,
    onSubstations,
    onForecasts,
    onForecastInputs,
    onSettings,
    onOCRMonitoring,
}) {
    /* ========================================================
       STATE
       ======================================================== */

    const [readings, setReadings] = useState([]);

    const [loading, setLoading] = useState(true);

    const [error, setError] = useState("");

    const [searchTerm, setSearchTerm] =
        useState("");

    const [sourceFilter, setSourceFilter] =
        useState("All");

    const [statusFilter, setStatusFilter] =
        useState("All");

    /* ========================================================
       FETCH RAW DATA
       ======================================================== */

    useEffect(() => {
        let cancelled = false;

        const fetchRawReadings = async () => {
            try {
                setError("");

                const response = await api.get(
                    "/demand-readings/raw?limit=200"
                );

                if (!cancelled) {
                    setReadings(
                        Array.isArray(response.data)
                            ? response.data
                            : []
                    );
                }
            } catch (err) {
                console.error(
                    "Unable to retrieve raw demand data:",
                    err
                );

                if (!cancelled) {
                    setError(
                        "Unable to retrieve raw demand data from PostgreSQL."
                    );
                }
            } finally {
                if (!cancelled) {
                    setLoading(false);
                }
            }
        };

        fetchRawReadings();

        const interval = setInterval(
            fetchRawReadings,
            30000
        );

        return () => {
            cancelled = true;
            clearInterval(interval);
        };
    }, []);

    /* ========================================================
       FILTER DATA
       ======================================================== */

    const filteredReadings = useMemo(() => {
        const search = searchTerm
            .toLowerCase()
            .trim();

        return readings.filter((reading) => {
            const matchesSearch =
                !search ||
                reading.substation
                    ?.toLowerCase()
                    .includes(search) ||
                reading.feeder
                    ?.toLowerCase()
                    .includes(search);

            const matchesSource =
                sourceFilter === "All"
                    ? true
                    : sourceFilter === "OCR"
                    ? reading.source
                          ?.toLowerCase()
                          .includes("ocr")
                    : reading.source ===
                      sourceFilter;

            const matchesStatus =
                statusFilter === "All"
                    ? true
                    : reading.status ===
                      statusFilter;

            return (
                matchesSearch &&
                matchesSource &&
                matchesStatus
            );
        });
    }, [
        readings,
        searchTerm,
        sourceFilter,
        statusFilter,
    ]);

    /* ========================================================
       SUMMARY INFORMATION
       ======================================================== */

    const summary = useMemo(() => {
        const substations = new Set();

        let scada = 0;
        let ocr = 0;

        let active = 0;
        let inactive = 0;

        readings.forEach((reading) => {
            if (reading.substation) {
                substations.add(
                    reading.substation
                );
            }

            if (
                reading.source
                    ?.toLowerCase()
                    .includes("ocr")
            ) {
                ocr += 1;
            } else {
                scada += 1;
            }

            if (
                reading.status === "Active"
            ) {
                active += 1;
            } else {
                inactive += 1;
            }
        });

        return {
            totalReadings: readings.length,
            substations: substations.size,
            scada,
            ocr,
            active,
            inactive,
        };
    }, [readings]);

    /* ========================================================
       NUMBER FORMAT
       ======================================================== */

    const formatNumber = (
        value,
        decimals = 2
    ) => {
        const number = Number(value);

        if (!Number.isFinite(number)) {
            return "—";
        }

        return number.toFixed(decimals);
    };

    /* ========================================================
       RENDER
       ======================================================== */

    return (
        <div className="db-page">

            {/* ==================================================
                SIDEBAR
            ================================================== */}

            <aside className="db-sidebar">

                {/* BRAND */}

                <div className="db-sidebar-brand">
                    <img
                        src="/images/lumen-logo-transparent.png"
                        alt="LUMEN"
                        className="db-logo"
                    />
                </div>

                {/* NAVIGATION */}

                <nav className="db-navigation">

                    {/* DASHBOARD */}

                    <button
                        type="button"
                        className="db-nav-item"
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

                    <div className="db-nav-section">

                        <div className="db-nav-section-title">
                            Monitoring
                        </div>

                        <button
                            type="button"
                            className="db-nav-item"
                            onClick={onSubstations}
                        >
                            <SubstationsIcon />
                            <span>Substations</span>
                        </button>

                        <button
                            type="button"
                            className="db-nav-item"
                            onClick={onOCRMonitoring}
                        >
                            <OCRIcon />
                            <span>OCR Monitoring</span>
                        </button>

                    </div>

                    {/* FORECASTING */}

                    <div className="db-nav-section">

                        <div className="db-nav-section-title">
                            Forecasting
                        </div>

                        <button
                            type="button"
                            className="db-nav-item"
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
                            className="db-nav-item"
                            onClick={() => {
                                if (onForecastInputs) {
                                    onForecastInputs();
                                }
                            }}
                        >
                            <InputsIcon />
                            <span>Forecast Inputs</span>
                        </button>

                    </div>

                    {/* DATA */}

                    <div className="db-nav-section">

                        <div className="db-nav-section-title">
                            Data
                        </div>

                        <button
                            type="button"
                            className="db-nav-item db-nav-item-active"
                        >
                            <DatabaseIcon />
                            <span>Database</span>
                        </button>

                    </div>

                </nav>

                {/* SIDEBAR BOTTOM */}

                <div className="db-sidebar-bottom">

                    <div className="db-system-status">

                        <span className="db-status-dot"></span>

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
                        type="button"
                        className="db-nav-item db-settings-item"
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

            {/* ==================================================
                MAIN
            ================================================== */}

            <main className="db-main">

                {/* PAGE HEADING */}

                <section className="db-page-heading">

                    <div>

                        <div className="db-eyebrow">
                            DATA
                        </div>

                        <h1>
                            Raw Demand Database
                        </h1>

                        <p>
                            Demand readings received from
                            monitored substations through
                            SCADA and OCR acquisition.
                        </p>

                    </div>

                    <div className="db-operational-status">
                        <span></span>
                        Saved records available
                    </div>

                </section>

                {/* ==================================================
                    SUMMARY
                ================================================== */}

                <section className="db-summary-grid">

                    <SummaryCard
                        title="Loaded Readings"
                        value={
                            loading
                                ? "..."
                                : summary.totalReadings
                        }
                        description="Latest 200 operational records"
                        icon="DB"
                    />

                    <SummaryCard
                        title="Substations"
                        value={
                            loading
                                ? "..."
                                : summary.substations
                        }
                        description="Substations in view"
                        icon="SS"
                    />

                    <SummaryCard
                        title="SCADA Readings"
                        value={
                            loading
                                ? "..."
                                : summary.scada
                        }
                        description="SCADA in view"
                        icon="S"
                    />

                    <SummaryCard
                        title="OCR Readings"
                        value={
                            loading
                                ? "..."
                                : summary.ocr
                        }
                        description="OCR in view"
                        icon="O"
                    />

                </section>

                {/* ==================================================
                    DATABASE TABLE CARD
                ================================================== */}

                <section className="db-table-card">

                    {/* TABLE HEADER */}

                    <div className="db-table-header">

                        <div>

                            <h2>
                                Demand Readings
                            </h2>

                            <p>
                                Raw measurements currently
                                stored in the demand reading
                                table.
                            </p>

                        </div>

                        <div className="db-record-count">

                            Showing{" "}

                            <strong>
                                {filteredReadings.length}
                            </strong>

                            {" "}of{" "}

                            <strong>
                                {readings.length}
                            </strong>

                            {" "}loaded records (latest 200)

                        </div>

                    </div>

                    {/* ==================================================
                        FILTERS
                    ================================================== */}

                    <div className="db-filters">

                        {/* SEARCH */}

                        <div className="db-search">

                            <SearchIcon />

                            <input
                                type="text"
                                placeholder="Search substation or feeder..."
                                value={searchTerm}
                                onChange={(event) =>
                                    setSearchTerm(
                                        event.target.value
                                    )
                                }
                            />

                        </div>

                        {/* SOURCE */}

                        <select
                            value={sourceFilter}
                            onChange={(event) =>
                                setSourceFilter(
                                    event.target.value
                                )
                            }
                        >

                            <option value="All">
                                All Sources
                            </option>

                            <option value="SCADA">
                                SCADA
                            </option>

                            <option value="OCR">
                                OCR
                            </option>

                        </select>

                        {/* STATUS */}

                        <select
                            value={statusFilter}
                            onChange={(event) =>
                                setStatusFilter(
                                    event.target.value
                                )
                            }
                        >

                            <option value="All">
                                All Status
                            </option>

                            <option value="Active">
                                Active
                            </option>

                            <option value="Inactive">
                                Inactive
                            </option>

                        </select>

                    </div>

                    {/* ==================================================
                        TABLE
                    ================================================== */}

                    <div className="db-table-wrapper">

                        {/* LOADING */}

                        {loading && (
                            <div className="db-message">
                                <div className="db-loading-dot"></div>
                                Loading demand readings...
                            </div>
                        )}

                        {/* ERROR */}

                        {!loading && error && (
                            <div className="db-error">
                                {error}
                            </div>
                        )}

                        {/* EMPTY */}

                        {!loading &&
                            !error &&
                            filteredReadings.length ===
                                0 && (
                                <div className="db-message">
                                    No demand readings match
                                    the selected filters.
                                </div>
                            )}

                        {/* DATA */}

                        {!loading &&
                            !error &&
                            filteredReadings.length >
                                0 && (
                                <table className="db-table">

                                    <thead>
                                        <tr>
                                            <th>Time</th>
                                            <th>Substation</th>
                                            <th>Feeder</th>
                                            <th>Demand</th>
                                            <th>Source</th>
                                            <th>Confidence</th>
                                            <th>Validation</th>
                                            <th>Status</th>
                                        </tr>
                                    </thead>

                                    <tbody>

                                        {filteredReadings.map(
                                            (reading, index) => (
                                                <tr
                                                    key={
                                                        reading.reading_id ??
                                                        `${reading.timestamp}-${reading.substation}-${index}`
                                                    }
                                                >

                                                    {/* TIME */}

                                                    <td className="db-time">
                                                        {reading.timestamp
                                                            ? new Date(
                                                                  reading.timestamp
                                                              ).toLocaleString()
                                                            : "—"}
                                                    </td>

                                                    {/* SUBSTATION */}

                                                    <td className="db-substation">
                                                        {reading.substation ||
                                                            "—"}
                                                    </td>

                                                    {/* FEEDER */}

                                                    <td>
                                                        {reading.feeder ||
                                                            "—"}
                                                    </td>

                                                    {/* DEMAND */}

                                                    <td className="db-demand">
                                                        {formatNumber(
                                                            reading.demand_mw
                                                        )}

                                                        <span>
                                                            MW
                                                        </span>
                                                    </td>

                                                    {/* SOURCE */}

                                                    <td>
                                                        <SourceBadge
                                                            source={
                                                                reading.source
                                                            }
                                                        />
                                                    </td>

                                                    {/* CONFIDENCE */}

                                                    <td>
                                                        <span className="db-confidence">
                                                            {formatNumber(
                                                                reading.confidence,
                                                                0
                                                            )}
                                                            %
                                                        </span>
                                                    </td>

                                                    {/* VALIDATION */}

                                                    <td>
                                                        <ValidationBadge
                                                            status={
                                                                reading.validation_status
                                                            }
                                                        />
                                                    </td>

                                                    {/* STATUS */}

                                                    <td>
                                                        <StatusBadge
                                                            status={
                                                                reading.status
                                                            }
                                                        />
                                                    </td>

                                                </tr>
                                            )
                                        )}

                                    </tbody>

                                </table>
                            )}

                    </div>

                </section>

                {/* ==================================================
                    DATA NOTE
                ================================================== */}

                <section className="db-note-card">

                    <div className="db-note-title">
                        Data Acquisition
                    </div>

                    <p>
                        The database interface displays raw
                        demand readings received from the
                        monitoring system. Records are refreshed
                        automatically so that new operational
                        measurements can appear during system
                        operation and demonstration.
                    </p>

                </section>

                {/* FOOTER */}

                <footer className="db-footer">

                    <span>
                        ESCOM Demand Monitoring & Forecasting System
                    </span>

                    <span>
                        Raw data interface
                    </span>

                </footer>

            </main>

        </div>
    );
}
