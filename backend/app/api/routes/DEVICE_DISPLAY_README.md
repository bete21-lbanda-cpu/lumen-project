# Bounded ESP32-S3 display service

Set `LUMEN_DEVICE_KEY` outside source control. The service loads the verified 96-row CSV from `LUMEN_DEVICE_DATASET` (defaulting to the hardware project's generated CSV) and keeps command state in memory. It does not write PostgreSQL, alter replay rows or start a replay.

Endpoints:

- `GET /api/device/display/next` — device key header `X-Device-Key`; returns 200 pending command or 204 when none exists.
- `POST /api/device/display/ack` — same header; validates exact command identity, dataset, sequence, timestamp and two-decimal displayed value. An exact duplicate acknowledgement is idempotent; a conflicting reuse of a command ID is rejected.
- `POST /api/device/display/test/issue` — local supervised test utility; issues a unique bounded command for a session and sequence 0–95.
- `GET /api/device/display/test/state` — local inspection of pending and recent acknowledgements.

The process-local state is deliberate for the three-sequence hardware smoke test. A durable production command table and replay/capture integration require a separately reviewed migration after physical verification.

The test utility rejects a sequence at or below the last acknowledged sequence for the same session, preventing stale commands from moving the device backwards. Use a new session after a device reboot.
