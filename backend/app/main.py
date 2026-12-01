import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool
from app.api import forecast_input
from app.api import demand_readings
from app.api import demand_data
from app.api import forecast
from app.api.routes import system_forecast
from app.api.routes import historical_replay
from app.api.routes import substations
from app.api.routes import forecast_evaluation
from app.api.routes import auth
from app.api.routes.ocr import router as ocr_router
from app.api.routes.replay_acquisition import replay_reader, router as replay_acquisition_router
from app.api.routes.image_acquisitions import build_router as build_image_acquisitions_router
from app.api.routes.device_display import router as device_display_router

from app.api.routes.historical_forecast import router as historical_forecast_router, worker as forecast_worker
from app.api.routes.forecast_comparison import router as forecast_comparison_router


@asynccontextmanager
async def lifespan(_app):
    try:
        yield
    finally:
        await run_in_threadpool(forecast_worker.close)


app = FastAPI(
    lifespan=lifespan,
    title="Load Forecast FYP API",
    version="2.0.0"
)


@app.middleware("http")
async def demo_read_only(request: Request, call_next):
    if (os.getenv("LUMEN_DEMO_MODE") == "true"
            and request.method not in {"GET", "HEAD", "OPTIONS"}
            and request.url.path not in {"/auth/login", "/auth/demo-session", "/auth/forecast-presentation-session"}):
        return JSONResponse(status_code=403, content={"detail": "Local demo mode is read only"})
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://[::1]:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(demand_readings.router)
app.include_router(demand_data.router)
app.include_router(forecast.router)
app.include_router(system_forecast.router)
app.include_router(
    forecast_input.router
)
app.include_router(historical_replay.router)
app.include_router(substations.router)
app.include_router(forecast_evaluation.router)
app.include_router(auth.router)
app.include_router(ocr_router)
app.include_router(replay_acquisition_router)
app.include_router(build_image_acquisitions_router(replay_reader))
app.include_router(device_display_router)
app.include_router(historical_forecast_router)
app.include_router(forecast_comparison_router)

@app.get("/")
def home():
    return {
        "message": "Welcome to Load Forecast FYP API",
        "status": "Backend is running successfully"
    }
