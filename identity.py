"""Institutional identity checks, applied only after Google token verification."""
import json
import os
import secrets
import threading
import time
from datetime import date, datetime
from functools import partial
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from google.auth import exceptions
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2 import id_token

ROOT = Path(__file__).resolve().parent
CLIENT_ID = json.loads((ROOT / "web/google.json").read_text())["clientId"]
ROSTER = ROOT / "data/enrollment.json"
COOKIE = "sst_session"
SESSION_SECONDS = 3600
HOSTED = os.getenv("VERCEL") == "1"
router = APIRouter()
_sessions = {}
_lock = threading.Lock()


def institutional_email(claims):
    email = claims.get("email")
    if (not claims.get("sub") or claims.get("email_verified") is not True
            or claims.get("hd") != "sst.scaler.com" or not isinstance(email, str)):
        raise HTTPException(403, "A verified SST account is required.")
    local, _, domain = email.lower().partition("@")
    if not local or domain != "sst.scaler.com":
        raise HTTPException(403, "A verified SST account is required.")
    return email.lower()


def require_enrollment(email):
    # Recheck the private roster on every request, including existing sessions.
    try:
        roster = json.loads(os.getenv("SST_ENROLLMENT", "{}") if HOSTED else ROSTER.read_text())
        expiry = date.fromisoformat(roster[email])
    except (FileNotFoundError, KeyError):
        raise HTTPException(403, "No active pilot enrollment for this account.")
    except (OSError, ValueError, TypeError):
        raise HTTPException(503, "Enrollment records unavailable.")
    if expiry < datetime.now(ZoneInfo("Asia/Kolkata")).date():
        raise HTTPException(403, "Pilot enrollment has expired.")


def require_student(request: Request):
    token = request.cookies.get(COOKIE)
    if HOSTED:
        # A different function instance may handle every request.
        return verify_student(token)[0]
    with _lock:
        session = _sessions.get(token)
        if not session or session[1] <= time.time():
            _sessions.pop(token, None)
            raise HTTPException(401, "Sign in to continue.")
    try:
        require_enrollment(session[0])
        return session[0]
    except HTTPException:
        with _lock:
            _sessions.pop(token, None)
        raise


def verify_student(token):
    if not token or token.count(".") != 2 or len(token) > 8192:
        raise HTTPException(401, "Invalid Google credential.")
    try:
        claims = id_token.verify_oauth2_token(
            token, partial(GoogleRequest(), timeout=8), audience=CLIENT_ID)
    except exceptions.TransportError:
        raise HTTPException(503, "Google verification unavailable.")
    except (ValueError, KeyError, exceptions.GoogleAuthError):
        raise HTTPException(401, "Google sign-in failed.")
    email = institutional_email(claims)
    require_enrollment(email)
    now = time.time()
    ttl = min(SESSION_SECONDS, int(claims["exp"] - now))
    if ttl <= 0:
        raise HTTPException(401, "Sign in again.")
    return email, ttl


@router.post("/session")
def login(request: Request, response: Response):
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    email, ttl = verify_student(token if scheme == "Bearer" else None)
    if HOSTED:
        response.set_cookie(COOKIE, token, max_age=ttl, secure=True, httponly=True, samesite="strict")
        return {"authenticated": True}
    now = time.time()
    key = secrets.token_urlsafe(32)
    with _lock:
        for old, (_, end) in list(_sessions.items()):
            if end <= now:
                del _sessions[old]
        _sessions.pop(request.cookies.get(COOKIE), None)
        _sessions[key] = (email, now + ttl)
    response.set_cookie(COOKIE, key, max_age=ttl, httponly=True, samesite="strict")
    return {"authenticated": True}


@router.get("/session", dependencies=[Depends(require_student)])
def status():
    return {"authenticated": True}


@router.delete("/session")
def logout(request: Request, response: Response):
    with _lock:
        _sessions.pop(request.cookies.get(COOKIE), None)
    response.delete_cookie(COOKIE, secure=HOSTED, httponly=True, samesite="strict")
    return {"authenticated": False}
