import { useMemo, useState } from "react";

import "./SettingsPage.css";


/* ============================================================
   SIDEBAR ICONS
============================================================ */

function DashboardIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <rect x="4" y="4" width="6" height="6" rx="1" />
            <rect x="14" y="4" width="6" height="6" rx="1" />
            <rect x="4" y="14" width="6" height="6" rx="1" />
            <rect x="14" y="14" width="6" height="6" rx="1" />
        </svg>
    );
}


function SubstationsIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M5 20V9l7-5 7 5v11" />
            <path d="M9 20v-6h6v6" />
            <path d="M3 20h18" />
        </svg>
    );
}


function ForecastsIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 19V5" />
            <path d="M4 19h16" />
            <path d="M7 15l4-4 3 2 5-6" />
        </svg>
    );
}


function InputsIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M4 5h16" />
            <path d="M4 12h16" />
            <path d="M4 19h16" />
            <circle cx="9" cy="5" r="2" />
            <circle cx="15" cy="12" r="2" />
            <circle cx="11" cy="19" r="2" />
        </svg>
    );
}


function DatabaseIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <ellipse cx="12" cy="5" rx="7" ry="3" />
            <path d="M5 5v7c0 1.7 3.1 3 7 3s7-1.3 7-3V5" />
            <path d="M5 12v7c0 1.7 3.1 3 7 3s7-1.3 7-3v-7" />
        </svg>
    );
}


function SettingsIcon() {
    return (
        <svg viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="3" />
            <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-1.5 1.5-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V20h-2.1v-.2a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1-1.5-1.5.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H6v-2.1h.2a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.9l-.1-.1 1.5-1.5.1.1a1.7 1.7 0 0 0 1.9.3 1.7 1.7 0 0 0 1-1.5V6h2.1v.2a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1 1.5 1.5-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.5 1h.2v2.1h-.2a1.7 1.7 0 0 0-1.5 1Z" />
        </svg>
    );
}


/* ============================================================
   SETTINGS PAGE
============================================================ */

function SettingsPage({
    onBack,
    onSubstations,
    onForecasts,
    onForecastInputs,
    onDatabase,
    onLogout,
}) {

    /* =========================================================
       OPERATOR INFORMATION
    ========================================================= */

    const username =
        localStorage.getItem("username") || "Operator";

    const role =
        localStorage.getItem("role") || "operator";


    /* =========================================================
       SETTINGS STATE
    ========================================================= */

    const [showPasswordForm, setShowPasswordForm] =
        useState(false);

    const [showSystemDetails, setShowSystemDetails] =
        useState(false);


    /* =========================================================
       MODEL INFORMATION
    ========================================================= */

    const modelVersion = "LSTM_final_v1";

    const forecastHorizon = "Next hour";

    const inputWindow = "24 hours";

    const dataResolution = "1 hour";


    /* =========================================================
       SYSTEM STATUS
    ========================================================= */

    const systemStatus = useMemo(() => {
        return {
            api: "Connected",
            database: "Connected",
            forecasting: "Active",
            dataAcquisition: "SCADA / OCR",
        };
    }, []);


    return (
        <div className="settings-page">

            {/* =================================================
                SIDEBAR
            ================================================= */}

            <aside className="settings-sidebar">

                {/* LUMEN BRAND */}

                <div className="settings-sidebar-brand">
                    <img
                        src="/images/lumen-logo-transparent.png"
                        alt="LUMEN"
                        className="settings-logo"
                    />
                </div>


                {/* DASHBOARD */}

                <button
                    className="settings-sidebar-dashboard"
                    onClick={onBack}
                >
                    <DashboardIcon />
                    <span>Dashboard</span>
                </button>


                {/* MONITORING */}

                <div className="settings-nav-group">

                    <div className="settings-nav-heading">
                        MONITORING
                    </div>

                    <button
                        className="settings-nav-item"
                        onClick={onSubstations}
                    >
                        <SubstationsIcon />
                        <span>Substations</span>
                    </button>

                </div>


                {/* FORECASTING */}

                <div className="settings-nav-group">

                    <div className="settings-nav-heading">
                        FORECASTING
                    </div>

                    <button
                        className="settings-nav-item"
                        onClick={onForecasts}
                    >
                        <ForecastsIcon />
                        <span>Forecasts</span>
                    </button>

                    <button
                        className="settings-nav-item"
                        onClick={onForecastInputs}
                    >
                        <InputsIcon />
                        <span>Forecast Inputs</span>
                    </button>

                </div>


                {/* DATA */}

                <div className="settings-nav-group">

                    <div className="settings-nav-heading">
                        DATA
                    </div>

                    <button
                        className="settings-nav-item"
                        onClick={onDatabase}
                    >
                        <DatabaseIcon />
                        <span>Database</span>
                    </button>

                </div>


                {/* SIDEBAR BOTTOM */}

                <div className="settings-sidebar-bottom">

                    <div className="settings-system-status">

                        <span className="settings-system-dot" />

                        <div>
                            <strong>System Online</strong>
                            <span>Monitoring active</span>
                        </div>

                    </div>


                    <button
                        className="settings-nav-item settings-nav-item-active"
                    >
                        <SettingsIcon />
                        <span>Settings</span>
                    </button>

                </div>

            </aside>


            {/* =================================================
                MAIN CONTENT
            ================================================= */}

            <main className="settings-main">

                {/* =================================================
                    PAGE HEADER
                ================================================= */}

                <header className="settings-page-heading">

                    <div>

                        <span className="settings-eyebrow">
                            SYSTEM CONFIGURATION
                        </span>

                        <h1>Settings</h1>

                        <p>
                            Manage operator preferences and view
                            forecasting system configuration.
                        </p>

                    </div>


                    <div className="settings-online">

                        <span className="settings-online-dot" />

                        System Operational

                    </div>

                </header>


                {/* =================================================
                    OPERATOR ACCOUNT
                ================================================= */}

                <section className="settings-section">

                    <div className="settings-section-heading">

                        <div>

                            <span className="settings-section-label">
                                OPERATOR
                            </span>

                            <h2>Operator Account</h2>

                            <p>
                                Information about the currently
                                authenticated operator.
                            </p>

                        </div>

                    </div>


                    <div className="settings-card">

                        <div className="settings-profile">

                            <div className="settings-avatar">
                                {username
                                    .substring(0, 2)
                                    .toUpperCase()}
                            </div>

                            <div className="settings-profile-info">

                                <strong>{username}</strong>

                                <span>
                                    {role === "operator"
                                        ? "System Operator"
                                        : role}
                                </span>

                            </div>

                        </div>


                        <div className="settings-divider" />


                        <div className="settings-information-grid">

                            <div className="settings-information-item">
                                <span>Username</span>
                                <strong>{username}</strong>
                            </div>

                            <div className="settings-information-item">
                                <span>Role</span>
                                <strong>{role}</strong>
                            </div>

                            <div className="settings-information-item">
                                <span>Access</span>
                                <strong className="settings-active-text">
                                    Active
                                </strong>
                            </div>

                            <div className="settings-information-item">
                                <span>Authentication</span>
                                <strong>JWT</strong>
                            </div>

                        </div>


                        <div className="settings-actions">

                            <button
                                className="settings-secondary-button"
                                onClick={() =>
                                    setShowPasswordForm(
                                        !showPasswordForm
                                    )
                                }
                            >
                                Change Password
                            </button>

                            <button
                                className="settings-danger-button"
                                onClick={onLogout}
                            >
                                Logout
                            </button>

                        </div>


                        {showPasswordForm && (
                            <div className="settings-password-panel">

                                <h3>Change Password</h3>

                                <p>
                                    Password management will be
                                    connected to the authentication
                                    API in the next security stage.
                                </p>

                                <div className="settings-coming-soon">
                                    Password management
                                </div>

                            </div>
                        )}

                    </div>

                </section>


                {/* =================================================
                    FORECASTING CONFIGURATION
                ================================================= */}

                <section className="settings-section">

                    <div className="settings-section-heading">

                        <div>

                            <span className="settings-section-label">
                                FORECASTING
                            </span>

                            <h2>Forecasting Configuration</h2>

                            <p>
                                Current configuration of the
                                electricity demand forecasting model.
                            </p>

                        </div>

                    </div>


                    <div className="settings-card">

                        <div className="settings-configuration-grid">

                            <div className="settings-config-item">

                                <div className="settings-config-icon">
                                    ML
                                </div>

                                <div>
                                    <span>Forecasting Model</span>
                                    <strong>LSTM</strong>
                                </div>

                            </div>


                            <div className="settings-config-item">

                                <div className="settings-config-icon">
                                    1H
                                </div>

                                <div>
                                    <span>Forecast Horizon</span>
                                    <strong>{forecastHorizon}</strong>
                                </div>

                            </div>


                            <div className="settings-config-item">

                                <div className="settings-config-icon">
                                    24
                                </div>

                                <div>
                                    <span>Input Window</span>
                                    <strong>{inputWindow}</strong>
                                </div>

                            </div>


                            <div className="settings-config-item">

                                <div className="settings-config-icon">
                                    MW
                                </div>

                                <div>
                                    <span>Forecast Target</span>
                                    <strong>System Demand</strong>
                                </div>

                            </div>


                            <div className="settings-config-item">

                                <div className="settings-config-icon">
                                    60
                                </div>

                                <div>
                                    <span>Data Resolution</span>
                                    <strong>{dataResolution}</strong>
                                </div>

                            </div>


                            <div className="settings-config-item">

                                <div className="settings-config-icon">
                                    31
                                </div>

                                <div>
                                    <span>Monitored Substations</span>
                                    <strong>31</strong>
                                </div>

                            </div>

                        </div>


                        <div className="settings-info-note">

                            <span className="settings-note-icon">
                                i
                            </span>

                            <p>
                                Forecasting configuration is
                                controlled by the deployed model
                                and is displayed here for operator
                                reference.
                            </p>

                        </div>

                    </div>

                </section>


                {/* =================================================
                    DATA ACQUISITION
                ================================================= */}

                <section className="settings-section">

                    <div className="settings-section-heading">

                        <div>

                            <span className="settings-section-label">
                                DATA ACQUISITION
                            </span>

                            <h2>Monitoring Sources</h2>

                            <p>
                                Sources contributing demand data
                                to the monitoring system.
                            </p>

                        </div>

                    </div>


                    <div className="settings-card">

                        <div className="settings-source-list">

                            <div className="settings-source-row">

                                <div className="settings-source-main">

                                    <div className="settings-source-icon">
                                        S
                                    </div>

                                    <div>

                                        <strong>SCADA</strong>

                                        <span>
                                            Existing monitored
                                            substations
                                        </span>

                                    </div>

                                </div>

                                <span className="settings-source-status">
                                    Active
                                </span>

                            </div>


                            <div className="settings-divider" />


                            <div className="settings-source-row">

                                <div className="settings-source-main">

                                    <div className="settings-source-icon">
                                        O
                                    </div>

                                    <div>

                                        <strong>OCR</strong>

                                        <span>
                                            Camera-based meter
                                            acquisition
                                        </span>

                                    </div>

                                </div>

                                <span className="settings-source-status">
                                    Active
                                </span>

                            </div>


                            <div className="settings-divider" />


                            <div className="settings-source-row">

                                <div className="settings-source-main">

                                    <div className="settings-source-icon">
                                        DB
                                    </div>

                                    <div>

                                        <strong>PostgreSQL</strong>

                                        <span>
                                            Central system database
                                        </span>

                                    </div>

                                </div>

                                <span className="settings-source-status">
                                    Connected
                                </span>

                            </div>

                        </div>

                    </div>

                </section>


                {/* =================================================
                    SYSTEM STATUS
                ================================================= */}

                <section className="settings-section">

                    <div className="settings-section-heading">

                        <div>

                            <span className="settings-section-label">
                                SYSTEM
                            </span>

                            <h2>System Status</h2>

                            <p>
                                Current status of the main
                                forecasting system components.
                            </p>

                        </div>

                    </div>


                    <div className="settings-card">

                        <div className="settings-status-grid">

                            <SystemStatusItem
                                title="FastAPI"
                                status={systemStatus.api}
                            />

                            <SystemStatusItem
                                title="PostgreSQL"
                                status={systemStatus.database}
                            />

                            <SystemStatusItem
                                title="LSTM Forecasting"
                                status={systemStatus.forecasting}
                            />

                            <SystemStatusItem
                                title="Data Acquisition"
                                status={systemStatus.dataAcquisition}
                            />

                        </div>


                        <button
                            className="settings-details-button"
                            onClick={() =>
                                setShowSystemDetails(
                                    !showSystemDetails
                                )
                            }
                        >

                            <span>
                                {showSystemDetails
                                    ? "Hide System Details"
                                    : "View System Details"}
                            </span>

                            <span>
                                {showSystemDetails ? "↑" : "→"}
                            </span>

                        </button>


                        {showSystemDetails && (
                            <div className="settings-system-details">

                                <div>
                                    <span>Forecast Model</span>
                                    <strong>{modelVersion}</strong>
                                </div>

                                <div>
                                    <span>Forecast Horizon</span>
                                    <strong>{forecastHorizon}</strong>
                                </div>

                                <div>
                                    <span>Input Sequence</span>
                                    <strong>
                                        24 hourly observations
                                    </strong>
                                </div>

                                <div>
                                    <span>Target</span>
                                    <strong>
                                        Total system demand (MW)
                                    </strong>
                                </div>

                            </div>
                        )}

                    </div>

                </section>


                {/* =================================================
                    FOOTER
                ================================================= */}

                <footer className="settings-footer">

                    <span>
                        ESCOM Demand Monitoring & Forecasting System
                    </span>

                    <span>
                        Final Year Project Prototype
                    </span>

                </footer>

            </main>

        </div>
    );
}


/* ============================================================
   SYSTEM STATUS ITEM
============================================================ */

function SystemStatusItem({ title, status }) {
    return (
        <div className="settings-status-item">

            <span className="settings-status-indicator" />

            <div>
                <strong>{title}</strong>
                <span>{status}</span>
            </div>

        </div>
    );
}


export default SettingsPage;