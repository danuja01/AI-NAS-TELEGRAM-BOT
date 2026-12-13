"""
NAS Telegram AI Assistant - Main Entry Point
"""

import asyncio
import logging

from telegram import (
    BotCommand,
    BotCommandScopeAllGroupChats,
    BotCommandScopeDefault,
    MenuButtonCommands,
    Update,
)
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)

import config
from utils.logger import setup_logging
from database.models import init_database
from monitoring.health_checker import start_health_monitoring
from utils.startup_auto_index import run_auto_index_on_startup

# Import command handlers
from commands import (
    basic,
    monitoring,
    docker_cmds,
    docker_storage_cmds,
    filesystem,
    ai_cmds,
    service,
    operations,
    monitor_cmds,
    security_cmds,
)
from commands import text_followup
from commands import root_cmds
from commands import shell_nav
from commands import root_shell

# Setup logging
setup_logging()
logger = logging.getLogger(__name__)


async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle errors in the bot."""
    logger.error(f"Exception while handling an update: {context.error}", exc_info=context.error)
    
    try:
        if update and update.effective_message:
            await update.effective_message.reply_text(
                "❌ An error occurred while processing your request. "
                "Please try again or contact the administrator."
            )
    except Exception as e:
        logger.error(f"Failed to send error message: {e}")


# Commands shown in Telegram's "/" menu (keep in sync with CommandHandler registrations)
TELEGRAM_BOT_COMMANDS = [
    BotCommand("start", "Welcome and overview"),
    BotCommand("help", "List all commands"),
    BotCommand("status", "System overview"),
    BotCommand("cpu", "CPU usage"),
    BotCommand("ram", "Memory usage"),
    BotCommand("disk", "Disk partitions"),
    BotCommand("temps", "Temperature sensors"),
    BotCommand("network", "Network interfaces & traffic"),
    BotCommand("netpublic", "Public IP & default route"),
    BotCommand("netping", "Ping a host (ICMP)"),
    BotCommand("uptime", "System uptime"),
    BotCommand("health", "Health score"),
    BotCommand("smart", "Drive SMART"),
    BotCommand("drives", "Same as SMART"),
    BotCommand("hdddetail", "HDD SMART + spin history"),
    BotCommand("monitors", "List uptime monitors"),
    BotCommand("monitor_add", "Add HTTP/TCP/ping monitor"),
    BotCommand("alerts", "Unacknowledged alerts"),
    BotCommand("crowdsec", "CrowdSec bans & alerts"),
    BotCommand("security", "AI security incident summary"),
    BotCommand("orchestrator", "Resource orchestrator status"),
    BotCommand("mitigate_now", "Free RAM/CPU (admin)"),
    BotCommand("restore_now", "Restore paused/stopped (admin)"),
    BotCommand("monitor_report", "Weekly uptime report"),
    BotCommand("monitor_stats", "MTBF/MTTR and latency graph"),
    BotCommand("monitor_groups", "List monitor groups"),
    BotCommand("monitor_dashboard", "Uptime web dashboard (Tailscale)"),
    BotCommand("docker", "Docker dashboard"),
    BotCommand("containers", "Container list (compact)"),
    BotCommand("dscan", "Docker storage scan"),
    BotCommand("dclean", "Safe Docker cleanup"),
    BotCommand("dprune", "Quick Docker prune"),
    BotCommand("dimages", "Docker images"),
    BotCommand("dbigfiles", "Largest files"),
    BotCommand("dlogs", "Huge log files"),
    BotCommand("dhealth", "NAS + Docker health"),
    BotCommand("daggressive", "Aggressive cleanup"),
    BotCommand("dstart", "Start a container"),
    BotCommand("drestart", "Restart a container"),
    BotCommand("dstop", "Stop a container"),
    BotCommand("dtail", "Container log tail"),
    BotCommand("files", "Browse files"),
    BotCommand("find", "Find files"),
    BotCommand("getfile", "Send a file to this chat"),
    BotCommand("ls", "List folder (shell)"),
    BotCommand("cd", "Change folder / list"),
    BotCommand("pwd", "Show current folder"),
    BotCommand("back", "Parent folder (cd ..)"),
    BotCommand("sh", "Host shell (needs rootlogin)"),
    BotCommand("ssh", "Same as /sh"),
    BotCommand("sh_exit", "Leave shell mode"),
    BotCommand("tree", "Directory tree"),
    BotCommand("storage", "Disk usage paths"),
    BotCommand("rootlogin", "Elevated NAS file access"),
    BotCommand("rootlogout", "End elevated file session"),
    BotCommand("rootstatus", "Root file session status"),
    BotCommand("services", "System services"),
    BotCommand("restart_service", "Restart service"),
    BotCommand("reboot", "Reboot (confirm)"),
    BotCommand("shutdown", "Shutdown (confirm)"),
    BotCommand("smtptest", "Test SMTP email alerts"),
    BotCommand("ask", "Ask documents (RAG)"),
    BotCommand("chat", "Chat with AI"),
    BotCommand("summarize", "Summarize docs"),
    BotCommand("explain", "Explain a term"),
    BotCommand("analyze", "Analyze text"),
    BotCommand("think", "Deep reasoning"),
    BotCommand("websearch", "Web search"),
    BotCommand("index", "Re-index documents"),
    BotCommand("clear", "Clear history"),
    BotCommand("cancel", "Cancel pending AI input"),
    BotCommand("updates", "Check APT/OMV updates"),
    BotCommand("omv_updates", "Updates + OMV note"),
    BotCommand("upgrade", "Run omv-upgrade (confirm)"),
]


async def post_init(application: Application):
    """Initialize bot after startup."""
    logger.info("Initializing database...")
    await init_database()

    try:
        # '/' autocomplete and command list: https://core.telegram.org/bots/features#commands
        # Register default scope (private chats + chats without a narrower scope)
        await application.bot.set_my_commands(
            TELEGRAM_BOT_COMMANDS,
            scope=BotCommandScopeDefault(),
        )
        await application.bot.set_my_commands(
            TELEGRAM_BOT_COMMANDS,
            scope=BotCommandScopeAllGroupChats(),
        )
        # Blue "menu" next to the input: show the same command list (overrides e.g. web app default).
        await application.bot.set_chat_menu_button(menu_button=MenuButtonCommands())

        cmds = await application.bot.get_my_commands(scope=BotCommandScopeDefault())
        logger.info(
            "Bot command menu ready: default scope has %s commands (Telegram returned %s).",
            len(TELEGRAM_BOT_COMMANDS),
            len(cmds),
        )
    except Exception:
        logger.exception(
            "Registering commands or menu button failed — type '/' may show no suggestions. "
            "Fallback: BotFather → /mybots → your bot → Edit Bot → Edit Commands."
        )
    
    logger.info("Starting health monitoring, metrics, digests, cron hook…")
    await start_health_monitoring(application.bot)

    from monitoring.uptime.reboot_watch import check_reboot_on_startup

    asyncio.create_task(check_reboot_on_startup(application.bot))

    if config.AUTO_INDEX_ON_START:
        asyncio.create_task(run_auto_index_on_startup(application))
        logger.info("Scheduled post-start auto-index (AUTO_INDEX_ON_START=1)")

    logger.info("Bot initialized successfully!")


def main():
    """Start the bot."""
    logger.info("Starting NAS Telegram AI Assistant...")
    
    builder = Application.builder().token(config.TELEGRAM_TOKEN)
    if config.TELEGRAM_BOT_API_BASE_URL:
        file_url = config.TELEGRAM_BOT_API_FILE_URL
        if not file_url and config.TELEGRAM_BOT_API_BASE_URL.endswith("/bot"):
            file_url = config.TELEGRAM_BOT_API_BASE_URL[:-4] + "/file/bot"
        builder = builder.base_url(config.TELEGRAM_BOT_API_BASE_URL)
        if file_url:
            builder = builder.base_file_url(file_url)
        logger.info("Using local Telegram Bot API at %s", config.TELEGRAM_BOT_API_BASE_URL)

    application = builder.post_init(post_init).build()
    
    # Register command handlers - Basic
    application.add_handler(CommandHandler("start", basic.start_command))
    application.add_handler(CommandHandler("help", basic.help_command))
    # Uptime alert buttons (group -1 = highest priority)
    from monitoring.uptime.callbacks import handle_uptime_callback

    application.add_handler(
        CallbackQueryHandler(
            handle_uptime_callback,
            pattern=r"^(uackall|uack|usil|ulog|urst|uai):",
        ),
        group=-1,
    )

    application.add_handler(
        CallbackQueryHandler(
            basic.help_category_callback,
            pattern=r"^help:(mon|dock|files|ai|srv)$",
        )
    )
    application.add_handler(CommandHandler("cancel", ai_cmds.cancel_pending_command))

    # Plain-text follow-up for /ask without args, implicit /chat in private, etc.
    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            text_followup.unified_pending_text_handler,
        )
    )
    
    # Register command handlers - Monitoring
    application.add_handler(CommandHandler("status", monitoring.status_command))
    application.add_handler(CommandHandler("cpu", monitoring.cpu_command))
    application.add_handler(CommandHandler("ram", monitoring.ram_command))
    application.add_handler(CommandHandler("disk", monitoring.disk_command))
    application.add_handler(CommandHandler("temps", monitoring.temps_command))
    application.add_handler(CommandHandler("network", monitoring.network_command))
    application.add_handler(CommandHandler("netpublic", monitoring.netpublic_command))
    application.add_handler(CommandHandler("netping", monitoring.netping_command))
    application.add_handler(CommandHandler("uptime", monitoring.uptime_command))
    application.add_handler(CommandHandler("health", monitoring.health_command))
    application.add_handler(CommandHandler("smart", monitoring.smart_command))
    application.add_handler(CommandHandler("drives", monitoring.drives_command))
    application.add_handler(CommandHandler("hdddetail", monitoring.hdddetail_command))
    application.add_handler(CommandHandler("monitors", monitor_cmds.monitors_command))
    application.add_handler(CommandHandler("monitor_add", monitor_cmds.monitor_add_command))
    application.add_handler(CommandHandler("monitor_rm", monitor_cmds.monitor_rm_command))
    application.add_handler(CommandHandler("monitor_pause", monitor_cmds.monitor_pause_command))
    application.add_handler(CommandHandler("monitor_resume", monitor_cmds.monitor_resume_command))
    application.add_handler(CommandHandler("monitor_silence", monitor_cmds.monitor_silence_command))
    application.add_handler(CommandHandler("monitor_dep", monitor_cmds.monitor_dep_command))
    application.add_handler(CommandHandler("monitor_discover", monitor_cmds.monitor_discover_command))
    application.add_handler(CommandHandler("monitor_push", monitor_cmds.monitor_push_command))
    application.add_handler(CommandHandler("monitor_report", monitor_cmds.monitor_report_command))
    application.add_handler(CommandHandler("alerts", monitor_cmds.alerts_command))
    application.add_handler(CommandHandler("alert_ack", monitor_cmds.alert_ack_command))
    application.add_handler(CommandHandler("crowdsec", security_cmds.crowdsec_command))
    application.add_handler(CommandHandler("security", security_cmds.security_command))
    application.add_handler(CommandHandler("monitor_stats", monitor_cmds.monitor_stats_command))
    application.add_handler(CommandHandler("monitor_group_create", monitor_cmds.monitor_group_create_command))
    application.add_handler(CommandHandler("monitor_group_add", monitor_cmds.monitor_group_add_command))
    application.add_handler(CommandHandler("monitor_groups", monitor_cmds.monitor_groups_command))
    application.add_handler(CommandHandler("monitor_tag", monitor_cmds.monitor_tag_command))
    application.add_handler(CommandHandler("monitor_images", monitor_cmds.monitor_images_command))
    application.add_handler(CommandHandler("monitor_dashboard", monitor_cmds.monitor_dashboard_command))
    # Register command handlers - Docker lifecycle
    application.add_handler(CommandHandler("docker", docker_cmds.docker_command))
    application.add_handler(CommandHandler("containers", docker_cmds.containers_command))
    application.add_handler(CommandHandler("restart", docker_cmds.restart_command))
    application.add_handler(CommandHandler("stop", docker_cmds.stop_command))
    application.add_handler(CommandHandler("logs", docker_cmds.logs_command))
    application.add_handler(CommandHandler("dstart", docker_cmds.start_container_command))
    application.add_handler(CommandHandler("drestart", docker_cmds.drestart_command))
    application.add_handler(CommandHandler("dstop", docker_cmds.dstop_command))
    application.add_handler(CommandHandler("dtail", docker_cmds.dtail_command))
    # Docker + storage management
    application.add_handler(CommandHandler("dscan", docker_storage_cmds.dscan_command))
    application.add_handler(CommandHandler("dclean", docker_storage_cmds.dclean_command))
    application.add_handler(CommandHandler("daggressive", docker_storage_cmds.daggressive_command))
    application.add_handler(CommandHandler("dbigfiles", docker_storage_cmds.dbigfiles_command))
    application.add_handler(CommandHandler("dimages", docker_storage_cmds.dimages_command))
    application.add_handler(CommandHandler("dprune", docker_storage_cmds.dprune_command))
    application.add_handler(CommandHandler("dlogs", docker_storage_cmds.dlogs_command))
    application.add_handler(CommandHandler("dhealth", docker_storage_cmds.dhealth_command))
    application.add_handler(
        CallbackQueryHandler(
            docker_storage_cmds.handle_storage_callbacks,
            pattern=r"^(cln|clc|ag1|agc|agf):\d+$|^d(clean|aggressive)_",
        )
    )
    
    # Register command handlers - File System
    application.add_handler(CommandHandler("files", filesystem.files_command))
    application.add_handler(CommandHandler("find", filesystem.find_command))
    application.add_handler(CommandHandler("getfile", filesystem.getfile_command))
    application.add_handler(CommandHandler("ls", shell_nav.ls_command))
    application.add_handler(CommandHandler("cd", shell_nav.cd_command))
    application.add_handler(CommandHandler("pwd", shell_nav.pwd_command))
    application.add_handler(CommandHandler("back", shell_nav.back_command))
    application.add_handler(CommandHandler("sh", root_shell.sh_command))
    application.add_handler(CommandHandler("ssh", root_shell.ssh_command))
    application.add_handler(CommandHandler("sh_exit", root_shell.sh_exit_command))
    application.add_handler(CommandHandler("tree", filesystem.tree_command))
    application.add_handler(CommandHandler("storage", filesystem.storage_command))
    application.add_handler(CommandHandler("rootlogin", root_cmds.rootlogin_command))
    application.add_handler(CommandHandler("rootlogout", root_cmds.rootlogout_command))
    application.add_handler(CommandHandler("rootstatus", root_cmds.rootstatus_command))
    
    # Register command handlers - Service Management
    application.add_handler(CommandHandler("services", service.services_command))
    application.add_handler(CommandHandler("restart_service", service.restart_service_command))
    application.add_handler(CommandHandler("reboot", service.reboot_command))
    application.add_handler(CommandHandler("shutdown", service.shutdown_command))
    application.add_handler(CommandHandler("smtptest", service.smtptest_command))
    
    # Register command handlers - AI
    application.add_handler(CommandHandler("ask", ai_cmds.ask_command))
    application.add_handler(CommandHandler("chat", ai_cmds.chat_command))
    application.add_handler(CommandHandler("summarize", ai_cmds.summarize_command))
    application.add_handler(CommandHandler("explain", ai_cmds.explain_command))
    application.add_handler(CommandHandler("analyze", ai_cmds.analyze_command))
    application.add_handler(CommandHandler("think", ai_cmds.think_command))
    application.add_handler(CommandHandler("websearch", ai_cmds.websearch_command))
    application.add_handler(CommandHandler("index", ai_cmds.index_command))
    application.add_handler(CommandHandler("clear", ai_cmds.clear_command))
    
    # Host / OMV maintenance
    application.add_handler(CommandHandler("updates", operations.updates_command))
    application.add_handler(CommandHandler("omv_updates", operations.omv_updates_command))
    application.add_handler(CommandHandler("upgrade", operations.upgrade_command))

    application.add_handler(
        CallbackQueryHandler(
            operations.handle_operations_callback,
            pattern=rf"^({operations.CB_UPGRADE_CONFIRM}|{operations.CB_UPGRADE_CANCEL}):\\d+$|^upgrade_omv_(confirm|cancel)$",
        )
    )

    # Register callback query handler for confirmations
    application.add_handler(CallbackQueryHandler(service.handle_confirmation))
    
    # Register error handler
    application.add_error_handler(error_handler)
    
    # Start the bot
    logger.info("Bot is running...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
