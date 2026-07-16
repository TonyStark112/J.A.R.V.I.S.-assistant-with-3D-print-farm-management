"""
tools_extended.py
------------------
Additional tools for steffenpharai/Jarvis, following the same pattern as
the existing tools.py (create_reminder, tell_joke, etc.):

  - a plain Python function that does the work and returns a short string
    for the LLM to speak/act on
  - an OLLAMA-style tool schema dict describing it for native tool-calling

I could not fetch the real tools.py source from GitHub directly, so the
exact function signatures / imports in the real file may differ slightly.
Treat this as a drop-in you adapt to match, not a verified patch.

INTEGRATION (see README_INTEGRATION.md for details):
  1. Copy the functions you want into tools.py (or import this module from it)
  2. Add the matching schema dict(s) into whatever list tools.py sends
     to Ollama as `tools=[...]`
  3. Add a branch in the tool-dispatch code (likely in orchestrator.py or
     tools.py itself) that calls the function when the LLM asks for it
  4. Add any new environment variables to config/settings.py following
     the existing JARVIS_* / OLLAMA_* naming convention
"""

import os
import json
import subprocess
import smtplib
import webbrowser
from email.mime.text import MIMEText
from datetime import datetime
from pathlib import Path

import requests

# ---------------------------------------------------------------------------
# Shared config (mirrors the env-var style used elsewhere in the project)
# ---------------------------------------------------------------------------

PRINT_FARM_URL = os.environ.get("PRINT_FARM_URL", "http://127.0.0.1:3000")
PRINT_FARM_API_KEY = os.environ.get("PRINT_FARM_API_KEY", "")  # if you add auth later

WOLFRAM_APP_ID = os.environ.get("WOLFRAM_APP_ID", "")

SMTP_HOST = os.environ.get("JARVIS_SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("JARVIS_SMTP_PORT", "587"))
SMTP_USER = os.environ.get("JARVIS_SMTP_USER", "")
SMTP_PASS = os.environ.get("JARVIS_SMTP_PASS", "")  # use an app password, not your real password

MUSIC_DIR = Path(os.environ.get("JARVIS_MUSIC_DIR", str(Path.home() / "Music")))

NOTES_FILE = Path(os.environ.get("JARVIS_NOTES_FILE", str(Path.home() / ".jarvis" / "notes.json")))
NOTES_FILE.parent.mkdir(parents=True, exist_ok=True)

GOOGLE_CREDS_FILE = os.environ.get("JARVIS_GOOGLE_CREDS", str(Path.home() / ".jarvis" / "credentials.json"))
GOOGLE_TOKEN_FILE = os.environ.get("JARVIS_GOOGLE_TOKEN", str(Path.home() / ".jarvis" / "token.json"))


# ===========================================================================
# 1. PRINT FARM MANAGER TRIGGER  (your original goal)
# ===========================================================================

def start_print_job(job_name: str) -> str:
    """
    Start a print job on Print Farm Manager by name or work-order number.

    NOTE: Print Farm Manager's public docs don't list a documented
    "start this job now" endpoint -- the app's scheduler auto-dispatches
    from a queue. You will likely need to open server/index.js (or
    wherever routes are defined) in that repo and either:
      (a) find the existing route this maps to, or
      (b) add a small POST route like `/api/jobs/:id/start` that the
          scheduler code already has logic for internally.
    Adjust the URL path below once you've confirmed it.
    """
    url = f"{PRINT_FARM_URL}/api/jobs/start"
    headers = {"Content-Type": "application/json"}
    if PRINT_FARM_API_KEY:
        headers["Authorization"] = f"Bearer {PRINT_FARM_API_KEY}"

    try:
        resp = requests.post(url, json={"job": job_name}, headers=headers, timeout=10)
        resp.raise_for_status()
        return f"Print job '{job_name}' has been started, sir."
    except requests.exceptions.ConnectionError:
        return "I can't reach Print Farm Manager. Is the server running?"
    except requests.exceptions.HTTPError as e:
        return f"Print Farm Manager rejected the request: {e}"
    except Exception as e:
        return f"Something went wrong starting that print job: {e}"


PRINT_JOB_SCHEMA = {
    "type": "function",
    "function": {
        "name": "start_print_job",
        "description": "Start a 3D print job on the print farm by name or work order number.",
        "parameters": {
            "type": "object",
            "properties": {
                "job_name": {
                    "type": "string",
                    "description": "The job name or work order number to start printing, e.g. 'WO-0231' or 'mandalorian helmet'",
                }
            },
            "required": ["job_name"],
        },
    },
}


# ===========================================================================
# 2. WEB SEARCH  (uses duckduckgo-search, no API key needed)
#    pip install ddgs
# ===========================================================================

def web_search(query: str, max_results: int = 3) -> str:
    """Search the web and return a short summary of top results."""
    try:
        from ddgs import DDGS
    except ImportError:
        return "Web search isn't installed. Run: pip install ddgs"

    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
        if not results:
            return f"I couldn't find anything on '{query}', sir."
        lines = [f"{r['title']}: {r['body'][:150]}" for r in results]
        return " | ".join(lines)
    except Exception as e:
        return f"Search failed: {e}"


WEB_SEARCH_SCHEMA = {
    "type": "function",
    "function": {
        "name": "web_search",
        "description": "Search the web for current information not known locally.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "The search query"}
            },
            "required": ["query"],
        },
    },
}


# ===========================================================================
# 3. WOLFRAM ALPHA
#    pip install wolframalpha
#    Get a free AppID at https://developer.wolframalpha.com/
# ===========================================================================

def wolfram_query(question: str) -> str:
    """Ask Wolfram Alpha a factual/computational question."""
    if not WOLFRAM_APP_ID:
        return "Wolfram Alpha isn't configured. Set the WOLFRAM_APP_ID environment variable."
    try:
        import wolframalpha
        client = wolframalpha.Client(WOLFRAM_APP_ID)
        res = client.query(question)
        answer = next(res.results).text
        return answer
    except StopIteration:
        return f"Wolfram Alpha didn't have a direct answer for '{question}', sir."
    except Exception as e:
        return f"Wolfram Alpha query failed: {e}"


WOLFRAM_SCHEMA = {
    "type": "function",
    "function": {
        "name": "wolfram_query",
        "description": "Answer a factual, mathematical, or computational question using Wolfram Alpha.",
        "parameters": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "The question to compute or look up"}
            },
            "required": ["question"],
        },
    },
}


# ===========================================================================
# 4. NOTES  (JSON CRUD, same pattern as reminders.py)
# ===========================================================================

def _load_notes() -> list:
    if NOTES_FILE.exists():
        return json.loads(NOTES_FILE.read_text())
    return []


def _save_notes(notes: list) -> None:
    NOTES_FILE.write_text(json.dumps(notes, indent=2))


def create_note(content: str) -> str:
    """Save a free-form note."""
    notes = _load_notes()
    notes.append({"content": content, "created": datetime.now().isoformat()})
    _save_notes(notes)
    return "Noted, sir."


def list_notes() -> str:
    """Read back all saved notes."""
    notes = _load_notes()
    if not notes:
        return "You have no notes saved."
    return " | ".join(f"{i+1}. {n['content']}" for i, n in enumerate(notes))


CREATE_NOTE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "create_note",
        "description": "Save a free-form note or piece of information to remember later.",
        "parameters": {
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "The note content to save"}
            },
            "required": ["content"],
        },
    },
}

LIST_NOTES_SCHEMA = {
    "type": "function",
    "function": {
        "name": "list_notes",
        "description": "List all previously saved notes.",
        "parameters": {"type": "object", "properties": {}},
    },
}


# ===========================================================================
# 5. MUSIC PLAYBACK  (shells out to mpv -- `sudo apt install mpv`)
# ===========================================================================

_music_process = None  # keeps a handle so we can stop it later


def play_music(track_name: str = "") -> str:
    """
    Play a track from JARVIS_MUSIC_DIR by (partial) filename match, or
    play the first file found if no name given.
    """
    global _music_process
    if not MUSIC_DIR.exists():
        return f"Music folder not found at {MUSIC_DIR}."

    files = list(MUSIC_DIR.glob("*.mp3")) + list(MUSIC_DIR.glob("*.flac")) + list(MUSIC_DIR.glob("*.wav"))
    if not files:
        return "No music files found."

    if track_name:
        matches = [f for f in files if track_name.lower() in f.name.lower()]
        target = matches[0] if matches else files[0]
    else:
        target = files[0]

    stop_music()
    _music_process = subprocess.Popen(
        ["mpv", "--no-video", str(target)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return f"Playing {target.stem}, sir."


def stop_music() -> str:
    """Stop any currently playing track."""
    global _music_process
    if _music_process and _music_process.poll() is None:
        _music_process.terminate()
        _music_process = None
        return "Music stopped."
    return "Nothing is playing."


PLAY_MUSIC_SCHEMA = {
    "type": "function",
    "function": {
        "name": "play_music",
        "description": "Play a music track by name, or the first available track if no name given.",
        "parameters": {
            "type": "object",
            "properties": {
                "track_name": {"type": "string", "description": "Partial track name to search for (optional)"}
            },
        },
    },
}

STOP_MUSIC_SCHEMA = {
    "type": "function",
    "function": {
        "name": "stop_music",
        "description": "Stop the currently playing music track.",
        "parameters": {"type": "object", "properties": {}},
    },
}


# ===========================================================================
# 6. EMAIL SENDING  (SMTP -- for Gmail, use an App Password, not your login password)
# ===========================================================================

def send_email(to_address: str, subject: str, body: str) -> str:
    """Send an email via SMTP."""
    if not (SMTP_USER and SMTP_PASS):
        return "Email isn't configured. Set JARVIS_SMTP_USER and JARVIS_SMTP_PASS."

    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = SMTP_USER
    msg["To"] = to_address

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASS)
            server.sendmail(SMTP_USER, [to_address], msg.as_string())
        return f"Email sent to {to_address}, sir."
    except Exception as e:
        return f"Failed to send email: {e}"


SEND_EMAIL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "send_email",
        "description": "Send an email to a specified address.",
        "parameters": {
            "type": "object",
            "properties": {
                "to_address": {"type": "string", "description": "Recipient email address"},
                "subject": {"type": "string", "description": "Email subject line"},
                "body": {"type": "string", "description": "Email body text"},
            },
            "required": ["to_address", "subject", "body"],
        },
    },
}


# ===========================================================================
# 7. GOOGLE CALENDAR  (OAuth2 -- needs one-time browser login on first run)
#    pip install google-auth-oauthlib google-api-python-client
#
#    Setup:
#      1. Go to console.cloud.google.com, create a project, enable the
#         Google Calendar API
#      2. Create OAuth 2.0 credentials (Desktop app type), download the
#         JSON, save it as ~/.jarvis/credentials.json (or set
#         JARVIS_GOOGLE_CREDS)
#      3. First run will open a browser for you to grant access; after
#         that, token.json is reused automatically and refreshed silently
# ===========================================================================

_CALENDAR_SCOPES = ["https://www.googleapis.com/auth/calendar"]


def _get_calendar_service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None
    token_path = Path(GOOGLE_TOKEN_FILE)
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), _CALENDAR_SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not Path(GOOGLE_CREDS_FILE).exists():
                raise FileNotFoundError(
                    f"Google credentials not found at {GOOGLE_CREDS_FILE}. "
                    "See the setup instructions in tools_extended.py."
                )
            flow = InstalledAppFlow.from_client_secrets_file(GOOGLE_CREDS_FILE, _CALENDAR_SCOPES)
            creds = flow.run_local_server(port=0)
        token_path.parent.mkdir(parents=True, exist_ok=True)
        token_path.write_text(creds.to_json())

    return build("calendar", "v3", credentials=creds)


def create_calendar_event(title: str, start_iso: str, end_iso: str, description: str = "") -> str:
    """
    Create a Google Calendar event.
    start_iso / end_iso should be ISO 8601, e.g. '2026-07-14T15:00:00-07:00'
    """
    try:
        service = _get_calendar_service()
        event = {
            "summary": title,
            "description": description,
            "start": {"dateTime": start_iso},
            "end": {"dateTime": end_iso},
        }
        service.events().insert(calendarId="primary", body=event).execute()
        return f"Added '{title}' to your calendar, sir."
    except FileNotFoundError as e:
        return str(e)
    except Exception as e:
        return f"Failed to create calendar event: {e}"


def list_upcoming_events(max_results: int = 5) -> str:
    """List upcoming Google Calendar events."""
    try:
        service = _get_calendar_service()
        now = datetime.utcnow().isoformat() + "Z"
        result = service.events().list(
            calendarId="primary", timeMin=now, maxResults=max_results,
            singleEvents=True, orderBy="startTime",
        ).execute()
        events = result.get("items", [])
        if not events:
            return "You have no upcoming events."
        lines = []
        for e in events:
            start = e["start"].get("dateTime", e["start"].get("date"))
            lines.append(f"{e.get('summary', 'untitled')} at {start}")
        return " | ".join(lines)
    except FileNotFoundError as e:
        return str(e)
    except Exception as e:
        return f"Failed to fetch calendar events: {e}"


CREATE_EVENT_SCHEMA = {
    "type": "function",
    "function": {
        "name": "create_calendar_event",
        "description": "Create a Google Calendar event with a title, start time, and end time.",
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Event title"},
                "start_iso": {"type": "string", "description": "Start time in ISO 8601 format"},
                "end_iso": {"type": "string", "description": "End time in ISO 8601 format"},
                "description": {"type": "string", "description": "Optional event description"},
            },
            "required": ["title", "start_iso", "end_iso"],
        },
    },
}

LIST_EVENTS_SCHEMA = {
    "type": "function",
    "function": {
        "name": "list_upcoming_events",
        "description": "List the user's upcoming Google Calendar events.",
        "parameters": {"type": "object", "properties": {}},
    },
}


# ===========================================================================
# 8. BROWSER / YOUTUBE / MAPS ACTIONS
#    Requires a desktop session on the Jetson (or forwards to a client
#    device if you adapt this to run client-side instead).
# ===========================================================================

def open_website(url_or_query: str) -> str:
    """Open a website, or Google-search a term if it's not a URL."""
    target = url_or_query
    if not target.startswith("http"):
        target = f"https://www.google.com/search?q={requests.utils.quote(target)}"
    webbrowser.open(target)
    return f"Opening that now, sir."


def play_youtube(search_term: str) -> str:
    """Search and open YouTube for a given term."""
    url = f"https://www.youtube.com/results?search_query={requests.utils.quote(search_term)}"
    webbrowser.open(url)
    return f"Pulling up '{search_term}' on YouTube."


def open_maps(place: str) -> str:
    """Open Google Maps centered on a place or address."""
    url = f"https://www.google.com/maps/search/{requests.utils.quote(place)}"
    webbrowser.open(url)
    return f"Showing {place} on the map."


OPEN_WEBSITE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "open_website",
        "description": "Open a website URL, or search Google if given a plain term instead of a URL.",
        "parameters": {
            "type": "object",
            "properties": {"url_or_query": {"type": "string", "description": "A URL or search term"}},
            "required": ["url_or_query"],
        },
    },
}

PLAY_YOUTUBE_SCHEMA = {
    "type": "function",
    "function": {
        "name": "play_youtube",
        "description": "Search YouTube and open the results for a given term.",
        "parameters": {
            "type": "object",
            "properties": {"search_term": {"type": "string", "description": "What to search for on YouTube"}},
            "required": ["search_term"],
        },
    },
}

OPEN_MAPS_SCHEMA = {
    "type": "function",
    "function": {
        "name": "open_maps",
        "description": "Open Google Maps centered on a place, address, or landmark.",
        "parameters": {
            "type": "object",
            "properties": {"place": {"type": "string", "description": "Place, address, or landmark to show"}},
            "required": ["place"],
        },
    },
}


import asyncio

# ===========================================================================
# 9. TP-LINK TAPO SMART PLUG  (turn the printer on/off)
#    pip install python-kasa
#
#    Tapo plugs (the "mini" is a P100) authenticate with your TP-Link
#    account email/password over the local network -- no cloud round-trip
#    needed once connected, but the credentials themselves come from your
#    Tapo/Kasa app account.
#
#    Find the plug's local IP once via:
#      python -m kasa discover --username you@email.com --password yourpass
#    Then set JARVIS_PRINTER_PLUG_IP to whatever it reports (best to also
#    set a static/reserved IP for it in your router so it doesn't change).
# ===========================================================================

TAPO_EMAIL = os.environ.get("TAPO_EMAIL", "")
TAPO_PASSWORD = os.environ.get("TAPO_PASSWORD", "")
PRINTER_PLUG_IP = os.environ.get("JARVIS_PRINTER_PLUG_IP", "")


async def _get_printer_plug():
    from kasa import Discover
    if not (TAPO_EMAIL and TAPO_PASSWORD and PRINTER_PLUG_IP):
        raise RuntimeError(
            "Missing config: set TAPO_EMAIL, TAPO_PASSWORD, and JARVIS_PRINTER_PLUG_IP."
        )
    dev = await Discover.discover_single(
        PRINTER_PLUG_IP, username=TAPO_EMAIL, password=TAPO_PASSWORD
    )
    await dev.update()
    return dev


def turn_on_printer() -> str:
    """Turn the 3D printer on via its TP-Link Tapo smart plug."""
    try:
        async def _run():
            dev = await _get_printer_plug()
            await dev.turn_on()
        asyncio.run(_run())
        return "Printer power is on, sir."
    except RuntimeError as e:
        return str(e)
    except Exception as e:
        return f"Couldn't reach the smart plug: {e}"


def turn_off_printer() -> str:
    """Turn the 3D printer off via its TP-Link Tapo smart plug."""
    try:
        async def _run():
            dev = await _get_printer_plug()
            await dev.turn_off()
        asyncio.run(_run())
        return "Printer power is off, sir."
    except RuntimeError as e:
        return str(e)
    except Exception as e:
        return f"Couldn't reach the smart plug: {e}"


def printer_power_status() -> str:
    """Check whether the printer's smart plug currently shows power on or off."""
    try:
        async def _run():
            dev = await _get_printer_plug()
            return dev.is_on
        is_on = asyncio.run(_run())
        return f"The printer is currently {'on' if is_on else 'off'}."
    except RuntimeError as e:
        return str(e)
    except Exception as e:
        return f"Couldn't reach the smart plug: {e}"


TURN_ON_PRINTER_SCHEMA = {
    "type": "function",
    "function": {
        "name": "turn_on_printer",
        "description": "Turn on power to the 3D printer via its smart plug.",
        "parameters": {"type": "object", "properties": {}},
    },
}

TURN_OFF_PRINTER_SCHEMA = {
    "type": "function",
    "function": {
        "name": "turn_off_printer",
        "description": "Turn off power to the 3D printer via its smart plug.",
        "parameters": {"type": "object", "properties": {}},
    },
}

PRINTER_STATUS_SCHEMA = {
    "type": "function",
    "function": {
        "name": "printer_power_status",
        "description": "Check whether the 3D printer's power is currently on or off.",
        "parameters": {"type": "object", "properties": {}},
    },
}


# ===========================================================================
# Convenience: everything bundled up for easy import into tools.py
# ===========================================================================

ALL_SCHEMAS = [
    PRINT_JOB_SCHEMA,
    WEB_SEARCH_SCHEMA,
    WOLFRAM_SCHEMA,
    CREATE_NOTE_SCHEMA,
    LIST_NOTES_SCHEMA,
    PLAY_MUSIC_SCHEMA,
    STOP_MUSIC_SCHEMA,
    SEND_EMAIL_SCHEMA,
    CREATE_EVENT_SCHEMA,
    LIST_EVENTS_SCHEMA,
    OPEN_WEBSITE_SCHEMA,
    PLAY_YOUTUBE_SCHEMA,
    OPEN_MAPS_SCHEMA,
    TURN_ON_PRINTER_SCHEMA,
    TURN_OFF_PRINTER_SCHEMA,
    PRINTER_STATUS_SCHEMA,
]

# Maps tool name -> callable, so a dispatcher can do:
#   result = TOOL_FUNCTIONS[tool_call.name](**tool_call.arguments)
TOOL_FUNCTIONS = {
    "start_print_job": start_print_job,
    "web_search": web_search,
    "wolfram_query": wolfram_query,
    "create_note": create_note,
    "list_notes": list_notes,
    "play_music": play_music,
    "stop_music": stop_music,
    "send_email": send_email,
    "create_calendar_event": create_calendar_event,
    "list_upcoming_events": list_upcoming_events,
    "open_website": open_website,
    "play_youtube": play_youtube,
    "open_maps": open_maps,
    "turn_on_printer": turn_on_printer,
    "turn_off_printer": turn_off_printer,
    "printer_power_status": printer_power_status,
}
