# Fantasy RPG Discord Bot — Starter

This is the first foundation version of a classless, multi-character Discord RPG bot.

## Included
- Multiple characters per Discord account, per server
- Create, list, switch, view, edit description, and delete characters
- Persistent SQLite database
- Separate database tables prepared for attributes, skills, professions, and inventory
- Staff command to set a character's location

## Requirements
- Python 3.10 or newer
- A Discord application and bot
- A private test Discord server

## 1. Create the Discord bot
1. Visit https://discord.com/developers/applications
2. Create an application and open its **Bot** page.
3. Add a bot user.
4. Under **Installation** (or OAuth2 URL Generator), enable the `bot` and `applications.commands` scopes.
5. Give it permission to view channels and send messages.
6. Invite it to a private test server.
7. Copy the bot token. Treat it like a password; never share it.

You do not need the Message Content intent for this slash-command bot.

## 2. Install and configure
Open a terminal in this folder:

```bash
python -m venv .venv
```

Activate it:

Windows PowerShell:
```powershell
.venv\Scripts\Activate.ps1
```

macOS/Linux:
```bash
source .venv/bin/activate
```

Install dependencies:
```bash
pip install -r requirements.txt
```

Copy `.env.example` to `.env`, then fill in:
- `DISCORD_TOKEN`: your bot token
- `TEST_GUILD_ID`: your private test server ID (recommended during development)

To copy a server ID, enable Developer Mode in Discord, right-click the server icon, and choose **Copy Server ID**.

## 3. Run
```bash
python bot.py
```

When it connects, try:
- `/character create`
- `/character list`
- `/character switch`
- `/character profile`
- `/character set-description`
- `/character delete`

The first character you create becomes active automatically.

## Important notes
- Keep `.env` private. Never upload it or paste your token into chat.
- Keep regular backups of `rpg.sqlite3`.
- Test deletion and staff commands in a private server before opening the bot to players.
- Global slash commands can take time to appear. Set `TEST_GUILD_ID` to sync quickly to one test server.
- The initial location command writes to a `location` column. If upgrading an existing database created by an earlier version, add the column with:
  `ALTER TABLE characters ADD COLUMN location TEXT NOT NULL DEFAULT 'Unassigned';`

## Next development stage
Add a proper location table, then gathering locations, resource definitions, tool checks, gathering cooldowns, randomized yields, and inventory transactions.
