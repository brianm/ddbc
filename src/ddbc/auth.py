import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

CONFIG_DIR = Path.home() / ".config" / "ddbc"
SESSION_FILE = CONFIG_DIR / "session.json"

DDB_HOME = "https://www.dndbeyond.com"


def login() -> dict:
    """Open a browser to D&D Beyond, wait for the user to log in,
    then capture and save the CobaltSession cookie."""
    print("Opening browser for D&D Beyond login...", file=sys.stderr)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto(DDB_HOME)

        print("Please log in to D&D Beyond in the browser window.", file=sys.stderr)
        print("Waiting for authentication...", file=sys.stderr)

        cobalt_cookie = None
        while cobalt_cookie is None:
            time.sleep(1)
            cookies = context.cookies()
            for cookie in cookies:
                if cookie["name"] == "CobaltSession":
                    cobalt_cookie = cookie
                    break

        browser.close()

    session = {
        "cobalt_session": cobalt_cookie["value"],
        "expires": cobalt_cookie.get("expires", -1),
    }
    _save_session(session)
    print("Login successful! Session saved.", file=sys.stderr)
    return session


def get_session() -> dict | None:
    """Load saved session, return it or None if missing/expired."""
    if not SESSION_FILE.exists():
        return None

    session = json.loads(SESSION_FILE.read_text())

    if session.get("expires", -1) > 0 and session["expires"] < time.time():
        print("Session expired. Please run `ddbc login` again.", file=sys.stderr)
        return None

    return session


def logout() -> None:
    """Delete saved session."""
    if SESSION_FILE.exists():
        SESSION_FILE.unlink()
        print("Logged out. Session cleared.", file=sys.stderr)
    else:
        print("No session found.", file=sys.stderr)


def _save_session(session: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    SESSION_FILE.write_text(json.dumps(session, indent=2))
