import { useEffect, useState } from "react";
import api from "../../api/api";
import MeterPreview from "./MeterPreview";
import { reportArchive } from "../../api/api";
import "./CitySouthMonitoring.css";

const base = "/api/image-acquisitions";
const refreshMs = 5000;
const staleMs = 20000;
const utcFormat = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium", timeStyle: "medium", timeZone: "UTC",
});
const stamp = (value) => value ? `${utcFormat.format(new Date(value))} UTC` : "Unavailable";
const demand = (value) => value == null ? "—" : `${value.toFixed(2)} MW`;
const confidence = (value) => !Number.isFinite(value) || value < 0 || value > 1 ? "Unavailable" : `${(value * 100).toFixed(1)}%`;

function AcquisitionImage({ id, sequence }) {
  const [result, setResult] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    let objectUrl;
    api.get(`${base}/${id}/image`, { responseType: "blob", signal: controller.signal })
      .then(({ data }) => {
        if (controller.signal.aborted) return;
        objectUrl = URL.createObjectURL(data);
        setResult({ url: objectUrl });
      })
      .catch((error) => {
        if (controller.signal.aborted) return;
        const status = error.response?.status;
        setResult({ error: status === 409 ? "Image failed integrity verification"
          : status === 401 || status === 403 ? "Authentication required" : "Image unavailable" });
      });
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [id]);

  if (!result?.url) return <p className="od-empty" role="status">{result?.error || "Loading original JPEG…"}</p>;
  return <figure style={{ margin: 0 }}>
    <img src={result.url} alt={`Original meter photograph, capture ${sequence}`}
      width={800} height={600} style={{ width: "100%", height: "auto", display: "block" }} />
    
  </figure>;
}

const PAGE_SIZE = 5;

export default function CitySouthMonitoring() {
  const [snapshot, setSnapshot] = useState(null);
  const [error, setError] = useState(null);
  const [now, setNow] = useState(Date.now);
  const [selection, setSelection] = useState(null);
  const [page, setPage] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let retryTimer;
    const clock = setInterval(() => setNow(Date.now()), 1000);
    async function refresh() {
      const started = performance.now();
      const config = { signal: controller.signal, timeout: 8000 };
      const read = (limit, offset) => api.get(`${base}/history`, {
        ...config, params: { substation_id: 11, limit, offset },
      });
      try {
        const [history, newest] = await Promise.allSettled([
          read(PAGE_SIZE + 1, page * PAGE_SIZE),
          ...(page ? [read(1, 0)] : []),
        ]);
        if (controller.signal.aborted) return;
        if (history.status === "rejected") throw history.reason;
        if (newest?.status === "rejected") throw newest.reason;
        const items = history.value.data.items;
        setSnapshot({ page, items, latest: (newest?.value.data.items ?? items)[0] });
        setError(null);
      } catch (failure) {
        if (controller.signal.aborted) return;
        const status = failure.response?.status;
        setError(status === 401 || status === 403 ? "Authentication required" : "Acquisition API unavailable");
      }
      retryTimer = setTimeout(refresh, Math.max(0, refreshMs - (performance.now() - started)));
    }
    refresh();
    return () => {
      controller.abort();
      clearTimeout(retryTimer);
      clearInterval(clock);
    };
  }, [page]);

  const latest = snapshot?.latest;
  const shown = selection ?? latest;
  const items = snapshot?.page === page ? snapshot.items : [];
  const stale = latest && now - Date.parse(latest.server_received_utc) >= staleMs;
  const activity = latest ? stale ? "Stale · no recent receipts" : "Recent captures"
    : snapshot ? "No recorded captures" : "Loading captures…";

  return <div className="od-city">
    <p className="od-city-meta">City South 132/11 kV · ESP32-CAM OCR · Simulated meter
      <span role="status">{activity}</span></p>
    {error && <p className="od-error" role="alert">{error}. {snapshot && "Showing the last available evidence. "}Retrying…</p>}
    <div className="od-grid-equal od-city-media">
      {reportArchive ? <section className="od-card"><h3>Live Meter Stream</h3><p className="od-muted">Live preview is unavailable in the report archive.</p></section> : <MeterPreview />}
      <section className="od-card">
        <header className="od-city-head">
          <h3>{selection ? "Selected Captured Image" : "Latest Captured Image"}</h3>
          {selection && <button type="button" onClick={() => setSelection(null)}>Follow Latest</button>}
        </header>
        {shown && <p className="od-muted">Capture #{shown.capture_sequence} · {stamp(shown.server_received_utc)}</p>}
        <div className="od-city-image">
          {shown ? <AcquisitionImage key={shown.acquisition_id} id={shown.acquisition_id}
            sequence={shown.capture_sequence} /> : <p className="od-muted">No image available</p>}
        </div>
      </section>
    </div>
    <section className="od-card">
      <header className="od-city-head"><h3>Processed OCR Result</h3>
        {shown && <span className="od-city-status">{shown.validation_status.replace("_", " ")}</span>}
      </header>
      {shown ? <>
        <dl className="od-city-result">
          <div><dt>Recognized demand</dt><dd className="od-city-demand">{demand(shown.demand_mw)}</dd></div>
          <div><dt>OCR confidence</dt><dd>{confidence(shown.ocr_confidence)}</dd></div>
          <div><dt>Raw OCR text</dt><dd>{shown.raw_ocr_text || "Unavailable"}</dd></div>
          <div><dt>OCR inference</dt><dd>{shown.inference_ms == null ? "Unavailable" : `${shown.inference_ms.toFixed(1)} ms`}</dd></div>
        </dl>
        {shown.validation_message && <p className="od-muted">{shown.validation_message}</p>}
      </> : <p className="od-muted">No OCR result available</p>}
    </section>
    <section className="od-card">
      <header className="od-city-head"><h3>Recent Acquisitions</h3><span className="od-muted">Page {page + 1}</span></header>
      <div className="od-table-wrap"><table className="od-table">
        <thead><tr><th>Receipt time</th><th>Demand (MW)</th><th>Sequence</th><th>Confidence</th><th>Validation</th></tr></thead>
        <tbody>{items.length ? items.slice(0, PAGE_SIZE).map((row) =>
          <tr key={row.acquisition_id} className={shown?.acquisition_id === row.acquisition_id ? "od-city-selected" : ""}
            onClick={() => setSelection(row)}>
            <td>{stamp(row.server_received_utc)}</td><td>{row.demand_mw?.toFixed(2) ?? "—"}</td>
            <td><button type="button" aria-label={`Inspect capture ${row.capture_sequence}`}
              aria-pressed={shown?.acquisition_id === row.acquisition_id} onClick={(event) => {
                event.stopPropagation(); setSelection(row);
              }}>#{row.capture_sequence}</button></td>
            <td>{confidence(row.ocr_confidence)}</td><td>{row.validation_status.replace("_", " ")}</td>
          </tr>
        ) : <tr><td colSpan={5}>{error ? "History unavailable" : snapshot?.page === page
          ? "No acquisitions" : "Loading history…"}</td></tr>}</tbody>
      </table></div>
      <nav className="od-city-paging" aria-label="Acquisition history pages">
        {page > 0 && <button type="button" onClick={() => setPage(page - 1)}>Newer</button>}
        <button type="button" disabled={items.length <= PAGE_SIZE} onClick={() => setPage(page + 1)}>View More</button>
      </nav>
    </section>
  </div>;
}
