"""Exercise Stage 2I auth, upstream failures and disconnect without camera I/O."""
import asyncio
from pathlib import Path
import os
import sys
from unittest.mock import patch

import httpx
from dotenv import load_dotenv
from starlette.requests import ClientDisconnect

backend = Path(__file__).resolve().parents[2] / "Load_Forecast_FYP_v2.0/backend"
sys.path.insert(0, str(backend))
load_dotenv(backend / ".env")
os.environ.update(LUMEN_DEMO_MODE="true", LUMEN_CAMERA_PREVIEW_HOST="192.168.1.178",
                  LUMEN_CAMERA_PREVIEW_KEY="t" * 48, PGOPTIONS="-c default_transaction_read_only=on")
from app.main import app
from app.api.routes import meter_preview as preview


class Frames(httpx.AsyncByteStream):
    closed = False

    async def __aiter__(self):
        yield b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: 4\r\n\r\n\xff\xd8\xff\xd9\r\n"

    async def aclose(self):
        self.closed = True


async def main():
    original_client = httpx.AsyncClient
    frames = Frames()
    reject = False

    def camera(request):
        assert str(request.url) == "http://192.168.1.178:81/stream"
        assert request.headers["X-Preview-Key"] == "t" * 48
        if reject:
            return httpx.Response(302, headers={"Location": "http://127.0.0.1/"})
        return httpx.Response(200, headers={"content-type": preview.MEDIA_TYPE}, stream=frames)

    upstream = httpx.MockTransport(camera)
    with patch.object(preview.httpx, "AsyncClient",
                      side_effect=lambda **kwargs: original_client(transport=upstream, **kwargs)):
        async with original_client(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 50000)),
                                   base_url="http://127.0.0.1:8001") as client:
            route = "/api/image-acquisitions/preview"
            assert (await client.get(route)).status_code == 401
            token = (await client.post("/auth/demo-session")).json()["access_token"]
            client.headers["Authorization"] = f"Bearer {token}"
            response = await client.get(route)
            assert response.headers["content-type"] == preview.MEDIA_TYPE
            assert b"\xff\xd8\xff\xd9" in response.content
            assert frames.closed and not preview._active
            reject = True
            assert (await client.get(route)).status_code == 503 and not preview._active
            reject = False
            assert (await client.get("/api/image-acquisitions/history?limit=1")).status_code == 200
            assert (await client.get("/system-forecasts/latest")).status_code == 200
            frames.closed = False
            opened = await preview.camera_preview()
            assert (await client.get(route)).status_code == 429

            async def send(message):
                if message["type"] == "http.response.body":
                    raise OSError("simulated disconnected client")

            try:
                await opened({"type": "http", "asgi": {"spec_version": "2.4"}}, None, send)
            except ClientDisconnect:
                pass
            assert frames.closed and not preview._active
    print("PASS: auth, multipart relay, redirect rejection, single client, disconnect cleanup, history and forecast")


if __name__ == "__main__":
    asyncio.run(main())
