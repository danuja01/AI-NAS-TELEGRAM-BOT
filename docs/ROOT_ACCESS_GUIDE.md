# Root file access (chat agent)

This bot can behave like a coding assistant for your NAS files: in a **private chat**, send normal messages and ask for documents by name or path. The AI uses **`nas_file_search`**, **`nas_file_list`**, **`nas_file_preview`**, and **`nas_file_send`** to deliver files into Telegram.

## Normal vs elevated access

| Mode | Paths |
|------|--------|
| Default | `ALLOWED_PATHS` only |
| After `/rootlogin` | Also `ROOT_ACCESS_PATHS` (or auto-merged disk root, document path, and storage scan paths) |

Elevated access is **read-only through the file tools** — it does not open arbitrary shell on the host.

## Setup

1. Set in `.env`:

   ```bash
   ROOT_PASSWORD=your_long_random_secret
   AGENT_FILE_TOOLS=true
   ```

2. Restart the bot container.

3. In Telegram (private chat):

   - `/rootlogin` → send password as the **next message** (not on the same line as the command).
   - Ask: “Send me `backup.zip` from media” or “Give me `/srv/.../config.yml`”.
   - `/rootlogout` when finished.

## Limits

- Telegram document uploads are capped at **50 MB** (`TELEGRAM_MAX_FILE_MB`, default 45).
- Sessions expire after **`ROOT_SESSION_MINUTES`** (default 60).
- Failed logins are rate-limited per user.

## Security notes

- Keep `ALLOWED_USER_IDS` tight.
- Use a strong `ROOT_PASSWORD`; never paste it in a group chat.
- Mount only the NAS paths the bot should see in Docker (`ALLOWED_PATHS` / volumes).