"""Minimal Stage 2B hardware-test server.

This entrypoint intentionally mounts only the existing bounded device router;
it does not import database, forecasting, OCR, replay or ML modules.
"""
from fastapi import FastAPI
from app.api.routes.device_display import router as device_display_router

app = FastAPI(title="LUMEN Stage 2B Device Test API", version="1.0")
app.include_router(device_display_router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "stage2b-device-test"}
