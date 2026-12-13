"""
Send files from the NAS filesystem to a Telegram chat (agent tool + slash helpers).
"""

from __future__ import annotations

import logging
import math
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

import config
from services.file_service import get_file_metadata

logger = logging.getLogger(__name__)


def telegram_max_bytes() -> int:
    return config.TELEGRAM_MAX_FILE_MB * 1024 * 1024


def chunk_max_bytes() -> int:
    chunk_mb = min(config.LARGE_FILE_CHUNK_MB, config.TELEGRAM_MAX_FILE_MB)
    return max(1, chunk_mb) * 1024 * 1024


def large_file_max_bytes() -> int:
    return config.LARGE_FILE_MAX_MB * 1024 * 1024


def validate_file_for_telegram(path_str: str, user_id: int | None) -> tuple[Path, str, int]:
    meta = get_file_metadata(path_str, user_id=user_id)
    size = int(meta["size"])
    path = Path(meta["path"])
    return path, meta["name"], size


def _oversize_message(size: int) -> str:
    mb = size / (1024 * 1024)
    return (
        f"File is {mb:.1f} MB; limit is {config.LARGE_FILE_MAX_MB} MB. "
        "Raise LARGE_FILE_MAX_MB or copy the file manually on the NAS."
    )


async def _send_single_document(
    bot,
    chat_id: int,
    path: Path,
    name: str,
    *,
    caption: Optional[str] = None,
) -> Any:
    with path.open("rb") as fh:
        return await bot.send_document(
            chat_id=chat_id,
            document=fh,
            filename=name,
            caption=(caption[:1020] if caption else None),
        )


async def _send_chunked(
    bot,
    chat_id: int,
    path: Path,
    name: str,
    size: int,
) -> List[Any]:
    chunk = chunk_max_bytes()
    parts = max(1, math.ceil(size / chunk))
    messages = []
    tmpdir = Path(tempfile.mkdtemp(prefix="nas-tg-chunk-"))
    try:
        with path.open("rb") as src:
            for idx in range(parts):
                part_name = f"{name}.part{idx + 1:03d}-of-{parts:03d}"
                part_path = tmpdir / part_name
                data = src.read(chunk)
                if not data:
                    break
                part_path.write_bytes(data)
                cap = (
                    f"Part {idx + 1}/{parts} of `{name}`. "
                    f"Reassemble on your PC:\n"
                    f"`cat {name}.part*-of-{parts:03d} > {name}`"
                )
                msg = await _send_single_document(
                    bot, chat_id, part_path, part_name, caption=cap
                )
                messages.append(msg)
        return messages
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


async def _send_download_link(
    bot,
    chat_id: int,
    path_str: str,
    name: str,
    size: int,
    user_id: int,
) -> dict:
    from services.file_download_tokens import issue_download_token, public_download_url

    if not config.FILE_DOWNLOAD_HTTP_ENABLED or not config.FILE_DOWNLOAD_SECRET:
        raise ValueError(
            "File is too large for a single Telegram upload. Enable LARGE_FILE_CHUNK_ENABLED "
            "or set FILE_DOWNLOAD_SECRET (or CRON_NOTIFY_SECRET) for HTTP download links."
        )
    token = issue_download_token(user_id, path_str)
    url = public_download_url(token)
    mb = size / (1024 * 1024)
    ttl_h = config.FILE_DOWNLOAD_TTL_SEC // 3600
    text = (
        f"📦 **`{name}`** ({mb:.1f} MB) is too large for one Telegram upload.\n\n"
        f"Download link (expires in ~{ttl_h}h, Tailscale/LAN):\n{url}\n\n"
        "_Open on a device that can reach your NAS._"
    )
    await bot.send_message(chat_id, text, parse_mode="Markdown")
    return {
        "ok": True,
        "mode": "download_link",
        "path": path_str,
        "name": name,
        "size": size,
        "url": url,
    }


async def send_file_document(
    bot,
    chat_id: int,
    path_str: str,
    *,
    user_id: int | None,
    caption: str | None = None,
) -> dict:
    """
    Upload a file to Telegram, or use chunked parts / HTTP link when larger than the API allows.
    """
    if user_id is None:
        raise ValueError("user_id is required for file delivery")
    path, name, size = validate_file_for_telegram(path_str, user_id)

    if size > large_file_max_bytes():
        raise ValueError(_oversize_message(size))

    if size <= telegram_max_bytes():
        msg = await _send_single_document(bot, chat_id, path, name, caption=caption)
        logger.info("Sent file to chat_id=%s path=%s size=%s", chat_id, path, size)
        return {
            "ok": True,
            "mode": "single",
            "path": str(path),
            "name": name,
            "size": size,
            "telegram_file_id": msg.document.file_id if msg.document else None,
        }

    prefer_link = size >= config.LARGE_FILE_PREFER_LINK_ABOVE_MB * 1024 * 1024
    if prefer_link and config.FILE_DOWNLOAD_HTTP_ENABLED and config.FILE_DOWNLOAD_SECRET:
        return await _send_download_link(bot, chat_id, str(path), name, size, user_id)

    if config.LARGE_FILE_CHUNK_ENABLED:
        msgs = await _send_chunked(bot, chat_id, path, name, size)
        logger.info(
            "Sent chunked file chat_id=%s path=%s size=%s parts=%s",
            chat_id,
            path,
            size,
            len(msgs),
        )
        return {
            "ok": True,
            "mode": "chunked",
            "path": str(path),
            "name": name,
            "size": size,
            "parts": len(msgs),
        }

    if config.FILE_DOWNLOAD_HTTP_ENABLED and config.FILE_DOWNLOAD_SECRET:
        return await _send_download_link(bot, chat_id, str(path), name, size, user_id)

    mb = size / (1024 * 1024)
    raise ValueError(
        f"File is {mb:.1f} MB; Telegram single-upload limit is {config.TELEGRAM_MAX_FILE_MB} MB. "
        "Enable LARGE_FILE_CHUNK_ENABLED or FILE_DOWNLOAD_HTTP_ENABLED."
    )