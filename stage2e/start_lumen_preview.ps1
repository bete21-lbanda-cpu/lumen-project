param([string]$CameraHost = '192.168.1.178')
$ErrorActionPreference = 'Stop'
$backend = Join-Path (Split-Path $PSScriptRoot) '../Load_Forecast_FYP_v2.0/backend'
$header = Join-Path (Split-Path $PSScriptRoot) 'ESP32CAM/meter_camera_push_stream/stream_config.h'
$match = [regex]::Match([IO.File]::ReadAllText($header), '(?m)^\s*#define\s+STREAM_PREVIEW_KEY\s+"([0-9a-f]{48})"')
if (!$match.Success) { throw 'The private camera preview header has no valid key.' }
$env:LUMEN_CAMERA_PREVIEW_HOST = $CameraHost
$env:LUMEN_CAMERA_PREVIEW_KEY = $match.Groups[1].Value
$env:LUMEN_DEMO_MODE = 'true'
$env:LUMEN_IMAGE_EVIDENCE_DIR = Join-Path $PSScriptRoot 'evidence-stage2f'
$python = Join-Path $env:LOCALAPPDATA 'Programs/Python/Python313/python.exe'
$env:PYTHONPATH = Join-Path $backend '.venv-ml/Lib/site-packages'
Push-Location -LiteralPath $backend
try {
    & $python -B -m uvicorn app.main:app --env-file .env --host 127.0.0.1 --port 8001 --no-proxy-headers
    exit $LASTEXITCODE
} finally {
    Pop-Location
    Remove-Item Env:LUMEN_CAMERA_PREVIEW_KEY -ErrorAction SilentlyContinue
}
