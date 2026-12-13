"""
Time-limited elevated file access after /rootlogin (ROOT_PASSWORD in .env).
"""

from __future__ import annotations

import logging
import secrets
import time
from collections import defaultdict, deque
from typing import Deque, Dict, List, Optional

import config

logger = logging.getLogger(__name__)

# user_id -> monotonic expiry timestamp
_active_sessions: Dict[int, float] = {}

# Brute-force guard: failed attempts per user
_failed_attempts: Dict[int, Deque[float]] = defaultdict(lambda: deque(maxlen=20))
_MAX_FAILED_ATTEMPTS = 5
_FAILED_WINDOW_SEC = 900


def _session_ttl_sec() -> float:
    return max(5, config.ROOT_SESSION_MINUTES) * 60.0


def root_password_configured() -> bool:
    return bool(config.ROOT_PASSWORD)


def is_root_session_active(user_id: int) -> bool:
    expiry = _active_sessions.get(user_id)
    if expiry is None:
        return False
    if time.monotonic() >= expiry:
        _active_sessions.pop(user_id, None)
        return False
    return True


def start_root_session(user_id: int) -> None:
    _active_sessions[user_id] = time.monotonic() + _session_ttl_sec()
    logger.warning("Root file session started for user_id=%s (ttl_min=%s)", user_id, config.ROOT_SESSION_MINUTES)


def end_root_session(user_id: int) -> bool:
    had = user_id in _active_sessions
    _active_sessions.pop(user_id, None)
    if had:
        logger.warning("Root file session ended for user_id=%s", user_id)
    return had


def root_session_remaining_minutes(user_id: int) -> Optional[int]:
    if not is_root_session_active(user_id):
        return None
    expiry = _active_sessions[user_id]
    left = max(0, int((expiry - time.monotonic()) / 60))
    return left


def _too_many_failures(user_id: int) -> bool:
    now = time.monotonic()
    q = _failed_attempts[user_id]
    while q and (now - q[0]) > _FAILED_WINDOW_SEC:
        q.popleft()
    return len(q) >= _MAX_FAILED_ATTEMPTS


def record_failed_login(user_id: int) -> None:
    _failed_attempts[user_id].append(time.monotonic())


def verify_root_password(password: str, user_id: int) -> tuple[bool, str]:
    if not root_password_configured():
        return False, "ROOT_PASSWORD is not configured on the server."
    if _too_many_failures(user_id):
        return False, "Too many failed attempts. Wait ~15 minutes and try again."
    expected = config.ROOT_PASSWORD
    if not secrets.compare_digest((password or "").encode("utf-8"), expected.encode("utf-8")):
        record_failed_login(user_id)
        return False, "Incorrect password."
    _failed_attempts.pop(user_id, None)
    start_root_session(user_id)
    return True, "ok"


def file_access_needs_root_login(user_id: Optional[int]) -> bool:
    if user_id is None:
        return False
    return (
        config.FILE_ACCESS_REQUIRES_ROOT_LOGIN
        and root_password_configured()
        and not is_root_session_active(user_id)
    )


def get_allowed_paths_for_user(user_id: Optional[int]) -> List[str]:
    """Paths visible to file commands and agent file tools for this user."""
    if user_id is not None and is_root_session_active(user_id):
        return config.root_access_paths_effective()
    if file_access_needs_root_login(user_id):
        paths: List[str] = []
        if config.DOCUMENT_PATH and config.path_within_file_access_root(config.DOCUMENT_PATH):
            paths.append(config.DOCUMENT_PATH)
        return paths
    return list(config.ALLOWED_PATHS)