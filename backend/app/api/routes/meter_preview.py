"""Bounded authenticated relay for the configured City South camera."""
import asyncio
from ipaddress import IPv4Address, IPv4Network
import os
import re

from anyio import CancelScope
from fastapi import HTTPException
from starlette.responses import StreamingResponse
import httpx


LAN_NETWORKS = tuple(IPv4Network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
MEDIA_TYPE = "multipart/x-mixed-replace; boundary=frame"
MAX_BYTES = 16 * 1024 * 1024
MAX_SECONDS = 120
_active = False


class PreviewResponse(StreamingResponse):
    def __init__(self, client, upstream):
        self.client = client
        self.upstream = upstream
        super().__init__(self.relay(), media_type=MEDIA_TYPE,
                         headers={"Cache-Control": "private, no-store",
                                  "X-Content-Type-Options": "nosniff"})

    async def relay(self):
        sent = 0
        try:
            async for chunk in self.upstream.aiter_raw():
                sent += len(chunk)
                if sent > MAX_BYTES:
                    return
                yield chunk
        except httpx.HTTPError:
            return

    async def __call__(self, scope, receive, send):
        global _active
        try:
            async with asyncio.timeout(MAX_SECONDS):
                await super().__call__(scope, receive, send)
        except TimeoutError:
            # Complete an already-started response where the client is still listening.
            try:
                await asyncio.wait_for(send({"type": "http.response.body", "body": b"", "more_body": False}), 1)
            except (OSError, TimeoutError):
                pass
        finally:
            try:
                with CancelScope(shield=True):
                    try:
                        await self.upstream.aclose()
                    finally:
                        await self.client.aclose()
            finally:
                _active = False


async def camera_preview():
    global _active
    key = os.getenv("LUMEN_CAMERA_PREVIEW_KEY", "")
    try:
        host = IPv4Address(os.getenv("LUMEN_CAMERA_PREVIEW_HOST", ""))
        configured = any(host in block for block in LAN_NETWORKS) and re.fullmatch(r"[!-~]{32,64}", key)
    except ValueError:
        configured = False
    if not configured:
        raise HTTPException(503, "Camera preview is not configured")
    if _active:
        raise HTTPException(429, "Camera preview is already in use")
    _active = True
    client = None
    handed_off = False
    try:
        client = httpx.AsyncClient(timeout=httpx.Timeout(6.0, connect=2.0),
                                   follow_redirects=False, trust_env=False)
        request = client.build_request("GET", f"http://{host}:81/stream", headers={"X-Preview-Key": key})
        upstream = await client.send(request, stream=True)
        if upstream.status_code != 200 or upstream.headers.get("content-type", "") != MEDIA_TYPE:
            raise HTTPException(503, "Camera preview unavailable")
        response = PreviewResponse(client, upstream)
        handed_off = True
        return response
    except httpx.HTTPError:
        raise HTTPException(503, "Camera preview unavailable") from None
    finally:
        if not handed_off:
            try:
                if client is not None:
                    with CancelScope(shield=True):
                        await client.aclose()
            finally:
                _active = False
