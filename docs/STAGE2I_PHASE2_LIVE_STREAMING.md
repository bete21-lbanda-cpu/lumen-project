# Stage 2I Phase 2 genuine MJPEG preview

The preview feature is implemented in a separate AI Thinker sketch. The approved COM9 flash and bounded physical tests passed on 24 November 2026. The board is running the preview variant. The original push-only sketch remains available for rollback.

## Architecture and files

- `ESP32CAM/meter_camera_push_stream/meter_camera_push_stream.ino` keeps the existing pin map, profile 3 sensor settings, SVGA JPEG quality, five-second upload schedule and HTTP POST protocol. `preview.h` adds a one-client MJPEG endpoint on port 81 and one 128 KiB PSRAM slot.
- Only the Arduino loop calls `esp_camera_fb_get()`. It prioritizes due uploads, samples preview on demand at a target of 1 FPS and skips preview in the final 350 ms before an upload is due. It copies optional JPEGs, returns the camera driver buffer and uses a nonblocking slot lock. The HTTP task has a one-second send wait limit. A push failure pauses preview for 15 seconds. A missing or oversized preview frame is skipped. The driver capture call can still block if the sensor stalls, so the priority guard is not a real-time deadline guarantee. [Espressif camera driver](https://github.com/espressif/esp32-camera) · [ESP-IDF HTTP server](https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-reference/protocols/esp_http_server.html)
- `backend/app/api/routes/meter_preview.py` and `image_acquisitions.py` add authenticated `GET /api/image-acquisitions/preview` with the existing operator or loopback demo reader. The proxy builds a fixed private IPv4 origin from environment configuration, forwards a separate preview key, refuses redirects and ignores HTTP proxy settings. It allows one stream per backend process and limits it to 120 seconds and 16 MiB. Read timeouts and cancellation close the upstream stream. Run one backend worker for a global one-viewer limit. Use port 81 only on the trusted demo LAN and do not forward it publicly. Camera-to-host HTTP on the LAN does not provide transport encryption.
- `frontend/src/components/original/MeterPreview.jsx`, `mjpeg.js`, and `CitySouthMonitoring.jsx` add Start/Stop, connection status, and last-frame time. Axios's fetch adapter uses the existing bearer-token interceptor. The multipart reader limits each JPEG to 128 KiB, cancels when stopped and releases obsolete image URLs. The saved JPEG and OCR evidence panels retain their original UUID selection flow.
- `stage2e/provision_stage2i_preview.py` prepares private headers without replacing existing ones. The backend and parser checks are `stage2e/test_stage2i_preview.py` and `stage2e/test_stage2i_mjpeg.mjs`.

## Compile, flash and roll back

In the hardware project, use the installed Arduino CLI. The local private headers have been prepared. On another checkout, run the provisioning command first. It copies the working push settings and creates a separate preview key.

```powershell
Set-Location 'C:\Users\bete2\Desktop\final year project'
& '.\ocr_experiment\pretrained_ocr_benchmark\.venv\Scripts\python.exe' -B stage2e/provision_stage2i_preview.py
$cli = "$env:ProgramFiles\Arduino IDE\resources\app\lib\backend\resources\arduino-cli.exe"
$cfg = "$env:USERPROFILE\.arduinoIDE\arduino-cli.yaml"
$board = 'esp32:esp32:esp32cam:CPUFreq=240,FlashFreq=80,FlashMode=qio,PartitionScheme=huge_app,EraseFlash=none'
& $cli --config-file $cfg compile -j 2 --fqbn $board ESP32CAM/meter_camera_push_stream
```

After explicit approval, close COM9 Serial Monitor and run:

```powershell
& $cli --config-file $cfg compile -j 2 --fqbn $board --upload --port COM9 ESP32CAM/meter_camera_push_stream
.\stage2e\board.ps1 Monitor Camera COM9
```

Expected preview serial messages are `MJPEG preview ready :81; free PSRAM=…`, `MJPEG preview connected` and `MJPEG preview disconnected`. Normal uploads still report `seq=… HTTP=202 receipt confirmed` (200 for an idempotent retry). If the automatic bootloader fails, connect camera GPIO0 to GND, reset into the bootloader, run the upload, then remove the jumper and reset again. The S3 on COM7 needs no change.

Rollback after stopping the browser preview and closing COM9 Monitor:

```powershell
.\stage2e\board.ps1 Upload Camera COM9
```

That command selects the original verified `ESP32CAM/meter_camera_push/meter_camera_push.ino`. Remove the preview environment settings when next starting the backend. Saved images and OCR require no rollback.

## Enable the preview proxy and test after approval

Use the existing [Stage 2I backend launch](STAGE2I_STREAM_AND_OCR_VISUALIZATION.md), including its evidence-directory setting. Add these PowerShell lines before launching Uvicorn. Confirm that the camera's LAN address is still 192.168.1.178, and substitute its verified new address if it changed. Keep the key out of terminal output.

```powershell
$env:LUMEN_CAMERA_PREVIEW_HOST = '192.168.1.178'
$header = 'C:\Users\bete2\Desktop\final year project\ESP32CAM\meter_camera_push_stream\stream_config.h'
$env:LUMEN_CAMERA_PREVIEW_KEY = [regex]::Match((Get-Content -Raw -LiteralPath $header), 'STREAM_PREVIEW_KEY\s+"([0-9a-f]{48})"').Groups[1].Value
```

1. Confirm PostgreSQL, the sync worker, port 8001 and Vite are ready. Start the existing receiver against `stage2e/evidence-stage2f` using the bounded [Stage 2H procedure](STAGE2H_FINAL_INTEGRATION_TEST.md). Leave Preview stopped for one approximately 12-upload run. Save serial output, receiver receipts and the generated report.
2. Repeat with Preview active in **Live Monitoring → City South** and count distinct displayed frames over a timed interval. Open a second viewer to check the busy response. Stop the preview and confirm it reconnects on demand. Include one browser disconnect in the test.
3. Compare HTTP successes against attempts in each window, capture and receipt intervals, OCR inference and DB latency, measured FPS, and resets or low-memory signs. Use the same meter, lighting, OCR setup and LAN. Treat upload failures, sustained scheduling drift, resets or memory exhaustion as reasons to stop, power down if needed and restore the original push sketch. The 120-second frontend session can be started again deliberately.

The Stage 2H push-only reference was 12/12 receiver receipts, usually about 5 s between frames and mean OCR inference of 1.030 s. The physical comparison below uses the same preview firmware in both modes.

## Software verification

The backend mock-camera check passed authentication, multipart forwarding, redirect rejection, the one-viewer limit and client-disconnect cleanup. The existing acquisition history and forecast returned HTTP 200 through the same app. Parser tests passed fragmented frames and oversize cancellation. Focused ESLint and the Vite production build passed, with the existing large-chunk and unresolved hero-image warnings.

Arduino CLI compiled the final preview-enabled sketch under ESP32 core 3.3.11 using the AI Thinker profile and private headers. It reported 1,154,745 bytes of flash (36%) and 60,496 bytes of static RAM (18%). The 128 KiB preview slot is allocated in PSRAM at startup. The local backend on port 8001 returned HTTP 401 for unauthenticated preview, 503 for authenticated preview while unconfigured and 200 for the existing authenticated saved JPEG. No hardware upload was performed.

## Physical results

The approved COM9 upload built with ESP32 core 3.3.11 and the AI Thinker settings above. Esptool identified ESP32-D0WD-V3 revision 3.1, verified the written flash hashes and reset via RTS. No GPIO0 or manual reset was needed. The uploaded build reported 1,154,913 flash bytes and 60,496 bytes of static RAM. The original push sketch's SHA-256 was identical before and after (`659C9D2CD22794C65BF3C6F070642173593BEA0D7E38AD3B52C3F7A9DC6743B1`).

| Measured window | Receiver and database | Camera acknowledgment | Receipt interval | Mean OCR inference |
| --- | --- | --- | --- | --- |
| Preview OFF, sequences 18–29 | 12/12 stored, 12 accepted | 12 confirmed, 0 unconfirmed | 5.050 s average, range 2.050–7.844 s | 1.023 s |
| Preview ON, sustained session, sequences 73–75 | 3/3 stored, 3 accepted | 2 confirmed, 1 timed out (-11) | 5.103 s average, range 4.049–6.158 s | 1.018 s |
| Preview ON, Stop/reconnect check, sequences 143–144 | 2/2 stored, 2 accepted | 2 confirmed | Short check | See per-capture report |

The sustained browser sample decoded six distinct 800×600 MJPEG frames between 01:11:26.123 and 01:11:33.587 local time, about **0.67 FPS** over the five measured inter-frame intervals. During the same session the Latest Captured Image advanced and its Processed OCR Result remained available. Camera serial confirms the stream connected while push receipts continued. Stop Preview removed the live image, released the connection and allowed an immediate reconnect. The camera logged two matching disconnects in the cleanup run. No resets or memory errors were observed. Static RAM increased from 60,464 to 60,496 bytes compared with the verified push-only build, and the preview reserves a 128 KiB PSRAM slot even when stopped. Runtime heap and PSRAM watermarks were not measured.

Startup and receiver transitions produced `HTTP=-1` while Preview was off, including eight consecutive startup failures before the stable OFF sample. Two preview connection attempts returned unavailable and a later attempt rendered successfully. The sustained preview ended as the camera paused preview after the `-11` acknowledgment timeout. PostgreSQL contains that JPEG and OCR row. An earlier mixed window also logged `-11` on a committed upload before the first successful preview. The short sample showed no missing server-side acquisitions or sustained upload disruption concurrent with preview. It cannot establish long-run parity or isolate the cause of the timeouts. The preview variant was retained.

Four bounded windows added 46 hash-verified JPEGs and database rows, taking the total from 17 to 63. There were 45 accepted additions and one rejected OCR result (sequence 76, after the sustained preview disconnected). Existing records and evidence were retained. Preview and the bounded receiver were stopped. The full backend and frontend remain available for inspecting saved results. Raw reports in `stage2e/evidence-stage2f` are:

- `stage2h-20261123T230736Z.json` — OFF baseline, 12 rows.
- `stage2h-20261123T230957Z.json` — mixed connection window, 13 rows.
- `stage2h-20261123T231144Z.json` — sustained preview window, 13 rows including transitions.
- `stage2h-20261123T231726Z.json` — Stop/reconnect window, eight rows.
- `stage2i-preview-serial-20261123T230558Z.log`, `stage2i-preview-on-serial-20261123T231026Z.log`, and `stage2i-preview-stop-20261123T231705Z.log` — camera-side evidence.
