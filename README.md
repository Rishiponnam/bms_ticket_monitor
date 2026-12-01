# BookMyShow Ticket Monitor (Prasads Multiplex - HDR by Barco)

Checks BookMyShow for **Avengers: Doomsday (HDR by Barco)** at **Prasads Multiplex, Hyderabad (Dec 17, 2026)** and sends a Telegram alert the moment tickets appear.

## 1. Create your Telegram Bot (2 minutes)

1. Open Telegram and search for **@BotFather** (the verified official bot).
2. Send `/newbot`, choose a display name (e.g., `BMS Ticket Alert`), and a username ending in `bot` (e.g., `prasads_hdr_alert_bot`).
3. Copy the **HTTP API token** BotFather gives you.
4. Click the `t.me/<your_bot_username>` link from BotFather and send `/start` or `hi` to your new bot.
5. Open this URL in your browser (replace `<YOUR_TOKEN>`):
   `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates`
6. Find `"chat":{"id": 123456789}` in the response — that number is your **TELEGRAM_CHAT_ID**.

## 2. Test locally on Windows

Open PowerShell inside this folder and run:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
playwright install chromium
copy .env.example .env
```

Edit `.env` with your `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`, then run the **Dune: Part Three** live test:

```powershell
python check_tickets.py --test
```

You should receive a Telegram message showing `Dune: Part Three (HDR By Barco)` and its showtimes.
Next, test the real target (should say "Not listed yet" until HDR by Barco opens):

```powershell
python check_tickets.py
```

## 3. Deploy to GitHub Actions (24/7)

1. Create a new GitHub repository (public or private) and upload all files from this folder (make sure `.github/workflows/monitor.yml` is included, and **do NOT upload `.env`**).
2. In your GitHub repo, go to **Settings -> Secrets and variables -> Actions -> New repository secret** and add:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
3. Open the **Actions** tab -> **BookMyShow Ticket Monitor** -> **Run workflow**.
   - First test with `movie_query`: `Dune Part Three` to confirm GitHub's cloud IP isn't blocked and Telegram pings you.
   - Once verified, leave it enabled — it runs every 10 minutes automatically for `Avengers Doomsday` (`HDR by Barco`).
4. Once you get the alert and book your tickets, go to **Actions -> BookMyShow Ticket Monitor -> `...` -> Disable workflow** so it stops pinging you.

## Troubleshooting

- **Exit code 2 (Bot protection detected on GitHub Actions):** BookMyShow sometimes blocks cloud datacenter IPs while allowing home broadband IPs. If GitHub Actions gets blocked, run the script on your Windows laptop in a simple PowerShell loop:
  ```powershell
  while ($true) { python check_tickets.py; Start-Sleep -Seconds 300 }
  ```
