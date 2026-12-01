import assert from "node:assert/strict";
import { test } from "node:test";
import { readMjpeg } from "../../Load_Forecast_FYP_v2.0/frontend/src/components/original/mjpeg.js";

const prefix = "--frame\r\nContent-Type: image/jpeg\r\nContent-Length: ";
const jpeg = Buffer.from([255, 216, 255, 217]);
const part = Buffer.concat([Buffer.from(prefix + "4\r\n\r\n"), jpeg, Buffer.from("\r\n")]);

test("multipart JPEGs survive arbitrary chunk boundaries", async () => {
  const data = Buffer.concat([part, part]);
  const stream = new ReadableStream({
    start(controller) {
      for (const byte of data) controller.enqueue(Uint8Array.of(byte));
      controller.close();
    },
  });
  const result = [];
  await readMjpeg(stream, (frame) => result.push(Buffer.from(frame)));
  assert.deepEqual(result, [jpeg, jpeg]);
  assert.equal(stream.locked, false);
});

test("oversized frames cancel the upstream read", async () => {
  let cancelled = false;
  const stream = new ReadableStream({
    start(controller) { controller.enqueue(Buffer.from(prefix + "131073\r\n\r\n")); },
    cancel() { cancelled = true; },
  });
  await assert.rejects(readMjpeg(stream, assert.fail), /Invalid preview frame length/);
  assert.equal(cancelled, true);
  assert.equal(stream.locked, false);
});
