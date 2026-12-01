import assert from "node:assert/strict";
import { test } from "node:test";
import { runMeterPreview } from "../../Load_Forecast_FYP_v2.0/frontend/src/components/original/meterPreviewSession.js";

const part = Buffer.concat([
  Buffer.from("--frame\r\nContent-Type: image/jpeg\r\nContent-Length: 4\r\n\r\n"),
  Buffer.from([255, 216, 255, 217]),
  Buffer.from("\r\n"),
]);

function multipart({ close = false, onCancel } = {}) {
  return new ReadableStream({
    start(controller) {
      controller.enqueue(part);
      if (close) controller.close();
    },
    cancel() { return onCancel?.(); },
  });
}

function fixture(options) {
  const controller = new AbortController();
  const statuses = [];
  const run = runMeterPreview({
    signal: controller.signal,
    onStatus: (status) => statuses.push(status),
    onFrame: assert.fail,
    ...options,
  });
  return { controller, statuses, run };
}

test("renews a finished proxy session and receives another live JPEG", async () => {
  let requests = 0;
  let frames = 0;
  const waits = [];
  const { controller, statuses, run } = fixture({
    request: async () => { requests++; return multipart({ close: true }); },
    onFrame: () => { if (++frames === 2) controller.abort(); },
    wait: async (ms) => { waits.push(ms); },
  });
  await run;
  assert.equal(requests, 2);
  assert.equal(frames, 2);
  assert.deepEqual(waits, [1000]);
  assert.ok(statuses.includes("Reconnecting…"));
});

test("recovers from 503 and network failures with capped backoff", async () => {
  let requests = 0;
  const waits = [];
  const { controller, statuses, run } = fixture({
    request: async () => {
      requests++;
      if (requests === 1) throw { response: { status: 503 } };
      if (requests < 8) throw new Error("Offline");
      return multipart();
    },
    onFrame: () => controller.abort(),
    wait: async (ms) => { waits.push(ms); },
  });
  await run;
  assert.equal(requests, 8);
  assert.ok(statuses.includes("Preview temporarily paused"));
  assert.deepEqual(waits, [1000, 2000, 4000, 8000, 16000, 16000, 16000]);
});

for (const status of [401, 403]) {
  test(`HTTP ${status} stops retries and explicitly cancels the error body`, async () => {
    let cancelled = false;
    const { statuses, run } = fixture({
      request: async () => {
        throw { response: { status, data: { cancel: async () => { cancelled = true; } } } };
      },
      wait: assert.fail,
    });
    await run;
    assert.ok(cancelled);
    assert.match(statuses.at(-1), /authentication failed/);
  });
}

test("manual stop cancels the actual retry timer", async () => {
  let requests = 0;
  const { controller, run } = fixture({
    request: async () => { requests++; throw new Error("Offline"); },
  });
  await new Promise((resolve) => setImmediate(resolve));
  controller.abort();
  await run;
  assert.equal(requests, 1);
});

test("effect replay does not open a connection for the cancelled mount", async () => {
  const old = fixture({ request: assert.fail });
  old.controller.abort();
  const replacement = fixture({
    request: async () => multipart(),
    onFrame: () => replacement.controller.abort(),
  });
  await Promise.all([old.run, replacement.run]);
});

test("replacement waits for cancellation to release the active reader", async () => {
  let release;
  let received;
  const firstFrame = new Promise((resolve) => { received = resolve; });
  const stop = new Promise((resolve) => { release = resolve; });
  const old = fixture({
    request: async () => multipart({ onCancel: () => stop }),
    onFrame: received,
  });
  await firstFrame;
  old.controller.abort();

  let replacementStarted = false;
  const next = fixture({
    request: async () => { replacementStarted = true; return multipart(); },
    onFrame: () => next.controller.abort(),
  });
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(replacementStarted, false);
  release();
  await Promise.all([old.run, next.run]);
  assert.ok(replacementStarted);
});
