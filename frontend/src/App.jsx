
import { useEffect, useState } from "react";

import LoginPage from "./pages/LoginPage";
import ForecastInputPage from "./pages/ForecastInputPage";
import DatabasePage from "./pages/DatabasePage";
import SubstationsPage from "./pages/SubstationsPage";
import SubstationDetailPage from "./pages/SubstationDetailPage";
import OriginalShell from "./components/original/OriginalShell";
import SubstationMonitoring from "./components/original/SubstationMonitoring";
import OperationalHome from "./components/original/OperationalHome";
import useAcquisitionAlerts from "./components/original/useAcquisitionAlerts";
import { OriginalHistorical, OriginalForecasting, OriginalPerformance, OriginalReports, OriginalSettings } from "./components/original/OriginalRemainingPages";
import { forecastApi, reportArchive, safeDemoMode } from "./api/api";

import { clearForecastExports } from "./components/original/forecastCsv";
import { clearStationForecasts } from "./components/original/AggregateForecastPanel";

function App({ operator, handleLogout }) {
    const [currentPage, setCurrentPage] = useState("dashboard");
    const alerts = useAcquisitionAlerts();
    const [outlookVisited, setOutlookVisited] = useState(false);
    const [selectedSubstation, setSelectedSubstation] = useState(null);

    const goToDashboard = () => setCurrentPage("dashboard");

    // Application navigation
    const goToSubstations = () => setCurrentPage("substations");
    const goToForecasts = () => navigateOriginal("forecasts");
    const goToForecastInputs = () => setCurrentPage("forecast-inputs");
    const goToDatabase = () => setCurrentPage("database");
    const goToSettings = () => setCurrentPage("settings");
    const onOCRMonitoring = () => setCurrentPage("ocr-monitoring");
    const navigateOriginal = (page) => {
        if (page === "forecasts") setOutlookVisited(true);
        setCurrentPage(page);
    };

    const goToSubstationDetail = (substationName) => {
        setSelectedSubstation(substationName);
        setCurrentPage("substation-detail");
    };

    // FORECAST INPUTS
    if (currentPage === "forecast-inputs") {
        return (
            <ForecastInputPage
                onBack={goToDashboard}
                onSubstations={goToSubstations}
                onForecasts={goToForecasts}
                onDatabase={goToDatabase}
                onSettings={goToSettings}
                onOCRMonitoring={onOCRMonitoring}
            />
        );
    }

    // DATABASE
    if (currentPage === "database") {
        return (
            <DatabasePage
                onBack={goToDashboard}
                onSubstations={goToSubstations}
                onForecasts={goToForecasts}
                onForecastInputs={goToForecastInputs}
                onSettings={goToSettings}
                onOCRMonitoring={onOCRMonitoring}
            />
        );
    }

    // SUBSTATIONS
    if (currentPage === "substations") {
        return (
            <SubstationsPage
                onBack={goToDashboard}
                onForecasts={goToForecasts}
                onForecastInputs={goToForecastInputs}
                onDatabase={goToDatabase}
                onSettings={goToSettings}
                onOCRMonitoring={onOCRMonitoring}
                onViewSubstation={goToSubstationDetail}
            />
        );
    }

    // INDIVIDUAL SUBSTATION
    if (currentPage === "substation-detail") {
        return (
            <SubstationDetailPage
                substationName={selectedSubstation}
                onBack={goToSubstations}
            />
        );
    }

    const page = currentPage === "acquisition" ? "ocr-monitoring" : currentPage;
    const workspace = {
        historical: <OriginalHistorical />,
        performance: <OriginalPerformance />,
        settings: <OriginalSettings onLogout={handleLogout} />,
        reports: <OriginalReports />,
        "ocr-monitoring": <SubstationMonitoring initialCity={currentPage === "acquisition"} />,
    };
    return <OriginalShell page={page} onNavigate={navigateOriginal} demoMode={safeDemoMode} alerts={alerts} operator={operator} onLogout={handleLogout}>
        <div className="lumen-workspace" hidden={page !== "dashboard"}>
            <OperationalHome active={page === "dashboard"} alerts={alerts} onInvestigate={() => navigateOriginal("acquisition")} />
        </div>
        {outlookVisited && <div className="lumen-workspace" hidden={page !== "forecasts"}>
            <OriginalForecasting active={page === "forecasts"} onNavigate={navigateOriginal} />
        </div>}
        {page !== "forecasts" && page !== "dashboard" && <div className="lumen-workspace" key={currentPage}>{workspace[page] || workspace.dashboard}</div>}
    </OriginalShell>;
}

function storedOperator() {
    const token = localStorage.getItem("access_token");
    try {
        const encoded = token.split(".")[1].replaceAll("-", "+").replaceAll("_", "/");
        const bytes = Uint8Array.from(atob(encoded), (character) => character.charCodeAt(0));
        const claims = JSON.parse(new TextDecoder().decode(bytes));
        if (!["operator", "admin"].includes(claims.role) || typeof claims.sub !== "string" ||
            !Number.isFinite(claims.exp) || claims.exp * 1000 <= Date.now()) return null;
        return { token, username: claims.sub, expiry: claims.exp * 1000 };
    } catch { return null; }
}

function DemoApp() {
    const [operator, setOperator] = useState(null);
    const [checking, setChecking] = useState(true);
    useEffect(() => {
        const saved = storedOperator();
        if (!saved) { setChecking(false); return; }
        const controller = new AbortController();
        forecastApi.get("/api/image-acquisitions/statistics", {
            headers: { Authorization: "Bearer " + saved.token },
            signal: controller.signal, timeout: 6000,
        }).then(() => {
            if (!controller.signal.aborted && saved.expiry > Date.now()) setOperator(saved);
        }).catch(() => {}).finally(() => {
            if (!controller.signal.aborted) setChecking(false);
        });
        return () => controller.abort();
    }, []);

    function logout() {
        for (const key of ["access_token", "token_type", "username", "role"]) localStorage.removeItem(key);
        sessionStorage.removeItem("lumen:last-aggregate-forecast:v1");
        clearStationForecasts();
        clearForecastExports();
        setOperator(null);
    }

    useEffect(() => {
        if (!operator) return;
        const timer = setTimeout(logout, Math.max(0, operator.expiry - Date.now()));
        return () => clearTimeout(timer);
    }, [operator]);

    if (import.meta.env.VITE_DEMO_MODE === "true" && !safeDemoMode) {
        return <p role="alert">Open LUMEN through its local browser and API addresses.</p>;
    }
    if (checking || !operator) return <LoginPage checking={checking} onLogin={() => setOperator(storedOperator())} />;
    return <App operator={operator.username} handleLogout={logout} />;
}

export default function Root() {
    return reportArchive ? <App operator="Archived demo" /> : <DemoApp />;
}
