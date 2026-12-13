"""
Per-user shell-style working directory for /ls, /cd, /pwd (shared with agent tools).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import config
from utils.root_session import get_allowed_paths_for_user
from utils.security import validate_path

logger = logging.getLogger(__name__)

_user_cwd: dict[int, str] = {}


def default_cwd(user_id: int) -> str:
    paths = get_allowed_paths_for_user(user_id)
    if config.DISK_ROOT_PATH and config.path_within_file_access_root(config.DISK_ROOT_PATH):
        root = str(Path(config.DISK_ROOT_PATH).resolve())
        for p in paths:
            try:
                if Path(p).resolve() == Path(root):
                    return root
            except OSError:
                continue
        if validate_path(root, user_id=user_id):
            return root
    if paths:
        return str(Path(paths[0]).resolve())
    if config.DOCUMENT_PATH and validate_path(config.DOCUMENT_PATH, user_id=user_id):
        return str(Path(config.DOCUMENT_PATH).resolve())
    return ""


def get_cwd(user_id: int) -> str:
    cur = _user_cwd.get(user_id)
    if cur and validate_path(cur, user_id=user_id):
        return str(Path(cur).resolve())
    cwd = default_cwd(user_id)
    if cwd:
        _user_cwd[user_id] = cwd
    return cwd


def set_cwd(user_id: int, path_str: str) -> str:
    path = Path(path_str).resolve()
    if not validate_path(str(path), user_id=user_id):
        raise PermissionError(f"Access denied: {path}")
    if not path.is_dir():
        raise NotADirectoryError(f"Not a directory: {path}")
    resolved = str(path)
    _user_cwd[user_id] = resolved
    return resolved


def reset_cwd(user_id: int) -> str:
    _user_cwd.pop(user_id, None)
    return get_cwd(user_id)


def resolve_path_arg(user_id: int, arg: str) -> str:
    """Resolve a cd target (absolute, relative, .., ~, empty)."""
    raw = (arg or "").strip()
    cwd = get_cwd(user_id)

    if not raw or raw == ".":
        return cwd
    if raw in ("~", "home"):
        return default_cwd(user_id)
    if raw == "/":
        if config.DISK_ROOT_PATH:
            candidate = str(Path(config.DISK_ROOT_PATH).resolve())
            if validate_path(candidate, user_id=user_id):
                return candidate
        return cwd

    base = Path(cwd)
    if raw == "..":
        parent = base.parent
        if not validate_path(str(parent), user_id=user_id):
            raise PermissionError("Cannot go above allowed paths")
        return str(parent.resolve())

    target = Path(raw) if raw.startswith("/") else (base / raw)
    resolved = target.resolve()
    if not validate_path(str(resolved), user_id=user_id):
        raise PermissionError(f"Access denied: {resolved}")
    return str(resolved)