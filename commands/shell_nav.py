"""
Shell-like NAS file navigation: /ls, /cd, /pwd, /back
"""

from __future__ import annotations

import logging

from telegram import Update
from telegram.ext import ContextTypes

from database.memory import save_command
from services.file_service import list_directory
from utils.file_access_prompt import root_login_required_message
from utils.formatters import format_error, format_file_list
from utils.root_session import file_access_needs_root_login
from utils.security import require_auth, rate_limit
from utils.shell_cwd import get_cwd, resolve_path_arg, set_cwd

logger = logging.getLogger(__name__)

_NAV_HELP = (
    "**File shell** (after `/rootlogin` if required)\n\n"
    "`/pwd` — current folder\n"
    "`/ls` — list here\n"
    "`/cd media` — enter subfolder\n"
    "`/cd ..` or `/back` — parent folder\n"
    "`/cd` — list current folder (same as `/ls`)\n"
    "`/cd /` — data disk root\n"
    "`/getfile name` — send file from here (name or path)"
)


async def _guard_root(user_id: int, update: Update) -> bool:
    if file_access_needs_root_login(user_id):
        await update.message.reply_text(root_login_required_message(), parse_mode="Markdown")
        return False
    return True


async def _list_and_reply(update: Update, user_id: int, path: str, label: str):
    items = list_directory(path, user_id=user_id, apply_filter=False)
    body = format_file_list(items, path)
    hint = "\n\n_Use `/cd folder` to enter, `/cd ..` to go back, `/getfile file` to download._"
    await update.message.reply_text(f"{label}\n\n{body}{hint}", parse_mode="Markdown")
    await save_command(user_id, label.split()[0] if label.startswith("/") else "/ls", f"{len(items)} items")


@require_auth
@rate_limit
async def pwd_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not await _guard_root(user_id, update):
        return
    cwd = get_cwd(user_id)
    if not cwd:
        await update.message.reply_text("No accessible path configured.")
        return
    await update.message.reply_text(f"📂 `{cwd}`", parse_mode="Markdown")
    await save_command(user_id, "/pwd", cwd)


@require_auth
@rate_limit
async def ls_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not await _guard_root(user_id, update):
        return
    try:
        if context.args:
            path = resolve_path_arg(user_id, " ".join(context.args))
        else:
            path = get_cwd(user_id)
        await _list_and_reply(update, user_id, path, f"📂 **ls** `{path}`")
    except (PermissionError, FileNotFoundError, NotADirectoryError) as e:
        await update.message.reply_text(format_error(str(e)))


@require_auth
@rate_limit
async def cd_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not await _guard_root(user_id, update):
        return
    try:
        if not context.args:
            path = get_cwd(user_id)
            await _list_and_reply(update, user_id, path, f"📂 **cd** (here) `{path}`")
            return
        target_s = " ".join(context.args)
        resolved = resolve_path_arg(user_id, target_s)
        from pathlib import Path

        if Path(resolved).is_dir():
            new = set_cwd(user_id, resolved)
            await _list_and_reply(update, user_id, new, f"📂 **cd** → `{new}`")
        else:
            await update.message.reply_text(format_error(f"Not a directory: `{resolved}`"), parse_mode="Markdown")
    except (PermissionError, FileNotFoundError, NotADirectoryError) as e:
        await update.message.reply_text(format_error(str(e)))


@require_auth
@rate_limit
async def back_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    context.args = [".."]
    await cd_command(update, context)


@require_auth
@rate_limit
async def shell_help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(_NAV_HELP, parse_mode="Markdown")