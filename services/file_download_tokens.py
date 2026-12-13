"""Signed, time-limited HTTP download tokens for large NAS files."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any, Dict, Tuple

import config
from utils.security import validate_path


def _secret() -> bytes:
    s = config.FILE_DOWNLOAD_SECRET
    if not s:
        return b""
    return s.encode("utf-8")


def issue_download_token(user_id: int, path_str: str) -> str:
    if not config.FILE_DOWNLOAD_SECRET:
        raise RuntimeError("FILE_DOWNLOAD_SECRET is not configured")
    if not validate_path(path_str, user_id=user_id):
        raise PermissionError(f"Access denied for path '{path_str}'")
    payload: Dict[str, Any] = {
        "uid": user_id,
        "path": path_str,
        "exp": int(time.time()) + config.FILE_DOWNLOAD_TTL_SEC,
    }
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    sig = hmac.new(_secret(), raw.encode(), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def verify_download_token(token: str) -> Tuple[int, str]:
    if not token or "." not in token:
        raise ValueError("invalid token")
    raw, sig = token.rsplit(".", 1)
    if not _secret():
        raise ValueError("download tokens disabled")
    expected = hmac.new(_secret(), raw.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig):
        raise ValueError("bad signature")
    pad = "=" * (-len(raw) % 4)
    payload = json.loads(base64.urlsafe_b64decode(raw + pad))
    if int(payload.get("exp", 0)) < time.time():
        raise ValueError("token expired")
    uid = int(payload["uid"])
    path = str(payload["path"])
    if not validate_path(path, user_id=uid):
        raise PermissionError("path no longer allowed")
    return uid, path


def public_download_url(token: str) -> str:
    base = (config.FILE_DOWNLOAD_PUBLIC_BASE_URL or "").rstrip("/")
    if not base:
        host = (config.UPTIME_DASHBOARD_PUBLIC_HOST or "").strip()
        port = config.STATS_HTTP_PORT
        if host:
            base = f"http://{host}:{port}"
        else:
            base = f"http://127.0.0.1:{port}"
    return f"{base}/file/download?token={token}"