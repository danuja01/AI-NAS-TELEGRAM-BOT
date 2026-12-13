# Root file access (chat agent)

This bot can behave like a coding assistant for your NAS files: in a **private chat**, send normal messages and ask for documents by name or path. The AI uses **`nas_file_search`**, **`nas_file_list`**, **`nas_file_preview`**, and **`nas_file_send`** to deliver files into Telegram.

## Single data disk

All file browse, search, and send operations are restricted to **`DISK_ROOT_PATH`** (default):

`/srv/dev-disk-by-uuid-9ac22f70-05c6-442f-993b-0d9ca1ae5988`

With `FILE_ACCESS_ROOT_ONLY=true` (default), paths outside that folder are rejected even if `ALLOWED_PATHS` or `ROOT_ACCESS_PATHS` mention `/home` or other mounts.

| Mode | Paths |
|------|--------|
| Default | `ALLOWED_PATHS` (defaults to the whole data disk) |
| After `/rootlogin` | `ROOT_ACCESS_PATHS` or the same data disk |

`/rootlogin` is only needed if you narrowed `ALLOWED_PATHS` to a subfolder and want the full disk for one session.

Elevated access is **read-only through the file tools** — it does not open arbitrary shell on the host.

## Setup

1. Set in `.env`:

   ```bash
   DISK_ROOT_PATH=/srv/dev-disk-by-uuid-9ac22f70-05c6-442f-993b-0d9ca1ae5988
   ALLOWED_PATHS=/srv/dev-disk-by-uuid-9ac22f70-05c6-442f-993b-0d9ca1ae5988
   FILE_ACCESS_ROOT_ONLY=true
   ROOT_PASSWORD=your_long_random_secret
   AGENT_FILE_TOOLS=true
   ```

2. Mount that host path into the bot container (see `docker-compose.nas-host.yml`).

3. Restart the bot container.

4. In Telegram (private chat):

   - `/rootlogin` → send password as the **next message** (not on the same line as the command).
   - Ask: “Send me `backup.zip` from media” or “Give me `.../config.yml`” under your disk.
   - `/rootlogout` when finished.

## Large files (above 50 MB)

Telegram’s public Bot API allows **50 MB per upload**. This bot can still deliver bigger files from your disk:

| Size | Behavior |
|------|----------|
| ≤ `TELEGRAM_MAX_FILE_MB` (default 48) | One Telegram document |
| 50 MB – 200 MB (default) | Several **chunk** messages (`file.part001-of-N`); reassemble with `cat` |
| ≥ `LARGE_FILE_PREFER_LINK_ABOVE_MB` (default 200) | **Download link** on port `8765` (Tailscale/LAN) |
| ≤ `LARGE_FILE_MAX_MB` (default 2048) | Hard cap for bot delivery |

Set `FILE_DOWNLOAD_PUBLIC_BASE_URL` to your Tailscale IP (e.g. `http://100.x.x.x:8765`) and `FILE_DOWNLOAD_SECRET` or reuse `CRON_NOTIFY_SECRET`.

For **multi‑GB** single uploads, run Telegram’s [Local Bot API server](https://core.telegram.org/bots/api#using-a-local-bot-api-server) and set:

```bash
TELEGRAM_BOT_API_BASE_URL=http://127.0.0.1:8081/bot
TELEGRAM_MAX_FILE_MB=500
```

## Limits

- Single Telegram upload cap: **50 MB** on `api.telegram.org`, higher with local Bot API.
- Sessions expire after **`ROOT_SESSION_MINUTES`** (default 60).
- Failed logins are rate-limited per user.

## Security notes

- Keep `ALLOWED_USER_IDS` tight.
- Use a strong `ROOT_PASSWORD`; never paste it in a group chat.
- Do not mount `/home` or the bot app data unless you intentionally set `FILE_ACCESS_ROOT_ONLY=false`.