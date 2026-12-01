import { acquisitionHealthUrl } from "../../api/api";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import api from "../../api/api";
import CitySouthMonitoring from "./CitySouthMonitoring";
import { OriginalAcquisition } from "./OriginalPages";
import HistoricalForecastPanel from "./HistoricalForecastPanel";
import "./SubstationMonitoring.css";
import locations from "./stationLocations.json";
import basemap from "./sydney-basemap.png";

const byName = new Map(locations.map((entry) => [entry.name, entry]));
const rings = locations.flatMap(({ geometry }) => !geometry ? [] :
  geometry.type === "Polygon" ? geometry.coordinates : geometry.coordinates.flat());
// WGS84 extent of the locally exported NSW basemap.
const mapAspect = 1620 / 900;
const bounds = [150.78, -34.10, 151.68, -33.60];
const project = (lon, lat) => [100 * (lon - bounds[0]) / (bounds[2] - bounds[0]),
  100 * (bounds[3] - lat) / (bounds[3] - bounds[1])];
const outline = rings.map((ring) => ring.map(([lon, lat], i) =>
  `${i ? "L" : "M"}${project(lon, lat).join(",")}`).join(" ") + " Z").join(" ");

const city = "City South 132_11kV";
const demand = (value) => Number.isFinite(value) ? `${value.toFixed(2)} MW` : "Unavailable";
const stamp = (value) => value ? value.replace("T", " ") : "Unavailable";
const positionsLabel = (name) => byName.get(name)?.latitude == null ? " · Location unresolved" : ` · ${byName.get(name).accuracy}`;
const replayAvailable = (name) => byName.get(name)?.historicalAvailable === true;
const source = (name) => name === city ? "Image acquisition" : "Historical replay";

export default function SubstationMonitoring({ initialCity = false }) {
  const [stations, setStations] = useState(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(initialCity ? city : "");
  const [query, setQuery] = useState("");
  const [panel, setPanel] = useState(initialCity ? "monitor" : null);
  const [health, setHealth] = useState("unknown");
  const [session, setSession] = useState(null);
  const [readingCache, setReadingCache] = useState({});
  const [menu, setMenu] = useState(null);
  const [zoom, setZoom] = useState(1);
  const [coverage, setCoverage] = useState(0);
  const [expanded, setExpanded] = useState(false);
  const viewport = useRef(null);
  const drag = useRef(null);
  const zoomAnchor = useRef(null);
  const touchGesture = useRef(null);
  function trackTouches(event, starting = false) {
    const node = event.currentTarget;
    const rect = node.getBoundingClientRect();
    const [first, second] = event.touches;
    if (!first) {
      touchGesture.current = null;
      return;
    }
    const canvas = node.querySelector(".sm-geographic");
    const x = (second ? (first.clientX + second.clientX) / 2 : first.clientX) - rect.left;
    const y = (second ? (first.clientY + second.clientY) / 2 : first.clientY) - rect.top;
    const distance = second ? Math.hypot(first.clientX - second.clientX, first.clientY - second.clientY) : 0;
    const previous = touchGesture.current;
    if (!starting && previous && Boolean(distance) === Boolean(previous.distance)) {
      const next = distance ? Math.min(2, Math.max(1, previous.zoom * distance / previous.distance)) : zoom;
      if (next !== zoom && canvas) {
        zoomAnchor.current = { node, canvas, x, y, u: (node.scrollLeft + previous.x) / canvas.offsetWidth,
          v: (node.scrollTop + previous.y) / canvas.offsetHeight };
        setZoom(next);
      } else {
        node.scrollBy(previous.x - x, previous.y - y);
      }
      touchGesture.current = { x, y, distance, zoom: next };
      return;
    }
    touchGesture.current = { x, y, distance, zoom };
  }

  useLayoutEffect(() => {
    const node = viewport.current;
    const observer = new ResizeObserver(() => {
      if (node.clientWidth && node.clientHeight) {
        setCoverage(Math.max(node.clientWidth, node.clientHeight * mapAspect));
      }
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  useLayoutEffect(() => {
    const anchor = zoomAnchor.current;
    if (!anchor && coverage) {
      const node = viewport.current;
      node.scrollTo((node.scrollWidth - node.clientWidth) / 2, (node.scrollHeight - node.clientHeight) / 2);
    }
    if (!anchor) return;
    zoomAnchor.current = null;
    const { node, canvas, x, y, u, v } = anchor;
    node.scrollTo(u * canvas.offsetWidth - x, v * canvas.offsetHeight - y);
  }, [zoom, coverage]);

  useEffect(() => {
    const node = viewport.current;
    const limit = (value) => Math.min(2, Math.max(1, value));
    function wheel(event) {
      // Leave browser accessibility zoom shortcuts available.
      if (event.ctrlKey || event.metaKey || !event.deltaY) return;
      event.preventDefault();
      const canvas = node.querySelector(".sm-geographic");
      const rect = node.getBoundingClientRect();
      const x = event.clientX - rect.left;
      const y = event.clientY - rect.top;
      const delta = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? node.clientHeight : 1);
      const next = limit(zoom * Math.exp(-delta * 0.002));
      if (!canvas || next === zoom) return;
      zoomAnchor.current = { node, canvas, x, y, u: (node.scrollLeft + x) / canvas.offsetWidth,
        v: (node.scrollTop + y) / canvas.offsetHeight };
      setZoom(next);
    }
    node.addEventListener("wheel", wheel, { passive: false });
    return () => node.removeEventListener("wheel", wheel);
  }, [zoom]);
  const mapScroll = useRef([0, 0]);
  const directory = useRef(null);
  useLayoutEffect(() => { directory.current?.closest("main")?.scrollTo(0, 0); }, [panel]);
  const menuButton = useRef(null);
  const returnFocus = useRef(null);

  useEffect(() => {
    const controller = new AbortController();
    const config = { signal: controller.signal };
    api.get("/substations/?metadata_only=true", config).then(({ data }) => {
      if (!Array.isArray(data)) throw new Error("Invalid station response");
      const ids = new Map(data.map((row) => [row.name, row.substation_id]));
      const roster = locations.map((entry) => ({ ...entry, substation_id: ids.get(entry.name) ?? null }));
      setStations(roster);
      setSelected((value) => value || roster[0]?.name || "");
    }).catch(() => { if (!controller.signal.aborted) setError("Station directory unavailable. Reload to retry."); });
    let timer;
    async function poll() {
      const results = await Promise.allSettled([
        api.get("/api/replay/active", config),
        api.get("/api/image-acquisitions/history?substation_id=11&limit=24", config),
      ]);
      if (controller.signal.aborted) return;
      const replay = results[0].value?.data;
      setSession(replay?.session_id ? replay : null);
      const acquisitions = results[1].value?.data?.items;
      setReadingCache((current) => ({ ...current, [city]: Array.isArray(acquisitions)
        ? acquisitions.filter((item) => item.validation_status === "accepted").map((item) => ({
          ...item, timestamp: item.server_received_utc,
        }))
        : null }));
      timer = setTimeout(poll, 10000);
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    async function pollHealth() {
      let status;
      try {
        const response = await fetch(acquisitionHealthUrl, {
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(2800)]),
          cache: "no-store",
        });
        if (response.ok) status = (await response.json()).status;
      } catch {
        // A failed request has no authoritative classification.
      }
      if (!controller.signal.aborted) {
        setHealth(["healthy", "warning", "fault"].includes(status) ? status : "unknown");
      }
    }
    void pollHealth();
    const timer = setInterval(pollHealth, 3000);
    return () => { clearInterval(timer); controller.abort(); };
  }, []);

  const station = stations?.find((row) => row.name === selected);
  const stationId = station?.substation_id;
  useEffect(() => {
    if (!stationId || selected === city || panel === "forecast") return;
    const controller = new AbortController();
    api.get("/demand-data/page", { params: { substation_id: stationId, limit: 48 }, signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted) setReadingCache((current) => ({ ...current, [selected]: data.items || [] }));
      }).catch(() => {
        if (!controller.signal.aborted) setReadingCache((current) => ({ ...current, [selected]: null }));
      });
    return () => controller.abort();
  }, [stationId, selected, panel]);

  useEffect(() => {
    if (menu) menuButton.current?.focus();
    function dismiss(event) {
      if (event.key === "Escape") {
        if (menu) { setMenu(null); returnFocus.current?.focus(); }
        else setExpanded(false);
      }
    }
    window.addEventListener("keydown", dismiss);
    return () => window.removeEventListener("keydown", dismiss);
  }, [menu]);

  const status = (name) => name === city ? `Acquisition ${health}` : `${replayAvailable(name) ? "Historical data available" : "Historical availability unconfirmed"}${session?.status ? ` · replay session ${session.status}` : ""}`;
  const matches = (name) => name.toLowerCase().includes(query.trim().toLowerCase());
  const readings = readingCache[selected];
  function enterWorkspace(view) {
    if (viewport.current) mapScroll.current = [viewport.current.scrollLeft, viewport.current.scrollTop];
    setPanel(view);
    setMenu(null);
    setExpanded(false);
  }
  function backToMap() {
    setPanel(null);
    requestAnimationFrame(() => viewport.current?.scrollTo(...mapScroll.current));
  }
  const latest = readings?.[0];

  function select(name, reveal = false) {
    setSelected(name);
    setMenu(null);
    if (!reveal) directory.current?.querySelector(`[data-station-index="${stations.findIndex((row) => row.name === name)}"]`)?.scrollIntoView({ block: "nearest" });
    if (reveal) document.getElementById(`sm-marker-${stations.findIndex((row) => row.name === name)}`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }

  function openActions(event, name, atPointer = false) {
    event.preventDefault();
    setSelected(name);
    returnFocus.current = event.currentTarget;
    const rect = event.currentTarget.getBoundingClientRect();
    const x = atPointer && event.clientX ? event.clientX : rect.left;
    const y = atPointer && event.clientY ? event.clientY : rect.bottom;
    setMenu({ name, x: Math.max(8, Math.min(x, window.innerWidth - 198)), y: Math.max(8, Math.min(y, window.innerHeight - 102)) });
  }

  function reset() {
    setZoom(1);
    const node = viewport.current;
    if (zoom === 1) node.scrollTo((node.scrollWidth - node.clientWidth) / 2, (node.scrollHeight - node.clientHeight) / 2);
  }

  return <section className="sm">
    <header className="sm-intro"><div><small>OPERATIONS / NETWORK OVERVIEW</small><h1>Substation Monitoring</h1></div><span>{stations?.length ?? "—"} stations</span></header>
    {error && <p role="alert">{error}</p>}
    <div className="sm-layout" hidden={Boolean(panel)}>
      <section className={expanded ? "sm-map sm-expanded" : "sm-map"} aria-label="Sydney station map">
        <header className="sm-toolbar"><div><strong>Sydney metropolitan area</strong><small>Approximate suburb positions · no network topology</small></div><div className="sm-actions">
          <button aria-label="Zoom out" disabled={zoom <= 1} onClick={() => setZoom((value) => Math.max(1, value - 0.25))}>−</button>
          <button aria-label="Zoom in" disabled={zoom >= 2} onClick={() => setZoom((value) => Math.min(2, value + 0.25))}>+</button>
          <button onClick={reset}>Reset</button><button aria-pressed={expanded} onClick={() => setExpanded(!expanded)}>{expanded ? "Exit fullscreen" : "Fullscreen"}</button>
        </div></header>
        <div className="sm-viewport" tabIndex={0} aria-label="Scrollable geographic map" ref={viewport}
          onTouchStart={(event) => trackTouches(event, true)}
          onTouchMove={trackTouches}
          onTouchEnd={(event) => trackTouches(event, true)}
          onTouchCancel={() => { touchGesture.current = null; }}
          onPointerDown={(event) => {
            if (event.pointerType === "touch" || event.button !== 0 || event.target.closest("button")) return;
            const node = event.currentTarget;
            drag.current = [event.clientX, event.clientY, node.scrollLeft, node.scrollTop];
            node.setPointerCapture(event.pointerId);
          }}
          onPointerMove={(event) => {
            if (!drag.current) return;
            const [x, y, left, top] = drag.current;
            event.currentTarget.scrollTo(left + x - event.clientX, top + y - event.clientY);
          }}
          onLostPointerCapture={() => { drag.current = null; }}>
          <div className="sm-grid sm-geographic" style={{ width: coverage * zoom, height: coverage * zoom / mapAspect }}>
            <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path d={outline} fillRule="evenodd" /></svg>
            <img className="sm-basemap" src={basemap} alt="" draggable={false} onError={(event) => { event.currentTarget.hidden = true; }} />
            {stations?.map(({ name }, index) => {
              const geo = byName.get(name);
              if (!Number.isFinite(geo?.latitude)) return null;
              const [x, y] = project(geo.longitude, geo.latitude);
              return <button style={{ left: `${x}%`, top: `${y}%`, "--sm-pulse-delay": `${-((index * 0.173) % 1.2)}s` }} key={name} id={`sm-marker-${index}`}
              type="button" className={`sm-marker ${matches(name) ? "" : "sm-dim"}`}
              aria-pressed={name === selected} aria-label={name} aria-description={geo.accuracy}
              title={`${name} • ${source(name)} • ${status(name)} • ${geo.accuracy} • ${demand(readingCache[name]?.[0]?.demand_mw)}`}
              onClick={() => select(name)} onContextMenu={(event) => openActions(event, name, true)}>
              <i className={`sm-dot ${name === city ? health : replayAvailable(name) ? "replay-available" : "replay"}`} aria-hidden="true"><span className="sm-ring" /><span className="sm-ring sm-ring-second" /><span className="sm-orbit" /></i>
              </button>; })}
            {!stations && !error && <p role="status">Loading station directory…</p>}
          </div>
        </div>
        <footer className="sm-legend">{[["replay-available", "Historical data available"], ["replay", "Historical unconfirmed"], ["healthy", "Acquisition healthy"], ["warning", "Acquisition warning"], ["unknown", "Acquisition unknown"], ["fault", "Acquisition fault"]].map(([key, label]) => <span key={key}><i className={`sm-dot ${key}`} />{label}</span>)}<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a><a href="https://data.nsw.gov.au/data/en/dataset/nsw-foundation-spatial-data-framework-administrative-boundaries-suburb">© NSW Spatial Services · basemap and suburb boundaries</a></footer>
      </section>
      <aside className="sm-directory"><label>Station directory<input type="search" value={query} placeholder="Search stations" onChange={(event) => setQuery(event.target.value)} /></label>
        <div className="sm-list" ref={directory}>{stations?.filter(({ name }) => matches(name)).map(({ name }) => <button key={name} data-station-index={stations.findIndex((row) => row.name === name)} aria-pressed={selected === name} onClick={() => select(name, true)}>
          <strong>{name}</strong><span>{source(name)} · {demand(readingCache[name]?.[0]?.demand_mw)}</span><small>{status(name)}{positionsLabel(name)}</small>
        </button>)}
        {stations && !stations.some(({ name }) => matches(name)) && <p>No matching substations.</p>}</div>
        <button className="sm-open" disabled={!selected} aria-haspopup="dialog" onClick={(event) => openActions(event, selected)}>Station actions</button>
      </aside>
    </div>
    {menu && <div className="sm-menu-overlay" onClick={() => setMenu(null)}>
      <div role="dialog" aria-label={`Actions for ${menu.name}`} className="sm-menu" style={{ left: menu.x, top: menu.y }} onClick={(event) => event.stopPropagation()}>
        <button ref={menuButton} onClick={() => enterWorkspace("monitor")}>Live Monitoring</button>
        <button onClick={() => enterWorkspace("forecast")}>Forecasting</button>
      </div>
    </div>}
    {station && panel && <section className="sm-detail sm-workspace" aria-label={`${selected} ${panel}`}>
      <button className="sm-back" onClick={backToMap}>← Back to Substation Map</button>
      <header><div><small>{source(selected)} · {status(selected)}</small><h2>{selected}</h2></div><button aria-haspopup="dialog" onClick={(event) => openActions(event, selected)}>Station actions</button></header>
      {panel === "forecast" ? <HistoricalForecastPanel key={selected} fixedStation={selected} /> : <>
        <p>Latest saved demand <strong>{demand(latest?.demand_mw)}</strong> · {stamp(latest?.timestamp)}{latest?.source && ` · ${latest.source}`}</p>
        {selected === city && <CitySouthMonitoring />}
        <>
          <h3>Saved demand history</h3>
          {readings?.length ? <div className="sm-chart"><ResponsiveContainer width="100%" height="100%">
            <LineChart data={[...readings].reverse()}><XAxis dataKey="timestamp" tickFormatter={(v) => stamp(v).slice(5, 16)} /><YAxis unit=" MW" /><Tooltip labelFormatter={stamp} /><Line dataKey="demand_mw" name="Saved reading (MW)" stroke="#60a5fa" dot={false} isAnimationActive={false} /></LineChart>
          </ResponsiveContainer></div> : <p role="status">{selected !== city && !stationId ? "Saved demand history has no matching station ID." : readings === undefined ? "Loading saved demand…" : readings === null ? "Saved demand history unavailable." : "No saved demand readings for this station."}</p>}
        </>
        {selected === city && <details><summary>Legacy acquisition records</summary><OriginalAcquisition /></details>}
      </>}
    </section>}
  </section>;
}
