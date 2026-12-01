# Stage 1: historical replay and acquisition foundation

This is a controlled **Ausgrid FY2025 historical replay**, not live ESCOM monitoring. The checked-in firmware still displays 1 May 2019; it was not changed. A physical LCD-to-controller synchronization signal has not yet been verified, so a camera worker stores images as `timing_unverified` and cannot produce accepted City South station observations. A dry-run fixture can assert an interval explicitly for software testing.

## Source and time contract

The read-only source is `backend/data/processed/fy2025_replay_31_station.csv`, prepared from `backend/data/source/observations.npz`. The canonical station order comes from `app/ml/preprocessing/station_replay_adapter.py`. `observation_timestamp` is the publisher's local 15-minute wall-time label with no UTC offset encoded; it must not be converted to November 2026. `captured_at`, `ocr_started_at`, `ocr_completed_at` and `ingested_at` are timezone-aware real wall-clock instants. The camera worker currently records host receipt time in `captured_at`, since the camera has no verified on-device exposure timestamp. The image is saved and fsynced before its attempt row is committed. A crash between those steps can leave an orphan image that should be reconciled; it will not overwrite the reference dataset.

Recommended first segment: **15 May 2024 00:00–23:45**. Direct metadata inspection found 672 preceding City South intervals (8–14 May) present and finite, and the 15 May 96 City South values finite between 28.652314 and 67.77589 MW. These fit the current two-digit no-leading-zero LCD pattern when shown to two decimals. Other stations still retain authentic missing/negative observations. `history_before` returns at least 672 authentic pre-start rows including City South. After the start boundary, no historical City South reference is substituted for failed OCR. The frozen model bundle may require additional history/quality rules in Stage 2.

`replay_session` persists start/end, 10-second default wall interval, status, next sequence and next due time. The clock worker locks the row and atomically writes **30** `simulated_scada` station observations plus the next sequence. It does not call OCR. Pause/resume/stop and a restarted worker read this durable state. The `capture_attempt` records image path/hash, reader, raw text, rejection state and source mapping; `replay_station_observation` has at most one station/session/source interval. The source dataset remains untouched. Repeated values on different source intervals remain distinct; repeated frames in one interval cannot add station power. Missing source observations are stored with `NULL` MW and `missing_source`, never zero.

Creating the same active session configuration again returns its existing ID; a conflicting active session must be stopped first. The camera worker persists `unavailable`, `backpressure` or `unverified_sync` with its last check time. This describes the capture process only and does not prove physical LCD synchronization.

The operator-authenticated capture API requires session and source sequence, timezone-aware capture time, JPEG MIME type and at most 2 MB. Pending OCR jobs are capped at 500; a full queue returns HTTP 429 rather than silently dropping an image. The OCR worker claims persisted attempts, retries processing errors at most three times, and recovers stale `processing` jobs after a restart. An image that crosses a controller interval boundary is tagged `transition_ambiguous`. Physical time verification remains false until a real synchronization method is bench-tested; the software `timing_verified` flag is only accepted for dry runs by an operator or for explicit administrator verification.

GET `/api/replay/active` reports the current session and latest capture. GET `/api/replay/sessions/{id}/intervals/{sequence}` reports the original source time, accepted count, missing reference stations, City South state and latest capture for any published interval, including a late backfill.

## Database migration and backup gate

`backend/alembic/versions/20261120_stage1_replay_acquisition.py` is **prepared but not applied**. Read-only PostgreSQL inspection failed with `OperationalError` both in the sandbox and in an approved unsandboxed attempt; the server/schema state and a usable backup could not be verified. Existing database rows and model replay source tables were not changed. Before applying: confirm database connectivity, inspect `alembic_version` and table conflicts, take and verify a restorable PostgreSQL backup, review the migration against the live schema, then run Alembic in a planned maintenance window. The migration adds only three Stage 1 tables and does not modify old LSTM tables or `model_replay_observation`. The existing source upload script expects `model_replay_observation`, whose live presence remains unverified.

## Windows PowerShell launch, after the database gate

The checked-in `.venv` and `.venv-ml` launchers refer to absent interpreter paths. These commands use the installed Python 3.13 and the existing `.venv-ml` package directory; they install nothing. Use separate PowerShell terminals. Substitute your actual project path if different.

```powershell
$backend = 'C:\Users\bete2\Desktop\Load_Forecast_FYP_v2.0\backend'
$python = 'C:\Users\bete2\AppData\Local\Programs\Python\Python313\python.exe'
Set-Location $backend
$env:PYTHONPATH = "$backend\.venv-ml\Lib\site-packages"
$env:PYTHONDONTWRITEBYTECODE = '1'
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
$frontend = 'C:\Users\bete2\Desktop\Load_Forecast_FYP_v2.0\frontend'
$node = 'C:\Users\bete2\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe'
Set-Location $frontend
& $node .\node_modules\vite\bin\vite.js --host 127.0.0.1 --port 5173
```

Sign in through LUMEN to obtain an operator JWT. Create a session by POSTing `/api/replay/sessions` with `start_timestamp: "2024-05-15T00:00:00"`, `end_timestamp: "2024-05-15T23:45:00"`, `wall_interval_seconds: 10`, `mode: "dry_run"` and the bearer token. POST `/api/replay/sessions/{id}/resume`. Use the returned `replay_session_id` in the separate workers:

```powershell
# In separate terminals with the same $backend, $python and PYTHONPATH setup:
Set-Location $backend
& $python scripts\stage1_worker.py clock --session '<replay_session_id>'
& $python scripts\stage1_worker.py ocr
```

Optional hardware capture worker, **unverified physical mapping**:

```powershell
& $python scripts\stage1_worker.py camera --session '<replay_session_id>' --url 'http://<camera-ip>/capture'
```

The camera worker preserves images but does not assert synchronization. Its captures can be OCR-read for inspection, while City South remains missing until a verified time mapping exists. Do not set `timing_verified=true` for an unsynchronized physical camera. Never reuse the 2019 55.42 MW JPEG as a FY2025 observation; it is an isolated OCR adapter fixture only.

## Verified and outstanding

Isolated temporary SQLite tests check clock independence, ordering, 30-only events, pause/stop/restart, source immutability, delayed OCR, deduplication, equal values, invalid-image rejection, no-camera continuation, and pending-job recovery. The API test checks JWT protection, upload limit and persisted state in a temporary database. The Project A saved 55.42 MW JPEG was decoded by the new adapter. The React production build completed; browser rendering against a live PostgreSQL-backed API was not exercised. No physical camera, LCD synchronization, database migration, live PostgreSQL insertion, or forecast inference was run.

The existing LUMEN `postgres_station_reader.py` still reads the older `demand_reading` table and sums repeated OCR rows. Stage 1's new records are intentionally separate; Stage 2 must connect the new station observation layer to frozen-model quality checks and inference. The existing JWT signing key is a development placeholder, so the service must remain local until authentication configuration is hardened. A real exposure timestamp and device heartbeat also need a firmware/transport contract. The source files and models were not altered.
