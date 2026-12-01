import { readMjpeg } from "./mjpeg.js";

const FIRST_RETRY_MS = 1000;
const MAX_RETRY_MS = 16000;

function waitForRetry(ms, signal) {
  if (signal.aborted) return Promise.resolve();
  return new Promise((resolve) => {
    const finish = () => {
      clearTimeout(timer);
      signal.removeEventListener("abort", finish);
      resolve();
    };
    const timer = setTimeout(finish, ms);
    signal.addEventListener("abort", finish, { once: true });
  });
}

// A replacement mount waits for the previous reader to release its connection.
let previous = Promise.resolve();

export function runMeterPreview({ request, signal, onStatus, onFrame, wait = waitForRetry }) {
  const run = previous.then(async () => {
    let delay = FIRST_RETRY_MS;
    while (!signal.aborted) {
      onStatus("Connecting…");
      try {
        const stream = await request(signal);
        await readMjpeg(stream, (bytes) => {
          if (signal.aborted) return;
          delay = FIRST_RETRY_MS;
          onFrame(bytes);
        }, signal);
        if (signal.aborted) return;
        onStatus("Reconnecting…");
      } catch (error) {
        // The fetch adapter also exposes HTTP error bodies as readable streams.
        try {
          await error.response?.data?.cancel?.();
        } catch {
          // Closing a stream whose transport has already failed needs no retry.
        }
        if (signal.aborted) return;
        const code = error.response?.status;
        if (code === 401 || code === 403) {
          onStatus("Preview authentication failed. Check your LUMEN session.");
          return;
        }
        onStatus(code === 503 ? "Preview temporarily paused"
          : code === 429 ? "Preview is in use. Retrying…"
            : "Preview connection interrupted. Retrying…");
      }
      await wait(delay, signal);
      delay = Math.min(delay * 2, MAX_RETRY_MS);
    }
  });
  previous = run.catch(() => {});
  return run;
}
