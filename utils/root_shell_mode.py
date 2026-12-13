"""Interactive shell mode: plain messages run as host commands while root session is active."""

from __future__ import annotations

from telegram.ext import ContextTypes

from utils.root_session import is_root_session_active

SHELL_MODE_KEY = "root_shell_mode"


def shell_mode_active(context: ContextTypes.DEFAULT_TYPE, user_id: int) -> bool:
    if not is_root_session_active(user_id):
        disable_shell_mode(context)
        return False
    return bool(context.user_data.get(SHELL_MODE_KEY))


def enable_shell_mode(context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data[SHELL_MODE_KEY] = True


def disable_shell_mode(context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop(SHELL_MODE_KEY, None)