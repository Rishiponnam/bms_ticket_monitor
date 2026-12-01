"""
BookMyShow Ticket Availability Monitor (Prasads Multiplex - HDR by Barco)
Checks a BookMyShow cinema showtimes page using Playwright and sends a
Telegram alert when a target movie + format appears.
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import List, Tuple

import requests
from dotenv import load_dotenv

load_dotenv()

DEFAULT_URL = (
    "https://in.bookmyshow.com/cinemas/HYD/"
    "prasads-multiplex-hyderabad/buytickets/PRHN/20261217"
)
DEFAULT_MOVIE = "Avengers Doomsday"
DEFAULT_FORMAT = "HDR by Barco"
STATE_FILE = Path("state.json")
IST = timezone(timedelta(hours=5, minutes=30))


def normalize(text: str) -> str:
    """Lowercase and collapse non-alphanumeric characters to single spaces."""
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def extract_matching_shows(
    page_text: str, movie_query: str, format_query: str
) -> Tuple[bool, List[str], str]:
    """
    Parse visible lines from a BookMyShow venue showtimes page and look for a
    movie entry matching both movie_query and format_query.

    BookMyShow renders each movie+format listing as a heading line such as:
      "Dune: Part Three (HDR By Barco) - English (UA16+)"
      "English, HDR By Barco"
      "06:00 PM"
    """
    movie_tokens = normalize(movie_query).split()
    format_tokens = normalize(format_query).split()

    lines = [line.strip() for line in page_text.splitlines() if line.strip()]
    time_pattern = re.compile(r"\b\d{1,2}:\d{2}\s*(?:AM|PM)\b", re.IGNORECASE)

    for idx, line in enumerate(lines):
        norm_line = normalize(line)
        # Check if this line is a movie title matching our movie tokens
        if not all(tok in norm_line for tok in movie_tokens):
            continue

        # Look at this line plus the next 2 lines for the format label
        window_text = " ".join(lines[idx : idx + 3])
        norm_window = normalize(window_text)
        if not all(tok in norm_window for tok in format_tokens):
            continue

        # Collect showtimes immediately following this movie block until the next movie
        showtimes: List[str] = []
        for lookahead in lines[idx + 1 : idx + 25]:
            # Stop if we hit another movie title block (usually ends with rating like (UA16+) or (U/A))
            if re.search(r"\((?:U|UA|U/A|A|UA\d+\+)\)\s*$", lookahead):
                break
            if lookahead.lower().startswith(("home ", "know more about")):
                break
            found_times = time_pattern.findall(lookahead)
            for t in found_times:
                t_clean = t.upper()
                if t_clean not in showtimes:
                    showtimes.append(t_clean)

        return True, showtimes, line

    return False, [], ""


def is_blocked_page(page_text: str, title: str) -> bool:
    """Detect common anti-bot / Cloudflare interstitials."""
    combined = f"{title} {page_text}".lower()
    block_markers = [
        "just a moment",
        "attention required",
        "verify you are human",
        "access denied",
        "sorry, you have been blocked",
        "enable javascript and cookies to continue",
    ]
    return any(marker in combined for marker in block_markers)


def fetch_page_text(url: str, headed: bool = False) -> Tuple[str, str]:
    """Load the BookMyShow cinema page with Playwright and return (title, body_text)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=not headed,
            args=["--disable-blink-features=AutomationControlled"],
        )
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            locale="en-IN",
            timezone_id="Asia/Kolkata",
            viewport={"width": 1366, "height": 900},
        )
        page = context.new_page()
        page.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
        )

        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        # Wait briefly for dynamic showtimes to render
        try:
            page.wait_for_selector("text=/\d{1,2}:\d{2}\s*(AM|PM)/i", timeout=15000)
        except Exception:
            page.wait_for_timeout(5000)

        title = page.title()
        body_text = page.inner_text("body")
        browser.close()
        return title, body_text


def send_telegram_message(token: str, chat_id: str, text: str) -> None:
    """Send a Telegram message via the Bot API."""
    api_url = f"https://api.telegram.org/bot{token}/sendMessage"
    resp = requests.post(
        api_url,
        json={
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": False,
        },
        timeout=15,
    )
    resp.raise_for_status()


def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check BookMyShow for a specific movie and screen format."
    )
    parser.add_argument("--url", default=os.getenv("BMS_URL", DEFAULT_URL))
    parser.add_argument("--movie", default=os.getenv("MOVIE_QUERY", DEFAULT_MOVIE))
    parser.add_argument("--format", dest="fmt", default=os.getenv("FORMAT_QUERY", DEFAULT_FORMAT))
    parser.add_argument(
        "--test",
        action="store_true",
        help="Quick test mode using Dune: Part Three (HDR by Barco).",
    )
    parser.add_argument(
        "--headed",
        action="store_true",
        help="Show the browser window while checking (useful for local debugging).",
    )
    parser.add_argument(
        "--force-alert",
        action="store_true",
        help="Send Telegram alert even if state.json says an alert was already sent.",
    )
    args = parser.parse_args()

    movie = "Dune Part Three" if args.test else args.movie
    fmt = args.fmt
    url = args.url

    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    now_ist = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    print(f"[{now_ist}] Checking {url}")
    print(f"Target: movie='{movie}' | format='{fmt}'")

    try:
        title, body_text = fetch_page_text(url, headed=args.headed)
    except Exception as exc:
        print(f"ERROR loading page: {exc}", file=sys.stderr)
        return 1

    if is_blocked_page(body_text, title):
        print(f"WARNING: Bot protection / block page detected (title='{title}').", file=sys.stderr)
        return 2

    found, showtimes, matched_heading = extract_matching_shows(body_text, movie, fmt)

    if not found:
        print(f"Not listed yet: '{movie}' ({fmt}) was not found on the page.")
        return 0

    times_str = ", ".join(showtimes) if showtimes else "Check page for timings"
    print(f"MATCH FOUND! Heading: {matched_heading}")
    print(f"Showtimes: {times_str}")

    alert_key = f"{normalize(movie)}|{normalize(fmt)}|{url}"
    state = load_state()
    if state.get("last_alert_key") == alert_key and not args.force_alert and not args.test:
        print("Alert already sent previously (state.json). Skipping duplicate notification.")
        return 0

    message = (
        f"TICKETS LIVE!\n\n"
        f"Movie: {matched_heading}\n"
        f"Format: {fmt}\n"
        f"Theatre: Prasads Multiplex, Hyderabad\n"
        f"Showtimes: {times_str}\n"
        f"Checked: {now_ist}\n\n"
        f"Book now: {url}"
    )

    if not token or not chat_id:
        print("TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set. Printing alert instead:\n")
        print(message)
        return 0

    send_telegram_message(token, chat_id, message)
    print("Telegram alert sent successfully!")

    if not args.test:
        state["last_alert_key"] = alert_key
        state["last_alert_at"] = now_ist
        save_state(state)

    return 0


if __name__ == "__main__":
    sys.exit(main())
