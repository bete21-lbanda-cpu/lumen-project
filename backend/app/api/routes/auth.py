import os
import secrets
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, LoginResponse
from app.core.security import (
    create_access_token,
    verify_password
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)

DEMO_SIGNING_KEY = secrets.token_urlsafe(32)
PRESENTATION_SIGNING_KEY = secrets.token_urlsafe(32)
PRESENTATION_SCOPE = "forecast:historical"
PRESENTATION_SECONDS = 300


def local_demo_request(request: Request) -> bool:
    if os.getenv("LUMEN_DEMO_MODE") != "true":
        return False
    try:
        peer = ip_address(request.client.host)
        bound = ip_address(request.scope["server"][0])
        host = ip_address(request.url.hostname)
        return all(address.is_loopback for address in (peer, bound, host))
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


def presentation_enabled(request: Request) -> bool:
    if os.getenv("LUMEN_PRESENTATION_MODE") != "true" or not local_demo_request(request):
        return False
    if any(header in {"forwarded", "x-real-ip"} or header.startswith("x-forwarded-")
           for header in request.headers):
        return False
    origin = request.headers.get("origin")
    return origin is None or origin in {"http://127.0.0.1:5173", "http://[::1]:5173"}


@router.get("/presentation-status")
def presentation_status(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    return {"enabled": presentation_enabled(request)}


@router.post("/forecast-presentation-session")
def forecast_presentation_session(request: Request, response: Response):
    if os.getenv("LUMEN_PRESENTATION_MODE") != "true":
        raise HTTPException(404, "Forecast presentation access is disabled.")
    if not presentation_enabled(request):
        raise HTTPException(403, "Forecast presentation access requires a direct loopback connection.")
    token = jwt.encode(
        {"sub": "local-presentation", "scope": PRESENTATION_SCOPE,
         "exp": datetime.now(timezone.utc) + timedelta(seconds=PRESENTATION_SECONDS)},
        PRESENTATION_SIGNING_KEY, algorithm="HS256",
    )
    response.headers["Cache-Control"] = "no-store"
    return {"access_token": token, "token_type": "bearer", "expires_in": PRESENTATION_SECONDS}


def is_forecast_presentation_token(request: Request, token: str) -> bool:
    if not presentation_enabled(request):
        return False
    try:
        claims = jwt.decode(token, PRESENTATION_SIGNING_KEY, algorithms=["HS256"],
                            options={"require": ["exp", "sub", "scope"]})
    except jwt.PyJWTError:
        return False
    return claims["sub"] == "local-presentation" and claims["scope"] == PRESENTATION_SCOPE


@router.post("/demo-session")
def demo_session(request: Request):
    if not local_demo_request(request):
        raise HTTPException(status_code=403, detail="Local demo mode is unavailable")
    token = jwt.encode(
        {"sub": "local-demo", "role": "demo_read_only",
         "exp": datetime.now(timezone.utc) + timedelta(minutes=15)},
        DEMO_SIGNING_KEY, algorithm="HS256",
    )
    return {"access_token": token, "token_type": "bearer", "expires_in": 900}


# ============================================================
# LOGIN
# ============================================================

@router.post(
    "/login",
    response_model=LoginResponse
)
def login(
    credentials: LoginRequest,
    db: Session = Depends(get_db)
):

    # --------------------------------------------------------
    # Find user
    # --------------------------------------------------------

    user = db.execute(
        select(User)
        .where(
            User.username == credentials.username
        )
    ).scalar_one_or_none()


    # --------------------------------------------------------
    # Check username
    # --------------------------------------------------------

    if user is None:

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password"
        )


    # --------------------------------------------------------
    # Check account status
    # --------------------------------------------------------

    if not user.is_active:

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is inactive"
        )


    # --------------------------------------------------------
    # Verify password
    # --------------------------------------------------------

    password_valid = verify_password(
        credentials.password,
        user.password_hash
    )


    if not password_valid:

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password"
        )


    # --------------------------------------------------------
    # Create JWT
    # --------------------------------------------------------

    access_token = create_access_token(
        username=user.username,
        role=user.role
    )


    # --------------------------------------------------------
    # Return authentication response
    # --------------------------------------------------------

    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        username=user.username,
        role=user.role
    )
