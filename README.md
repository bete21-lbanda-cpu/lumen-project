# LUMEN · Electricity demand forecasting and image acquisition

LUMEN is a final-year research prototype. The public report demo uses the same React source as integrated mode.

## Run the report demo

Use Node.js 22.13 or later. From the repository root:

```sh
npm --prefix frontend ci
npm --prefix frontend run dev
```

Open the URL printed by Vite. The report demo uses archived Stage 4 forecasts and quality-screened Ausgrid actuals for a single archived issue time, plus three verified simulated-LCD camera captures with saved OCR outputs. Live preview, new model inference and hardware control require the integrated system.

## Source layout

- frontend — one React frontend with a local archival adapter and an integrated API mode.
- backend — FastAPI, PostgreSQL models, migrations, and worker code.
- ESP32CAM and ESP32S3_LCD — deployed camera and LCD/LED sketches, plus the independent LCD and synchronized evaluation variants.
- stage2e and ocr_experiment/stage2c_sync_test — receiver and recognition code.
- forecast-integration and stage4b_worker.py — Stage 4 inference source. Stage 3 adapters remain for the existing legacy forecast variant.
- root PowerShell scripts — Windows launcher and health checks.

Integrated operation requires deployment dependencies, the PostgreSQL database, frozen research data and trained artifacts, private firmware configuration and local hardware. The launcher uses the original two-workspace deployment paths. Follow docs for that deployment layout. Use a private LUMEN_JWT_SECRET and set VITE_API_BASE_URL for integrated mode. Development checkpoints, duplicate dashboards, private configuration files, production database dumps, model binaries and raw evidence galleries are excluded.

The included GitHub Pages workflow deploys the archival demo.

## Supplementary forecasting research

The [research archive](forecasting-research/README.md) includes the ten-model development, validation and reserved FY2025 evaluation workflows, trained artifacts, comparison studies and reproduction notes. Download the [all-model metrics CSV](forecasting-research/FY2025_Forecasting_Evaluation_All_Models.csv) for the report. The operational dashboard continues to use the separate forecast-integration directory.
