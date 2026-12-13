"""
Elevated filesystem access: /rootlogin and /rootlogout (ROOT_PASSWORD in .env).
Unlocks broader NAS paths for file browse, /find, and agent file tools while the session lasts.
"""

from __future__ import annotations

import logging

import config
from telegram import Update
from telegram.ext import ContextTypes

from utils.followup_state import (
    FOLLOWUP_ROOT_PASSWORD,
    clear_all_followup,
    set_cmd_pending_exclusive,
)
from utils.root_shell_mode import disable_shell_mode
from utils.root_session import (
    end_root_session,
    is_root_session_active,
    root_password_configured,
    root_session_remaining_minutes,
    verify_root_password,
)
from utils.security import require_auth, rate_limit
from utils.telegram_reply import delete_message_safe

logger = logging.getLogger(__name__)


@require_auth
@rate_limit
async def rootlogin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not root_password_configured():
        await update.message.reply_text(
            "⚠️ Root file access is not configured **inside the running bot**.\n\n"
            "Add `ROOT_PASSWORD=...` to the host `.env` next to `docker-compose.yml`, "
            "ensure `docker-compose.yml` passes `ROOT_PASSWORD` into the container "
            "(current repo does), then recreate:\n"
            "`docker compose up -d --force-recreate`\n\n"
            "Check: `docker compose exec nas-bot printenv ROOT_PASSWORD` should print a "
            "non-empty line (password hidden).",
            parse_mode="Markdown",
        )
        return
    if is_root_session_active(user_id):
        left = root_session_remaining_minutes(user_id)
        await update.message.reply_text(
            f"🔓 Root file session already active (~{left} min left).\n"
            "Use `/rootlogout` to end it.",
            parse_mode="Markdown",
        )
        return
    if context.args:
        await update.message.reply_text(
            "Send `/rootlogin` alone, then your password as the **next message** "
            "(do not put the password in the same line as the command).",
            parse_mode="Markdown",
        )
        return
    set_cmd_pending_exclusive(context, FOLLOWUP_ROOT_PASSWORD)
    await update.message.reply_text(
        "🔐 Send your **ROOT password** as your next message, or `/cancel` to abort.\n"
        "_The message will be deleted after checking._",
        parse_mode="Markdown",
    )


async def run_root_password_followup(
    update: Update, context: ContextTypes.DEFAULT_TYPE, user_id: int, password: str
):
    chat_id = update.effective_chat.id
    ok, detail = verify_root_password(password, user_id)
    await delete_message_safe(update.message)
    if not ok:
        await context.bot.send_message(chat_id, f"❌ {detail}")
        return
    left = root_session_remaining_minutes(user_id)
    await context.bot.send_message(
        chat_id,
        f"🔓 **Root file session active** (~{left} min).\n\n"
        "You can chat naturally — ask for any file by name or path (e.g. “send me backup.zip”) "
        "or use `/getfile report.pdf`. Run NAS commands with `/sh docker ps` or `/sh` for shell mode.\n"
        f"File access is limited to your NAS data disk (`{config.DISK_ROOT_PATH}`).\n"
        "Use `/rootlogout` when done.",
        parse_mode="Markdown",
    )


@require_auth
@rate_limit
async def rootlogout_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    clear_all_followup(context)
    disable_shell_mode(context)
    if end_root_session(user_id):
        await update.message.reply_text("🔒 Root file session ended. Normal path restrictions apply.")
    else:
        await update.message.reply_text("No active root file session.")


@require_auth
@rate_limit
async def rootstatus_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not root_password_configured():
        await update.message.reply_text("Root file access is not configured (`ROOT_PASSWORD` unset).")
        return
    if is_root_session_active(user_id):
        left = root_session_remaining_minutes(user_id)
        await update.message.reply_text(f"🔓 Root file session active (~{left} min remaining).")
    else:
        await update.message.reply_text("🔒 No root file session — only `ALLOWED_PATHS` apply.")