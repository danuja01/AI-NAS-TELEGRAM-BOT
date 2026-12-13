"""
Run host shell commands after /rootlogin: /sh, /ssh, shell mode, and agent tool backend.
"""

from __future__ import annotations

import asyncio
import logging

from telegram import Update
from telegram.ext import ContextTypes

import config
from database.memory import save_command
from services.host_runner import format_host_result_html, run_shell_command
from utils.formatters import format_error
from utils.root_session import is_root_session_active, root_password_configured
from utils.root_shell_mode import disable_shell_mode, enable_shell_mode, shell_mode_active
from utils.security import require_auth, rate_limit
from utils.security import redact_command_for_storage

logger = logging.getLogger(__name__)


def _shell_unavailable_message() -> str:
    return (
        "Host shell is disabled.\n\n"
        "Set `ROOT_SHELL_ENABLED=true`, configure `ROOT_PASSWORD`, use `/rootlogin`, "
        "and set `HOST_EXEC_MODE=nsenter` or `ssh` with `HOST_SSH` so commands run on the NAS."
    )


def require_root_shell_session(user_id: int) -> tuple[bool, str]:
    if not config.ROOT_SHELL_ENABLED:
        return False, "ROOT_SHELL_ENABLED is false"
    if not root_password_configured():
        return False, "ROOT_PASSWORD is not configured"
    if not is_root_session_active(user_id):
        return False, "Active /rootlogin session required"
    if (config.HOST_EXEC_MODE or "none").lower() == "none":
        return False, "HOST_EXEC_MODE=none (enable nsenter or ssh on the bot container)"
    return True, "ok"


async def execute_root_shell(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    user_id: int,
    command: str,
    *,
    label: str = "/sh",
):
    cmd = (command or "").strip()
    if not cmd:
        await update.message.reply_text(format_error("Empty command."))
        return

    ok, detail = require_root_shell_session(user_id)
    if not ok:
        await update.message.reply_text(format_error(detail))
        return

    status = await update.message.reply_text(f"⏳ Running… `{cmd[:80]}`", parse_mode="Markdown")
    result = await asyncio.to_thread(run_shell_command, cmd)
    html = format_host_result_html(f"{label} {cmd[:200]}", result)
    try:
        await status.edit_text(html, parse_mode="HTML")
    except Exception:
        await update.message.reply_text(html, parse_mode="HTML")
        try:
            await status.delete()
        except Exception:
            pass

    logger.warning("root_shell user_id=%s cmd_len=%s exit=%s", user_id, len(cmd), result.exit_code)
    await save_command(user_id, redact_command_for_storage(f"{label} {cmd[:120]}"), f"exit {result.exit_code}")


@require_auth
@rate_limit
async def sh_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not context.args:
        ok, detail = require_root_shell_session(user_id)
        if not ok:
            await update.message.reply_text(
                _shell_unavailable_message() if "ROOT_SHELL" in detail or "HOST_EXEC" in detail
                else format_error(detail),
                parse_mode="Markdown",
            )
            return
        enable_shell_mode(context)
        await update.message.reply_text(
            "🖥 **Shell mode ON** — each message runs as `bash -lc` on the NAS.\n\n"
            "Send `/sh_exit` to stop, or `/rootlogout`.\n"
            "One-shot: `/sh docker ps` or `/ssh uptime`",
            parse_mode="Markdown",
        )
        return
    await execute_root_shell(update, context, user_id, " ".join(context.args), label="/sh")


@require_auth
@rate_limit
async def ssh_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Alias for /sh (runs on NAS via HOST_EXEC_MODE, not interactive SSH)."""
    user_id = update.effective_user.id
    if not context.args:
        await sh_command(update, context)
        return
    await execute_root_shell(update, context, user_id, " ".join(context.args), label="/ssh")


@require_auth
@rate_limit
async def sh_exit_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    disable_shell_mode(context)
    await update.message.reply_text("Shell mode off. Back to normal chat.")


async def maybe_run_shell_mode_text(
    update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int, text: str
) -> bool:
    """If shell mode is on, run text as command and return True."""
    if not shell_mode_active(context, user_id):
        return False
    if text.startswith("/"):
        return False
    from utils.security import enforce_message_rate_limit_reply

    if not await enforce_message_rate_limit_reply(update, user_id):
        return True
    await execute_root_shell(update, context, user_id, text, label="sh>")
    return True