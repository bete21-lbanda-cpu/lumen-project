import { useEffect, useRef, useState } from "react";
import api from "../../api/api";
import { runMeterPreview } from "./meterPreviewSession";

async function requestPreview(signal) {
  const { data } = await api.get("/api/image-acquisitions/preview", {
    adapter: "fetch", responseType: "stream", signal, timeout: 130000,
  });
  return data;
}

export default function MeterPreview() {
  const [enabled, setEnabled] = useState(true);
  const [visible, setVisible] = useState(() => !document.hidden);
  const [status, setStatus] = useState("Connecting…");
  const [frame, setFrame] = useState(null);
  const cancelCurrent = useRef(null);

  useEffect(() => {
    const updateVisibility = () => {
      if (document.hidden) cancelCurrent.current?.();
      setVisible(!document.hidden);
    };
    document.addEventListener("visibilitychange", updateVisibility);
    return () => document.removeEventListener("visibilitychange", updateVisibility);
  }, []);

  useEffect(() => {
    if (!enabled || !visible) return;
    const controller = new AbortController();
    let lastUrl;
    const clearFrame = () => {
      if (lastUrl) URL.revokeObjectURL(lastUrl);
      lastUrl = undefined;
    };
    const cancel = () => {
      controller.abort();
      clearFrame();
    };
    cancelCurrent.current = cancel;

    runMeterPreview({
      request: requestPreview,
      signal: controller.signal,
      onStatus(message) {
        clearFrame();
        setFrame(null);
        setStatus(message);
        if (message.startsWith("Preview authentication failed")) setEnabled(false);
      },
      onFrame(bytes) {
        clearFrame();
        lastUrl = URL.createObjectURL(new Blob([bytes], { type: "image/jpeg" }));
        setFrame({ url: lastUrl, received: new Date().toLocaleTimeString() });
        setStatus("Connected");
      },
    }).catch(() => {
      if (controller.signal.aborted) return;
      clearFrame();
      setFrame(null);
      setStatus("Preview stopped unexpectedly. Select Start Preview to retry.");
      setEnabled(false);
    });
    return () => {
      cancelCurrent.current = null;
      cancel();
    };
  }, [enabled, visible]);

  const activeFrame = enabled && visible && frame;
  return <section className="od-card">
    <header className="od-city-head"><h3>Live Meter Stream</h3><button type="button" onClick={() => {
      if (enabled) cancelCurrent.current?.();
      setStatus(enabled ? "Stopped" : "Connecting…");
      setFrame(null);
      setEnabled(!enabled);
    }}>{enabled ? "Stop Preview" : "Start Preview"}</button></header>
    <p className="od-muted" role="status">{enabled && !visible ? "Preview suspended while hidden" : status}
      {activeFrame && ` · Last frame ${frame.received}`}</p>
    <div className="od-city-image">
      {activeFrame ? <img src={frame.url} alt="Live ESP32-CAM meter view" width={800} height={600} />
        : <p className="od-muted">View-only camera preview</p>}
    </div>
  </section>;
}
