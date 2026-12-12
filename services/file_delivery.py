"""
Send files from the NAS filesystem to a Telegram chat (agent tool + slash helpers).
"""

from __future__ import annotations

import logging
from pathlib import Path

import config
from services.file_service import get_file_metadata

logger = logging.getLogger(__name__)


def telegram_max_bytes() -> int:
    return config.TELEGRAM_MAX_FILE_MB * 1024 * 1024


def validate_file_for_telegram(path_str: str, user_id: int | None) -> tuple[Path, str]:
    meta = get_file_metadata(path_str, user_id=user_id)
    size = int(meta["size"])
    if size > telegram_max_bytes():
        mb = size / (1024 * 1024)
        raise ValueError(
            f"File is {mb:.1f} MB; Telegram limit is {config.TELEGRAM_MAX_FILE_MB} MB "
            f"(set TELEGRAM_MAX_FILE_MB ≤ 50 or use /find and download on the NAS)."
        )
    path = Path(meta["path"])
    return path, meta["name"]


async def send_file_document(
    bot,
    chat_id: int,
    path_str: str,
    *,
    user_id: int | None,
    caption: str | None = None,
) -> dict:
    """Upload a local file to Telegram as a document."""
    path, name = validate_file_for_telegram(path_str, user_id)
    with path.open("rb") as fh:
        msg = await bot.send_document(
            chat_id=chat_id,
            document=fh,
            filename=name,
            caption=(caption[:1020] if caption else None),
        )
    logger.info("Sent file to chat_id=%s path=%s size=%s", chat_id, path, path.stat().st_size)
    return {
        "ok": True,
        "path": str(path),
        "name": name,
        "size": path.stat().st_size,
        "telegram_file_id": msg.document.file_id if msg.document else None,
    }