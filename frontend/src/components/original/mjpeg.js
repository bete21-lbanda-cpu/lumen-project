const decoder = new TextDecoder();
const MAX_HEADER = 256;
const MAX_FRAME = 128 * 1024;
const HEADER = /^--frame\r\nContent-Type: image\/jpeg\r\nContent-Length: (\d{1,6})$/i;

export async function readMjpeg(stream, onFrame, signal) {
  const reader = stream.getReader();
  let cancellation;
  const cancelRead = () => (cancellation ??= reader.cancel().catch(() => {}));
  signal?.addEventListener("abort", cancelRead, { once: true });
  if (signal?.aborted) cancelRead();
  const header = new Uint8Array(MAX_HEADER);
  let cursor = 0;
  let frame;
  let used = 0;
  let trailer = 0;
  try {
    while (!signal?.aborted) {
      const { done, value } = await reader.read();
      if (done || signal?.aborted) break;
      for (let i = 0; i < value.length;) {
        if (trailer) {
          if (value[i++] !== (trailer === 2 ? 13 : 10)) throw new Error("Invalid preview separator");
          trailer--;
        } else if (frame) {
          const length = Math.min(value.length - i, frame.length - used);
          frame.set(value.subarray(i, i + length), used);
          used += length;
          i += length;
          if (used === frame.length) {
            if (frame[0] !== 255 || frame[1] !== 216 || frame[2] !== 255)
              throw new Error("Invalid preview JPEG");
            onFrame(frame);
            frame = undefined;
            trailer = 2;
          }
        } else {
          if (cursor === MAX_HEADER) throw new Error("Oversized preview header");
          header[cursor++] = value[i++];
          if (cursor < 4 || header[cursor - 4] !== 13 || header[cursor - 3] !== 10 ||
              header[cursor - 2] !== 13 || header[cursor - 1] !== 10) continue;
          const match = HEADER.exec(decoder.decode(header.subarray(0, cursor - 4)));
          const size = Number(match?.[1]);
          if (!match || size < 3 || size > MAX_FRAME) throw new Error("Invalid preview frame length");
          frame = new Uint8Array(size);
          used = cursor = 0;
        }
      }
    }
    if (!signal?.aborted && (cursor || frame || trailer)) throw new Error("Incomplete preview frame");
  } finally {
    signal?.removeEventListener("abort", cancelRead);
    try { await cancelRead(); } finally { reader.releaseLock(); }
  }
}
