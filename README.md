# Rez

**The security-first Discord bot.** Rez stops nukes, raids, spam and scam links — and still brings
moderation, tickets, giveaways, an economy, a casino and levels. Every command works as a `/slash`
command or with the `!` prefix.

## Features

| Area | What it does |
| :--- | :--- |
| **Anti-nuke** | Watches the audit log; anyone (even an admin) who mass-deletes channels/roles, mass-bans, spams webhooks, etc. gets their dangerous roles stripped (or kicked/banned). The owner is DMed. Only the server owner can change it. |
| **Anti-raid** | Join-flood detection → raid mode (lock every channel or kick raiders), auto-ends. Optional account-age gate. |
| **AutoMod** | Spam, repeated messages, mass mentions, invites, links (with allow-list), caps, banned words, fake Discord/Steam/Nitro domains. Delete, warn or timeout. |
| **Verification** | Verify button + captcha modal gives the member role. |
| **Moderation** | Numbered cases per server, warn thresholds, timeouts, kick, ban, temp-ban, softban, purge with filters, lock/lockdown, role & nick tools. |
| **Logs** | Deleted/edited messages, joins/leaves, bans, role & permission changes, ticket transcripts, every security action. |
| **Setup** | `/setup` turns on the recommended protection in one step; `/security` gives a 0–100 score and what to fix. |
| **Community** | Button tickets and giveaways (survive restarts), global economy with a working shop, casino (button blackjack), per-server XP. |

## Project layout

```
backend/            Python bot + read-only API
  main.py           entry point
  api.py            Flask API for the dashboard (serves a snapshot the bot refreshes every 20s)
  core/             bot class, SQLite storage, config, helpers, lockdown
  cogs/             features (security/, moderation, settings, tickets, giveaways, economy, casino, levels, ...)
  tools/export_commands.py   regenerates frontend/src/data/commands.json
frontend/           React dashboard (Create React App)
```

## Running locally

**Bot** (Python 3.10+):

```bash
cd backend
python -m venv .venv && .venv/Scripts/activate      # or reuse an existing venv
pip install -r requirements.txt
cp .env.example .env                                # then put your DISCORD_TOKEN in .env
python main.py
```

In the [Discord Developer Portal](https://discord.com/developers/applications) enable the
**Server Members** and **Message Content** intents. Set `DEV_GUILD_ID` in `.env` to see slash commands
in your test server instantly (global sync can take a while).

After inviting Rez, drag its role to the **top** of the role list — anti-nuke can only act on members below it.

**Dashboard:**

```bash
cd frontend
npm install
npm start          # http://localhost:3000, talks to the API on http://localhost:3001/api
```

Set `REACT_APP_API_URL` when the API is hosted somewhere else.

Data is stored in `backend/data/rez.db` (SQLite). An old `backend/bank_data.json` is imported automatically on first start.

After adding or changing commands, run `python backend/tools/export_commands.py` so the website's offline command list stays current.
