import { useEffect, useLayoutEffect, useRef, useState } from "react";
import "./OriginalShell.css";

const groups = [
  ["Operations", [["dashboard", "bi-grid-1x2", "Home"], ["ocr-monitoring", "bi-broadcast-pin", "Substation Monitoring"], ["historical", "bi-clock-history", "Historical Data"], ["forecasts", "bi-graph-up-arrow", "Forecasting"], ["performance", "bi-bar-chart-line", "Model Performance"]]],
  ["Management", [["reports", "bi-file-earmark-bar-graph", "Reports"], ["settings", "bi-gear", "Settings"]]],
];

export default function OriginalShell({ page, onNavigate, children, demoMode = false, alerts = [], operator, onLogout }) {
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const main = useRef(null);
  useLayoutEffect(() => { main.current?.scrollTo(0, 0); }, [page]);
  const [now, setNow] = useState(() => new Date());
  useEffect(() => { const timer = setInterval(() => setNow(new Date()), 1000); return () => clearInterval(timer); }, []);
  const title = { dashboard: "Home", "ocr-monitoring": "Substation Monitoring", acquisition: "Data Acquisition", historical: "Historical Data", forecasts: "Forecasting", performance: "Model Performance", reports: "Reports", settings: "Settings" }[page] || "LUMEN";
  const navigate = (target) => { setOpen(false); onNavigate(target); };
  return <div className={`od-shell ${demoMode ? "od-demo" : ""} ${collapsed ? "od-collapsed" : ""}`}>
    <aside className={`od-sidebar ${open ? "is-open" : ""}`} aria-label="Application navigation">
      <div className="od-sidebar-header"><button className="od-brand" onClick={() => navigate("dashboard")} aria-label="LUMEN home"><span className="od-brand-logo">L</span><span className="od-brand-copy"><strong>LUMEN</strong><small>Demand intelligence</small></span></button><button className="od-sidebar-close" onClick={() => setOpen(false)} aria-label="Close navigation"><i className="bi bi-x-lg" /></button></div>
      <nav className="od-sidebar-nav">{groups.map(([group, items]) => <div key={group} className="od-nav-group"><p className="od-nav-label">{group}</p>{items.map(([target, icon, label]) => <button key={`${group}-${label}`} className={`od-nav-item ${page === target ? "active" : ""}`} onClick={() => navigate(target)} aria-current={page === target ? "page" : undefined}><i className={`bi ${icon}`} /><span>{label}</span></button>)}{group === "Operations" && <div className="od-nav-divider" />}</div>)}</nav>
      <div className="od-system-status"><span className="od-status-dot" data-health={alerts[0]?.status || "unknown"} /><div><small>City South</small><strong>{alerts[0]?.label || "Checking acquisition"}</strong></div></div>
    </aside>
    {open && <button className="od-backdrop" onClick={() => setOpen(false)} aria-label="Close navigation" />}
    <header className="od-topbar"><div className="od-topbar-title"><button className="od-collapse" type="button" aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)}><i className="bi bi-layout-sidebar" /></button><button className="od-sidebar-toggle" onClick={() => setOpen(true)} aria-label="Open navigation" aria-expanded={open}><i className="bi bi-list" /></button><div><h1>LUMEN Control Room</h1><p>{title}</p></div></div><div className="od-topbar-actions"><div className="od-date-time"><span>{now.toLocaleDateString(undefined, { weekday: "short", year: "numeric", month: "short", day: "numeric" })}</span><time dateTime={now.toISOString()}>{now.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false })}</time></div><details className="operational-bell"><summary aria-label="Acquisition notifications" title="Acquisition notifications"><i className="bi bi-bell" />{alerts.length > 0 && <sup>{alerts.length}</sup>}</summary><div className="operational-bell-panel"><strong>Acquisition notifications</strong>{alerts.length ? alerts.map((alert) => <button key={alert.at} onClick={(event) => { event.currentTarget.closest("details").open = false; navigate("acquisition"); }}>City South · {alert.label}<small>{new Date(alert.at).toLocaleString()}{alert.reason && " · " + alert.reason}</small></button>) : <small>No notifications yet</small>}</div></details><div className="od-operator"><span className="od-avatar"><i className="bi bi-person-fill" /></span><span><strong>{operator || "Operator"}</strong><small>Control Room</small></span></div>{onLogout && <button type="button" className="od2-secondary" onClick={onLogout}>Sign out</button>}</div></header>
    <main className="od-main" ref={main}>{children}<footer className="od-footer"><span>Smart Load Forecasting Dashboard</span><span>Development of Short-Term Demand Load Forecasting with Low-Cost IoT-Based Data Acquisition System</span><span>MUBAS | ESCOM Prototype</span></footer></main>
  </div>;
}
