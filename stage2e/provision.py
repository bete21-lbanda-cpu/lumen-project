"""Provision the ignored camera header locally, once, using the verified LAN settings."""
import ipaddress
import re
import secrets
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CAMERA = ROOT / "ESP32CAM/meter_camera_push"


def literal(source, name):
    match = re.search(r'^#define\s+' + name + r'\s+("(?:\\.|[^"\\])*")', source, re.M)
    if not match or match[1] == '""':
        raise ValueError(f"Missing private setting {name}")
    return match[1]


def provision():
    settings = (ROOT / "ESP32S3_LCD/meter_display_http_client/http_client_config.h").read_text()
    host = urlsplit(literal(settings, "LUMEN_BASE_URL")[1:-1]).hostname
    address = ipaddress.IPv4Address(host)
    if not address.is_private or address.is_loopback:
        raise ValueError("Expected a private LAN address in the evaluation config")
    template = (CAMERA / "camera_config.example.h").read_text()
    for name, value in {"CAMERA_SSID": literal(settings, "WIFI_SSID"),
                        "CAMERA_PASSWORD": literal(settings, "WIFI_PASSWORD"),
                        "CAMERA_KEY": '"' + secrets.token_hex(32) + '"',
                        "UPLOAD_URL": f'"http://{address}:8002/api/acquisition/image"'}.items():
        template = template.replace(f'#define {name} ""', f'#define {name} {value}')
    with (CAMERA / "camera_config.h").open("x", encoding="utf-8") as out:
        out.write(template)


if __name__ == "__main__":
    provision()
