import { useEffect, useState } from "react";
import api from "../api/api";

export default function ReplayStatusPanel() {
    const [state, setState] = useState(null);
    const [completed, setCompleted] = useState(null);
    const [error, setError] = useState("");
    const [retry, setRetry] = useState(0);
    const [imageUrl, setImageUrl] = useState(null);

    useEffect(() => {
        let alive = true;
        let timer;
        const refresh = async () => {
            try {
                const [current, finished] = await Promise.allSettled([
                    api.get("/api/replay/active"),
                    api.get("/api/replay/latest-completed"),
                ]);
                if (!alive) return;
                if (current.status === "fulfilled") {
                    setState(current.value.data);
                    setError("");
                } else {
                    setError(`Replay read failed (${current.reason.response?.status || current.reason.code || "network error"}).`);
                }
                if (finished.status === "fulfilled") setCompleted(finished.value.data);
            } catch (err) {
                if (alive) setError(err.response?.data?.detail || "Replay state unavailable");
            }
        };
        refresh();
        timer = setInterval(refresh, 30000);
        return () => { alive = false; clearInterval(timer); };
    }, [retry]);

    useEffect(() => {
        let alive = true;
        let objectUrl;
        const ref = state?.latest_capture?.image_reference;
        setImageUrl(null);
        if (ref) {
            api.get(ref, { responseType: "blob" }).then((response) => {
                objectUrl = URL.createObjectURL(response.data);
                if (alive) setImageUrl(objectUrl);
                else URL.revokeObjectURL(objectUrl);
            }).catch(() => {});
        }
        return () => { alive = false; if (objectUrl) URL.revokeObjectURL(objectUrl); };
    }, [state?.latest_capture?.image_reference]);

    const capture = state?.latest_capture;
    const latency = capture?.capture_to_ingestion_seconds;
    return <section aria-label="Historical replay acquisition" style={{ background: "#10243a", color: "white", padding: 20, borderRadius: 12, marginBottom: 24 }}>
        <h2 style={{ marginTop: 0 }}>LIVE ACQUISITION — HISTORICAL REPLAY</h2>
        {error && <p role="alert">{error}</p>}
        {error && <button type="button" onClick={() => setRetry((value) => value + 1)}>Retry replay read</button>}
        {!error && !state && <p>Loading replay state…</p>}
        {state && !state.available && <p>{state.message || "Replay unavailable"}</p>}
        {state?.available && <>
            <p>Session: {state.replay_session_id} · {state.status} · {state.mode}</p>
            <p>Source interval: {state.current_source_timestamp || "Not started"} · Sequence: {state.source_sequence ?? "—"}</p>
            <p>Demonstration time: {new Date().toLocaleString()} · Last replay advance: {state.last_advanced_at ? new Date(state.last_advanced_at).toLocaleString() : "—"}</p>
            <p>Current interval: {state.current_interval?.accepted_stations ?? 0}/31 accepted stations · City South: {state.current_interval?.city_south_status || "unavailable"}</p>
            <p>Camera: {state.camera_status === "unverified_no_heartbeat" ? "unavailable or unverified (no heartbeat)" : state.camera_status} · Last checked: {state.camera_checked_at ? new Date(state.camera_checked_at).toLocaleString() : "—"}</p>
            {capture ? <div>
                <p>Latest image attempt #{capture.id}: {capture.validation_status}{capture.rejection_reason ? ` (${capture.rejection_reason})` : ""}</p>
                <p>Source time: {capture.observation_timestamp} · Captured: {capture.captured_at ? new Date(capture.captured_at).toLocaleString() : "—"} · Ingested: {capture.ingested_at ? new Date(capture.ingested_at).toLocaleString() : "—"}</p>
                <p>OCR value: {capture.demand_mw == null ? "Unavailable" : `${capture.demand_mw} MW`} · Capture-to-ingestion: {Number.isFinite(latency) && latency >= 0 ? `${latency.toFixed(2)} s` : "Unavailable"}</p>
                <p>Source sequence verification: {capture.timing_verified ? "Software contract verified; physical LCD synchronization still requires bench check" : "Unverified"}</p>
                {imageUrl ? <a href={imageUrl} target="_blank" rel="noreferrer"><img src={imageUrl} alt={`Captured LCD for attempt ${capture.id}`} style={{ maxWidth: 280, display: "block" }} /></a> : <p>Captured image preview unavailable</p>}
            </div> : <p>No camera/OCR image has been recorded for this session.</p>}
        </>}
        {completed?.available && completed.replay_session_id !== state?.replay_session_id &&
            <p>Completed FY2025 replay: {completed.replay_session_id} · {completed.status} · source {completed.current_source_timestamp || "unavailable"} · {completed.current_interval?.accepted_stations ?? "—"}/31 simulated SCADA stations · City South: {completed.current_interval?.city_south_status || "unavailable"} · OCR: {completed.latest_capture?.demand_mw ?? "unavailable"}</p>}
    </section>;
}
