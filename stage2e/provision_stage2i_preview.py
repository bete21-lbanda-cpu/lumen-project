"""Make private local configuration for the separate push+preview sketch."""
from pathlib import Path
import secrets

camera = Path(__file__).resolve().parents[1] / "ESP32CAM"
source = camera / "meter_camera_push/camera_config.h"
target = camera / "meter_camera_push_stream"
private_camera = target / "camera_config.h"
private_preview = target / "stream_config.h"
if not private_camera.exists():
    with private_camera.open("xb") as out:
        out.write(source.read_bytes())
if not private_preview.exists():
    with private_preview.open("x", encoding="ascii") as out:
        out.write(f'#pragma once\n#define STREAM_PREVIEW_KEY "{secrets.token_hex(24)}"\n')
print("Private camera and preview headers are ready.")
