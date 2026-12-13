"""Detect when a free-form chat message is likely asking for a NAS file."""

from __future__ import annotations

import re

_FILE_VERBS = re.compile(
    r"(?is)\b("
    r"send|get|give|fetch|download|grab|pull|share|find|locate|show|open|read|preview|"
    r"attach|export|copy|pick up|hand me|need|want|looking for"
    r")\b"
)

_FILE_NOUNS = re.compile(
    r"(?is)\b("
    r"file|files|document|documents|folder|directory|path|pdf|zip|tar|backup|"
    r"config|csv|xlsx|photo|video|iso|log|report|script|readme"
    r")\b"
)

_PATH_HINT = re.compile(
    r"(?is)(/srv/|/media/|/home/|\.[a-z0-9]{1,6}\b|`[^`]+`)"
)


def plain_text_looks_like_file_request(text: str) -> bool:
    t = (text or "").strip()
    if len(t) < 4:
        return False
    if _PATH_HINT.search(t):
        return True
    return bool(_FILE_VERBS.search(t) and _FILE_NOUNS.search(t))