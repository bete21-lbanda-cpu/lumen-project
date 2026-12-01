import { acquisitionHealthUrl } from "../../api/api";
import { useEffect, useState } from "react";

const labels = { healthy: "Acquisition healthy", warning: "Acquisition warning", fault: "Acquisition fault", unknown: "Acquisition status unknown" };

export default function useAcquisitionAlerts() {
  const [alerts, setAlerts] = useState([]);
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function poll() {
      let status = "unknown";
      let reason = "Health service unreachable";
      try {
        const response = await fetch(acquisitionHealthUrl, {
          cache: "no-store", signal: AbortSignal.any([controller.signal, AbortSignal.timeout(2800)]),
        });
        if (response.ok) {
          const data = await response.json();
          status = Object.hasOwn(labels, data.status) ? data.status : "unknown";
          reason = typeof data.reason === "string" ? data.reason : "";
        }
      } catch {
        // Show unknown when the authoritative service cannot be reached.
      }
      if (controller.signal.aborted) return;
      const at = new Date().toISOString();
      setAlerts((previous) => {
        if (previous[0]?.status === status) return previous;
        const recovered = status === "healthy" && ["warning", "fault", "unknown"].includes(previous[0]?.status);
        return [{ status, reason, label: recovered ? "Acquisition recovered" : labels[status], at }, ...previous].slice(0, 8);
      });
      timer = setTimeout(poll, 3000);
    }
    void poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, []);
  return alerts;
}
