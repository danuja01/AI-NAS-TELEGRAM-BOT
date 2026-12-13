"""User-facing hints when NAS file access needs /rootlogin."""

from __future__ import annotations

import config


def root_login_required_message() -> str:
    disk = config.DISK_ROOT_PATH or "(data disk)"
    return (
        "🔐 **Full NAS file access needs a root session.**\n\n"
        "1. Send `/rootlogin`\n"
        "2. Send your **ROOT password** as the next message\n"
        "3. Ask again in plain text — e.g. “send me `report.pdf` from media”\n\n"
        f"After login you can browse and request anything under:\n`{disk}`\n\n"
        "Use `/rootlogout` when finished."
    )