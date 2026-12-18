"""
JARVIS's hands — everything he can actually DO on this computer.

Add a new ability in three steps:
  1. Write a plain Python function below that returns a string.
  2. Describe it in TOOLS (so the brain knows it exists).
  3. Map it in REGISTRY.

Or open this folder in Claude Code and just ask for the ability you want.

By design there is NO "run any command" tool here. Jarvis can only do
what is explicitly listed, so a confused model can't wreck your machine.
"""

import os
import subprocess
import threading
import webbrowser
import urllib.parse
import datetime as _dt
from pathlib import Path

_HERE = Path(__file__).parent
NOTES_FILE = _HERE / "jarvis_notes.txt"
MEMORY_FILE = _HERE / "jarvis_memory.md"

# jarvis.py plugs the voice in here so reminders can speak out loud
SPEAKER = None


def set_speaker(fn):
    global SPEAKER
    SPEAKER = fn


def _announce(text: str):
    print(f"\n  [reminder] {text}")
    if SPEAKER:
        try:
            SPEAKER(text)
        except Exception:
            pass


# ----------------------------------------------------------------------
#  Abilities
# ----------------------------------------------------------------------

def get_time_and_date() -> str:
    now = _dt.datetime.now()
    return now.strftime("It is %I:%M %p on %A, %B %d, %Y.")


APP_ALIASES = {
    "chrome": "chrome", "google chrome": "chrome",
    "edge": "msedge", "browser": "msedge",
    "notepad": "notepad",
    "calculator": "calc", "calc": "calc",
    "explorer": "explorer", "file explorer": "explorer", "files": "explorer",
    "cmd": "cmd", "command prompt": "cmd", "terminal": "wt",
    "paint": "mspaint",
    "task manager": "taskmgr",
    "settings": "ms-settings:",
    "spotify": "spotify",
    "word": "winword", "excel": "excel", "powerpoint": "powerpnt",
    "vs code": "code", "vscode": "code", "code": "code",
    "whatsapp": "whatsapp", "telegram": "telegram",
}

PROC_ALIASES = {
    "chrome": "chrome.exe", "google chrome": "chrome.exe",
    "edge": "msedge.exe", "browser": "msedge.exe",
    "notepad": "notepad.exe", "spotify": "spotify.exe",
    "word": "winword.exe", "excel": "excel.exe", "powerpoint": "powerpnt.exe",
    "vs code": "Code.exe", "vscode": "Code.exe", "code": "Code.exe",
    "calculator": "CalculatorApp.exe", "calc": "CalculatorApp.exe",
    "paint": "mspaint.exe",
    "whatsapp": "WhatsApp.exe", "telegram": "Telegram.exe",
}


def open_app(app_name: str) -> str:
    # APP_ALIASES is an allowlist, not a convenience lookup. There is no
    # passthrough default: an unknown name is refused rather than handed to
    # the system, so a model-chosen string can never name an arbitrary binary,
    # a UNC path, or a URI protocol handler.
    name = str(app_name).strip().lower()
    target = APP_ALIASES.get(name)
    if target is None:
        return (f"I don't have {app_name} in my list of apps. "
                f"Add it to APP_ALIASES in hands.py if you want it.")
    try:
        if target.endswith(":"):          # ms-settings: style URIs
            os.startfile(target)
        else:
            # argv form with no shell: a quote or an ampersand in the name
            # is just text, and can never start a second command.
            subprocess.Popen(["cmd", "/c", "start", "", target], shell=False)
        return f"Launching {app_name}."
    except Exception as e:
        return f"Could not open {app_name}: {e}"


def close_app(app_name: str) -> str:
    # Allowlist for the same reason as open_app. taskkill /F skips WM_CLOSE,
    # so an unrecognised name must not become "<name>.exe" and get force-killed.
    name = str(app_name).strip().lower()
    proc = PROC_ALIASES.get(name)
    if proc is None:
        return (f"I don't have {app_name} in my list of programs I can close. "
                f"Add it to PROC_ALIASES in hands.py if you want it.")
    r = subprocess.run(["taskkill", "/IM", proc, "/F"],
                       capture_output=True, text=True)
    if r.returncode == 0:
        return f"Closed {app_name}."
    return f"Couldn't close {app_name} — it may not be running."


def open_website(url: str) -> str:
    url = str(url).strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    webbrowser.open(url)
    return f"Opening {url.split('//')[-1]} in your browser."


def search_web(query: str) -> str:
    webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote(str(query)))
    return f"I've pulled up search results for {query}."


def get_weather(city: str = "") -> str:
    try:
        import requests
        loc = urllib.parse.quote(str(city).strip())
        r = requests.get(
            f"https://wttr.in/{loc}?format=%l:+%C,+%t,+feels+like+%f,+humidity+%h,+wind+%w",
            timeout=8, headers={"User-Agent": "curl"})
        text = r.text.strip()
        if r.status_code != 200 or not text or "Unknown location" in text:
            return "I couldn't fetch the weather for that location."
        return "Weather right now — " + text
    except Exception as e:
        return f"Weather check failed (needs internet): {e}"


def web_research(query: str) -> str:
    """Real internet research: fetches and reads back actual results —
    unlike search_web, which just opens a browser tab. Used for current
    events, prices, facts, or anything after the model's training data.

    Uses Tavily (clean, LLM-ready results) if a free key is set in
    config.py. Falls back automatically to DuckDuckGo — no key needed —
    so this works out of the box either way."""
    query = str(query).strip()
    if not query:
        return "I need something to search for."

    try:
        from config import TAVILY_API_KEY
    except ImportError:
        TAVILY_API_KEY = ""

    if TAVILY_API_KEY:
        try:
            import requests
            r = requests.post(
                "https://api.tavily.com/search",
                json={"api_key": TAVILY_API_KEY, "query": query,
                      "max_results": 5, "search_depth": "basic"},
                timeout=12,
            )
            results = r.json().get("results", [])
            out = [f"{res.get('title', '').strip()}: {res.get('content', '').strip()[:300]}"
                   for res in results[:5] if res.get("content")]
            if out:
                return "Search results — " + " || ".join(out)
        except Exception:
            pass  # quietly fall through to the free path below

    try:
        import requests
        from bs4 import BeautifulSoup
        r = requests.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            timeout=12,
        )
        soup = BeautifulSoup(r.text, "html.parser")
        out = []
        for res in soup.select(".result")[:5]:
            title_el = res.select_one(".result__title")
            snip_el = res.select_one(".result__snippet")
            title = title_el.get_text(strip=True) if title_el else ""
            snippet = snip_el.get_text(strip=True) if snip_el else ""
            if title or snippet:
                out.append(f"{title}: {snippet}")
        if not out:
            return "No search results came back — check your internet connection."
        return "Search results — " + " || ".join(out)
    except Exception as e:
        return f"Web research failed (needs internet): {e}"


SEARCH_ROOTS = {
    "documents": Path.home() / "Documents",
    "downloads": Path.home() / "Downloads",
    "desktop": Path.home() / "Desktop",
    "pictures": Path.home() / "Pictures",
}


def search_files(keyword: str, location: str = "all") -> str:
    location = str(location).strip().lower()
    roots = [SEARCH_ROOTS[location]] if location in SEARCH_ROOTS else list(SEARCH_ROOTS.values())
    kw = str(keyword).lower()
    hits = []
    for root in roots:
        if not root.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            try:
                depth = len(Path(dirpath).relative_to(root).parts)
            except ValueError:
                depth = 0
            if depth >= 4:
                dirnames[:] = []
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for f in filenames:
                if kw in f.lower():
                    hits.append(str(Path(dirpath) / f))
                    if len(hits) >= 8:
                        break
            if len(hits) >= 8:
                break
        if len(hits) >= 8:
            break
    if not hits:
        return f"No files matching '{keyword}' found in your user folders."
    return f"Found {len(hits)} file(s): " + " ; ".join(hits)


# os.startfile is ShellExecute's "open" verb: for these it RUNS the file
# rather than viewing it. The path here is a model-chosen string on every
# call, so the extension is checked rather than trusted.
BLOCKED_SUFFIXES = {
    ".exe", ".bat", ".cmd", ".com", ".scr", ".pif", ".msi", ".lnk", ".hta",
    ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".ps1", ".psm1", ".reg",
    ".cpl", ".msc", ".jar", ".application", ".gadget",
}


def open_file(path: str) -> str:
    raw = str(path).strip().strip('"')
    if raw.startswith("\\\\") or raw.startswith("//"):
        return "I won't open network paths."
    p = Path(raw)
    if not p.exists():
        return f"That path does not exist: {p}"
    try:
        p = p.resolve()          # resolve before checking, so ..\ can't escape
    except Exception:
        return "I couldn't make sense of that path."
    if p.suffix.lower() in BLOCKED_SUFFIXES:
        return f"I won't open {p.suffix} files — that would run a program."
    try:
        if not p.is_relative_to(Path.home().resolve()):
            return "That's outside your user folders, so I've left it alone."
    except Exception:
        return "I couldn't make sense of that path."
    try:
        os.startfile(str(p))
        return f"Opened {p.name}."
    except Exception as e:
        return f"Could not open it: {e}"


def look_at_screen(question: str = "") -> str:
    """Screenshot -> local vision model -> description."""
    import tempfile
    try:
        import pyautogui
        import ollama
        from config import VISION_MODEL
        fd, path = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        pyautogui.screenshot(path)
        q = str(question).strip() or "Describe what is on this screen."
        q += " Answer in at most three short spoken sentences."
        try:
            r = ollama.chat(model=VISION_MODEL,
                            messages=[{"role": "user", "content": q, "images": [path]}])
            msg = r["message"] if isinstance(r, dict) else r.message
            content = (msg.get("content") if isinstance(msg, dict)
                       else getattr(msg, "content", "")) or ""
            return content.strip() or "I couldn't make out the screen."
        finally:
            try:
                os.remove(path)
            except Exception:
                pass
    except Exception as e:
        if "not found" in str(e).lower():
            return ("My vision model isn't installed. "
                    "Run: ollama pull qwen2.5vl:3b")
        return f"Vision failed: {e}"


def system_report() -> str:
    import psutil
    cpu = psutil.cpu_percent(interval=0.4)
    mem = psutil.virtual_memory()
    parts = [
        f"CPU at {cpu:.0f} percent",
        f"memory at {mem.percent:.0f} percent, "
        f"{mem.used / 1e9:.1f} of {mem.total / 1e9:.1f} gigabytes in use",
    ]
    try:
        disk = psutil.disk_usage(str(Path.home().anchor or "C:\\"))
        parts.append(f"main disk {disk.percent:.0f} percent full")
    except Exception:
        pass
    try:
        batt = psutil.sensors_battery()
        if batt:
            state = "plugged in" if batt.power_plugged else "on battery"
            parts.append(f"battery at {batt.percent:.0f} percent, {state}")
    except Exception:
        pass
    return "Systems check: " + "; ".join(parts) + "."


def set_volume(level: int) -> str:
    try:
        from ctypes import cast, POINTER
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume
        level = max(0, min(100, int(level)))
        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        volume = cast(interface, POINTER(IAudioEndpointVolume))
        volume.SetMasterVolumeLevelScalar(level / 100.0, None)
        return f"Volume set to {level} percent."
    except Exception as e:
        return f"Volume control unavailable on this machine: {e}"


def media_control(action: str) -> str:
    import pyautogui
    keys = {
        "playpause": "playpause", "play": "playpause", "pause": "playpause",
        "next": "nexttrack", "skip": "nexttrack",
        "previous": "prevtrack", "back": "prevtrack",
        "mute": "volumemute", "unmute": "volumemute",
    }
    k = keys.get(str(action).strip().lower())
    if not k:
        return "I can do play, pause, next, previous, mute or unmute."
    pyautogui.press(k)
    return f"Done, media {action}."


def take_screenshot() -> str:
    import pyautogui
    folder = Path.home() / "Pictures" / "Jarvis Screenshots"
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / _dt.datetime.now().strftime("shot_%Y%m%d_%H%M%S.png")
    pyautogui.screenshot(str(p))
    return f"Screenshot saved to {p}"


def show_desktop() -> str:
    import pyautogui
    pyautogui.hotkey("win", "d")
    return "Showing the desktop."


def type_text(text: str) -> str:
    """Types into whatever window has focus, after a 2 second pause.

    Control characters are flattened to spaces first. pyautogui.write maps
    "\\n" to VK_RETURN and "\\t" to VK_TAB, so an unfiltered newline would not
    be typed but SUBMITTED — which turns this into a way to run a command in
    whatever window happens to have focus."""
    import time
    import pyautogui
    clean = "".join(ch if ch.isprintable() else " " for ch in str(text))
    if not clean.strip():
        return "There was nothing typeable in that."
    time.sleep(2)
    pyautogui.write(clean, interval=0.02)
    return "Typed it."


def read_clipboard() -> str:
    try:
        import pyperclip
        content = (pyperclip.paste() or "").strip()
        if not content:
            return "The clipboard is empty."
        if len(content) > 800:
            content = content[:800] + " ...and it goes on."
        return "Clipboard contains: " + content
    except Exception as e:
        return f"Couldn't read the clipboard: {e}"


def copy_to_clipboard(text: str) -> str:
    try:
        import pyperclip
        pyperclip.copy(str(text))
        return "Copied to the clipboard."
    except Exception as e:
        return f"Couldn't copy: {e}"


def lock_computer() -> str:
    import ctypes
    ctypes.windll.user32.LockWorkStation()
    return "Locking the workstation."


# ---------- reminders ----------

_REMINDERS = []


def set_reminder(minutes: float, message: str) -> str:
    try:
        minutes = float(minutes)
    except (TypeError, ValueError):
        return "I need the number of minutes."
    if minutes <= 0:
        return "The reminder needs to be in the future."
    fire_at = _dt.datetime.now() + _dt.timedelta(minutes=minutes)
    entry = {"at": fire_at, "message": str(message)}
    _REMINDERS.append(entry)

    def _fire():
        if entry in _REMINDERS:
            _REMINDERS.remove(entry)
        _announce(f"Reminder: {entry['message']}")

    t = threading.Timer(minutes * 60, _fire)
    t.daemon = True
    t.start()
    when = fire_at.strftime("%I:%M %p")
    return f"Reminder set for {when}."


def list_reminders() -> str:
    if not _REMINDERS:
        return "No reminders pending."
    items = [f"{r['at'].strftime('%I:%M %p')} — {r['message']}" for r in _REMINDERS]
    return "Pending reminders: " + " | ".join(items)


# ---------- notes and permanent memory ----------

def _one_line(value, limit: int = 300) -> str:
    """Collapse to a single line and cap the length.

    Everything written by these tools is later read back into the model's
    context — jarvis_memory.md and preferences.json are spliced straight into
    the system prompt. An unescaped newline would let one call write extra
    lines that come back looking like separate, trusted entries."""
    return " ".join(str(value).split())[:limit]


def remember_note(text: str) -> str:
    stamp = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(NOTES_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{stamp}] {_one_line(text)}\n")
    return "Noted and saved."


def read_notes() -> str:
    if not NOTES_FILE.exists():
        return "The notebook is empty so far."
    lines = NOTES_FILE.read_text(encoding="utf-8").strip().splitlines()
    return "Most recent notes: " + " | ".join(lines[-10:])


def remember_fact(fact: str) -> str:
    """Permanent memory: loaded into Jarvis's brain at every startup."""
    text = _one_line(fact)
    if len(text) < 5:
        return "That's too short to be worth remembering."
    with open(MEMORY_FILE, "a", encoding="utf-8") as f:
        f.write(f"- {text}\n")
    return "Committed to permanent memory."


def forget_fact(match: str) -> str:
    """Drop remembered facts mentioning some words — the counterpart to
    remember_fact, so a wrong or unwanted memory can actually be removed."""
    if not MEMORY_FILE.exists():
        return "Permanent memory is empty."
    m = _one_line(match).lower()
    if not m:
        return "Tell me which memory to drop."
    lines = MEMORY_FILE.read_text(encoding="utf-8").splitlines()
    keep = [ln for ln in lines if m not in ln.lower()]
    dropped = len(lines) - len(keep)
    if not dropped:
        return f"Nothing in memory mentions '{match}'."
    MEMORY_FILE.write_text("\n".join(keep).strip() + "\n", encoding="utf-8")
    return f"Forgot {dropped} memory entr{'y' if dropped == 1 else 'ies'} about '{match}'."


def read_memory() -> str:
    if not MEMORY_FILE.exists():
        return "Permanent memory is empty so far."
    return "Permanent memory: " + " ".join(
        MEMORY_FILE.read_text(encoding="utf-8").strip().splitlines())


# ----------------------------------------------------------------------
#  Life ops — money, productivity, networking, health
#  All data lives in plain files under ./data — yours, inspectable, portable.
# ----------------------------------------------------------------------

import json as _json

DATA_DIR = _HERE / "data"


def _data_path(name):
    DATA_DIR.mkdir(exist_ok=True)
    return DATA_DIR / name


def _load_json(name, default):
    p = _data_path(name)
    if not p.exists():
        return default
    try:
        return _json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def _save_json(name, obj):
    _data_path(name).write_text(_json.dumps(obj, indent=2), encoding="utf-8")


# ---------- money ----------

def log_money(amount: float, kind: str, note: str = "") -> str:
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return "I need a number for the amount."
    kind = "expense" if str(kind).strip().lower().startswith("e") else "income"
    line = f"{_dt.date.today().isoformat()},{kind},{amount},{str(note).replace(',', ';')}\n"
    with open(_data_path("money.csv"), "a", encoding="utf-8") as f:
        f.write(line)
    word = "Recorded" if kind == "income" else "Logged expense of"
    return f"{word} {amount:,.0f} — {note or kind}."


def money_summary(days: int = 30) -> str:
    p = _data_path("money.csv")
    if not p.exists():
        return "No money logged yet. Say things like: log payment received, five thousand, from the WordPress client."
    try:
        days = int(days)
    except (TypeError, ValueError):
        days = 30
    cutoff = _dt.date.today() - _dt.timedelta(days=days)
    inc = exp = 0.0
    top = []
    for line in p.read_text(encoding="utf-8").strip().splitlines():
        try:
            d, kind, amt, note = line.split(",", 3)
            if _dt.date.fromisoformat(d) < cutoff:
                continue
            amt = float(amt)
            if kind == "income":
                inc += amt
                top.append((amt, note))
            else:
                exp += amt
        except Exception:
            continue
    top.sort(reverse=True)
    biggest = f" Biggest: {top[0][1]} at {top[0][0]:,.0f}." if top else ""
    return (f"Last {days} days — income {inc:,.0f}, expenses {exp:,.0f}, "
            f"net {inc - exp:,.0f}.{biggest}")


# ---------- tasks ----------

def add_task(task: str) -> str:
    tasks = _load_json("tasks.json", [])
    tasks.append({"task": str(task).strip(),
                  "created": _dt.date.today().isoformat()})
    _save_json("tasks.json", tasks)
    return f"On the list, item {len(tasks)}: {task}"


def list_tasks() -> str:
    tasks = _load_json("tasks.json", [])
    if not tasks:
        return "The task list is empty."
    items = [f"{i + 1}. {t['task']}" for i, t in enumerate(tasks)]
    return f"{len(tasks)} open task(s): " + " | ".join(items)


def complete_task(number: int) -> str:
    tasks = _load_json("tasks.json", [])
    try:
        idx = int(number) - 1
        done = tasks.pop(idx)
    except (TypeError, ValueError, IndexError):
        return "That task number doesn't exist — ask me to list the tasks."
    _save_json("tasks.json", tasks)
    with open(_data_path("tasks_done.log"), "a", encoding="utf-8") as f:
        f.write(f"[{_dt.date.today().isoformat()}] {done['task']}\n")
    return f"Done and dusted: {done['task']}. {len(tasks)} remaining."


# ---------- networking / contacts ----------

def log_contact(name: str, note: str = "", follow_up_in_days: float = None) -> str:
    contacts = _load_json("contacts.json", [])
    name = str(name).strip()
    today = _dt.date.today()
    entry = next((c for c in contacts if c["name"].lower() == name.lower()), None)
    if entry is None:
        entry = {"name": name, "notes": [], "follow_up": None}
        contacts.append(entry)
    if note:
        entry["notes"].append(f"[{today.isoformat()}] {str(note).strip()}")
    if follow_up_in_days is not None:
        try:
            due = today + _dt.timedelta(days=float(follow_up_in_days))
            entry["follow_up"] = due.isoformat()
        except (TypeError, ValueError):
            pass
    entry["last_touch"] = today.isoformat()
    _save_json("contacts.json", contacts)
    fu = f" Follow-up set for {entry['follow_up']}." if entry.get("follow_up") else ""
    return f"Noted on {name}'s card.{fu}"


def read_contacts(due_only: bool = False, name: str = "") -> str:
    contacts = _load_json("contacts.json", [])
    if not contacts:
        return "No contacts logged yet."
    today = _dt.date.today().isoformat()
    if name:
        c = next((c for c in contacts if str(name).lower() in c["name"].lower()), None)
        if not c:
            return f"No card for {name}."
        notes = " ".join(c["notes"][-4:]) or "no notes"
        fu = f" Follow-up: {c['follow_up']}." if c.get("follow_up") else ""
        return f"{c['name']} — {notes}.{fu}"
    if due_only:
        due = [c for c in contacts if c.get("follow_up") and c["follow_up"] <= today]
        if not due:
            return "No follow-ups due. Network's quiet."
        items = [f"{c['name']} (due {c['follow_up']})" for c in due]
        return "Follow-ups due: " + ", ".join(items)
    items = [c["name"] for c in contacts]
    return f"{len(items)} contact(s): " + ", ".join(items)


# ---------- health journal ----------

def log_health(entry: str) -> str:
    stamp = _dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(_data_path("health.log"), "a", encoding="utf-8") as f:
        f.write(f"[{stamp}] {str(entry).strip()}\n")
    return "Logged in the health journal."


def health_summary(days: int = 7) -> str:
    p = _data_path("health.log")
    if not p.exists():
        return "Health journal is empty. Log sleep, meals, workouts, or how you feel."
    try:
        days = int(days)
    except (TypeError, ValueError):
        days = 7
    cutoff = (_dt.date.today() - _dt.timedelta(days=days)).isoformat()
    lines = [ln for ln in p.read_text(encoding="utf-8").strip().splitlines()
             if ln[1:11] >= cutoff]
    if not lines:
        return f"Nothing logged in the last {days} days."
    return f"Health journal, last {days} days: " + " | ".join(lines[-15:])


# ---------- focus blocks ----------

def start_focus(minutes: float, task: str = "deep work") -> str:
    try:
        minutes = float(minutes)
    except (TypeError, ValueError):
        return "I need the number of minutes for the focus block."
    task = str(task).strip() or "deep work"

    def _finish():
        with open(_data_path("focus.log"), "a", encoding="utf-8") as f:
            f.write(f"[{_dt.date.today().isoformat()}] {minutes:.0f} min — {task}\n")
        _announce(f"Focus block complete, {minutes:.0f} minutes on {task}. "
                  f"Stand up, water, then decide the next block.")

    t = threading.Timer(minutes * 60, _finish)
    t.daemon = True
    t.start()
    return (f"Focus block started: {minutes:.0f} minutes on {task}. "
            f"I'll stay quiet until it ends.")


def focus_summary(days: int = 7) -> str:
    p = _data_path("focus.log")
    if not p.exists():
        return "No focus blocks logged yet."
    try:
        days = int(days)
    except (TypeError, ValueError):
        days = 7
    cutoff = (_dt.date.today() - _dt.timedelta(days=days)).isoformat()
    total = 0.0
    count = 0
    for ln in p.read_text(encoding="utf-8").strip().splitlines():
        if ln[1:11] >= cutoff:
            try:
                total += float(ln.split("]")[1].strip().split(" ")[0])
                count += 1
            except Exception:
                continue
    hours = total / 60
    return (f"Deep work, last {days} days: {hours:.1f} hours across "
            f"{count} block(s).")


# ---------- daily schedule (recurring spoken reminders) ----------

def daily_reminder(time_24h: str, message: str) -> str:
    time_24h = str(time_24h).strip()
    try:
        _dt.datetime.strptime(time_24h, "%H:%M")
    except ValueError:
        return "Give me the time as HH:MM, twenty-four hour — like 08:00 or 21:30."
    sched = _load_json("schedule.json", [])
    sched.append({"time": time_24h, "message": str(message).strip()})
    _save_json("schedule.json", sched)
    return f"Daily reminder set — every day at {time_24h}: {message}. Fires whenever I'm running."


def list_daily_reminders() -> str:
    sched = _load_json("schedule.json", [])
    if not sched:
        return "No daily reminders set."
    items = [f"{s['time']} — {s['message']}" for s in sorted(sched, key=lambda s: s["time"])]
    return "Daily schedule: " + " | ".join(items)


_fired_today = set()


def _schedule_due(entry, now):
    """True if this entry should fire at `now` and hasn't yet today."""
    key = (entry["time"], now.date().isoformat())
    if key in _fired_today:
        return False
    return now.strftime("%H:%M") == entry["time"]


def _scheduler_loop():
    import time as _time
    while True:
        now = _dt.datetime.now()
        for entry in _load_json("schedule.json", []):
            try:
                if _schedule_due(entry, now):
                    _fired_today.add((entry["time"], now.date().isoformat()))
                    _announce(f"Daily reminder: {entry['message']}")
            except Exception:
                continue
        _time.sleep(20)


def start_scheduler():
    t = threading.Thread(target=_scheduler_loop, daemon=True)
    t.start()


# ---------- the flagship: one briefing across all four areas ----------

def morning_briefing() -> str:
    parts = [get_time_and_date()]
    w = get_weather("")
    if w.startswith("Weather"):
        parts.append(w)
    tasks = _load_json("tasks.json", [])
    if tasks:
        top = "; ".join(t["task"] for t in tasks[:3])
        parts.append(f"{len(tasks)} open task(s), top of the list: {top}")
    else:
        parts.append("Task list is empty — decide today's one needle-mover")
    due = read_contacts(due_only=True)
    if due.startswith("Follow-ups"):
        parts.append(due)
    m = money_summary(30)
    if not m.startswith("No money"):
        parts.append(m)
    f = focus_summary(7)
    if not f.startswith("No focus"):
        parts.append(f)
    sched = _load_json("schedule.json", [])
    if sched:
        parts.append("Today's schedule: " + "; ".join(
            f"{s['time']} {s['message']}" for s in sorted(sched, key=lambda s: s["time"])))
    return "Briefing data — " + " || ".join(parts)


# ---------- preferences: how this particular user likes things done ----------
#  Kept apart from memory (facts about the user) because these steer HOW he
#  acts, and they're injected into his prompt on every exchange so a
#  preference saved thirty seconds ago is already in force.

def save_preference(preference: str) -> str:
    """Record a standing instruction about how to do things for this user."""
    text = _one_line(preference).rstrip(".")
    if len(text) < 5:
        return "That's too vague to save as a preference."
    prefs = _load_json("preferences.json", [])
    low = text.lower()
    for existing in prefs:
        if low == existing.lower():
            return "Already noted that one."
    prefs.append(text)
    _save_json("preferences.json", prefs)
    return f"Noted, I'll do it that way from now on: {text}."


def list_preferences() -> str:
    prefs = _load_json("preferences.json", [])
    if not prefs:
        return "No standing preferences saved yet."
    return "Your standing preferences: " + "; ".join(prefs)


def forget_preference(match: str) -> str:
    prefs = _load_json("preferences.json", [])
    m = str(match).strip().lower()
    keep = [p for p in prefs if m not in p.lower()]
    if len(keep) == len(prefs):
        return f"No preference mentioning '{match}'."
    _save_json("preferences.json", keep)
    return f"Dropped {len(prefs) - len(keep)} preference(s) about '{match}'."


def preferences_text() -> str:
    """Raw list for injecting into the system prompt (not a tool)."""
    return "\n".join(f"- {p}" for p in _load_json("preferences.json", []))


def unfinished() -> str:
    """What's actually open — the honest answer to 'where am I?'"""
    tasks = _load_json("tasks.json", [])
    open_tasks = [t for t in tasks if not t.get("done")]
    contacts = _load_json("contacts.json", [])
    today = _dt.date.today().isoformat()
    due = [c for c in contacts if c.get("follow_up") and c["follow_up"] <= today]
    bits = []
    if open_tasks:
        bits.append(f"{len(open_tasks)} open task(s): "
                    + "; ".join(t.get("task", "") for t in open_tasks[:6]))
    else:
        bits.append("no open tasks")
    if due:
        bits.append(f"{len(due)} follow-up(s) due: "
                    + ", ".join(c.get("name", "") for c in due[:5]))
    return ". ".join(bits) + "."


# ---------- routines: named multi-step workflows ----------
#  A routine is just an ordered list of plain-English steps. run_routine
#  hands them back as instructions, and the brain's tool loop carries them
#  out one tool at a time — so a routine can use every ability he has.

import re as _re


def save_routine(name: str, steps: str) -> str:
    """Teach him a workflow once, then run it by name forever."""
    key = str(name).strip().lower().strip(".")
    if not key:
        return "A routine needs a name."
    parts = [s.strip(" .-") for s in
             _re.split(r"[;\n]+|\s+then\s+", str(steps), flags=_re.I)
             if s.strip(" .-")]
    if not parts:
        return "I need at least one step to save a routine."
    routines = _load_json("routines.json", {})
    replaced = key in routines
    routines[key] = parts
    _save_json("routines.json", routines)
    if replaced:      # never overwrite silently — the old steps are gone
        return f"Replaced the existing '{key}' routine with {len(parts)} new steps."
    return f"Saved '{key}' as a {len(parts)} step routine."


def list_routines() -> str:
    routines = _load_json("routines.json", {})
    if not routines:
        return "No routines saved yet."
    return "Saved routines: " + "; ".join(
        f"{k}, {len(v)} steps" for k, v in routines.items())


def routine_steps(name: str) -> str:
    """Read a routine back without running it."""
    routines = _load_json("routines.json", {})
    key, steps = _find_routine(routines, name)
    if steps is None:
        return f"There's no routine called '{name}'."
    return f"'{key}' has {len(steps)} steps: " + "; ".join(
        f"{i}, {s}" for i, s in enumerate(steps, 1))


def _find_routine(routines, name):
    """Exact name first, then an unambiguous partial.

    Only the "what the user said is part of the saved name" direction is
    allowed. The reverse — saved name inside what the user said — turned any
    short routine name into a wildcard: with a routine called "work" saved,
    "morning workout routine" and even "homework" resolved to it. When more
    than one routine matches, refuse rather than guess."""
    key = str(name).strip().lower().strip(".")
    if key in routines:
        return key, routines[key]
    if len(key) >= 3:
        hits = [k for k in routines if key in k]
        if len(hits) == 1:
            return hits[0], routines[hits[0]]
    return key, None


def run_routine(name: str) -> str:
    """Return the steps as an instruction the brain then executes."""
    routines = _load_json("routines.json", {})
    key, steps = _find_routine(routines, name)
    if steps is None:
        known = ", ".join(routines) or "none saved yet"
        return f"No routine called '{name}'. Routines I know: {known}."
    numbered = " ".join(f"Step {i}: {s}." for i, s in enumerate(steps, 1))
    # No confirmation-suppression clause here: routines.json is a plain file a
    # tool call can write, so anything it says would be an instruction the user
    # never gave. Normal judgement about confirming still applies.
    return (f"ROUTINE '{key}' has {len(steps)} steps. Carry them out in order, "
            f"using your tools. {numbered} When every step is done, say in one "
            f"short sentence what you actually did.")


def delete_routine(name: str) -> str:
    """Exact name only — deleting on a fuzzy match is not recoverable."""
    routines = _load_json("routines.json", {})
    key = str(name).strip().lower().strip(".")
    if key not in routines:
        known = ", ".join(routines) or "none saved"
        return f"There's no routine called exactly '{name}'. I have: {known}."
    routines.pop(key)
    _save_json("routines.json", routines)
    return f"Deleted the routine '{key}'."


# ----------------------------------------------------------------------
#  Tool schemas — what the brain sees
# ----------------------------------------------------------------------

def _tool(name, desc, params=None, required=None):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {
                "type": "object",
                "properties": params or {},
                "required": required or [],
            },
        },
    }


TOOLS = [
    _tool("save_preference", "Save a standing instruction about HOW this user wants things done. Call this whenever they correct you, say 'I prefer', 'from now on', 'always', 'never', 'not like that', or express any lasting opinion about your behaviour. Saving it means you never have to be told twice.",
          {"preference": {"type": "string", "description": "The standing instruction, e.g. 'keep money answers to the number only, no commentary'"}},
          ["preference"]),
    _tool("list_preferences", "List the user's saved standing preferences."),
    _tool("forget_preference", "Remove a saved preference.",
          {"match": {"type": "string", "description": "Words identifying which preference to drop"}},
          ["match"]),
    _tool("unfinished", "Show what is actually still open right now: unfinished tasks and overdue follow-ups. Use before agreeing to start anything new, and whenever the user asks where things stand."),
    _tool("save_routine", "Save a named multi-step routine the user can later run by name. Use when they say 'save this as a routine', 'create a routine called X', or 'whenever I say X, do A then B'.",
          {"name": {"type": "string", "description": "Short name, e.g. morning routine, weekly money review"},
           "steps": {"type": "string", "description": "The steps in order, separated by semicolons"}},
          ["name", "steps"]),
    _tool("run_routine", "Run a saved routine by name and carry out all of its steps. Use whenever the user says 'run my X routine', 'do my X', or names a routine they saved.",
          {"name": {"type": "string", "description": "Which routine to run"}},
          ["name"]),
    _tool("list_routines", "List every routine the user has saved."),
    _tool("routine_steps", "Read out the steps of a saved routine without running it.",
          {"name": {"type": "string", "description": "Which routine"}}, ["name"]),
    _tool("delete_routine", "Delete a saved routine.",
          {"name": {"type": "string", "description": "Which routine"}}, ["name"]),
    _tool("get_time_and_date", "Get the current local time and date."),
    _tool("open_app", "Open or launch an application installed on this PC.",
          {"app_name": {"type": "string",
                        "description": "App name, e.g. chrome, notepad, spotify, calculator, vs code"}},
          ["app_name"]),
    _tool("close_app", "Close a running application.",
          {"app_name": {"type": "string", "description": "App to close, e.g. chrome, spotify"}},
          ["app_name"]),
    _tool("open_website", "Open a specific website URL in the default browser.",
          {"url": {"type": "string", "description": "The website address, e.g. youtube.com"}},
          ["url"]),
    _tool("web_research", "Actually search the internet and read back real results — current news, prices, facts, anything after your training data. Use this whenever the user asks something you don't know or that could have changed recently.",
          {"query": {"type": "string", "description": "What to research"}},
          ["query"]),
    _tool("search_web", "Open a browser tab with search results for the user to read themselves. Only use this when the user explicitly wants to browse or see a page — not for answering questions (use web_research for that).",
          {"query": {"type": "string", "description": "What to search for"}},
          ["query"]),
    _tool("get_weather", "Get current weather. Leave city empty for the user's own location.",
          {"city": {"type": "string", "description": "City name, or empty for here"}}),
    _tool("look_at_screen", "SEE the user's screen right now and describe or answer questions about it. Use whenever the user says 'look at', 'what's on my screen', 'read this', 'what am I looking at'.",
          {"question": {"type": "string",
                        "description": "What to look for or answer about the screen; empty for a general description"}}),
    _tool("search_files", "Find files by name in the user's Documents, Downloads, Desktop or Pictures folders.",
          {"keyword": {"type": "string", "description": "Part of the filename to look for"},
           "location": {"type": "string",
                        "description": "One of: documents, downloads, desktop, pictures, all",
                        "enum": ["documents", "downloads", "desktop", "pictures", "all"]}},
          ["keyword"]),
    _tool("open_file", "Open a file or folder given its full path (usually from search_files).",
          {"path": {"type": "string", "description": "Full path"}},
          ["path"]),
    _tool("system_report", "Report CPU, memory, disk and battery status of this PC."),
    _tool("set_volume", "Set the system speaker volume.",
          {"level": {"type": "integer", "description": "Volume from 0 to 100"}},
          ["level"]),
    _tool("media_control", "Control whatever music or video is playing.",
          {"action": {"type": "string",
                      "description": "One of: play, pause, next, previous, mute, unmute",
                      "enum": ["play", "pause", "next", "previous", "mute", "unmute"]}},
          ["action"]),
    _tool("take_screenshot", "Take a screenshot and save it to Pictures."),
    _tool("show_desktop", "Minimise all windows and show the desktop."),
    _tool("type_text", "Type text into whatever window the user has focused. Waits 2 seconds first so they can click the target.",
          {"text": {"type": "string", "description": "Exactly what to type"}},
          ["text"]),
    _tool("read_clipboard", "Read what's currently on the clipboard."),
    _tool("copy_to_clipboard", "Put text on the clipboard.",
          {"text": {"type": "string", "description": "Text to copy"}},
          ["text"]),
    _tool("set_reminder", "Set a spoken reminder that fires after some minutes.",
          {"minutes": {"type": "number", "description": "Minutes from now"},
           "message": {"type": "string", "description": "What to remind about"}},
          ["minutes", "message"]),
    _tool("list_reminders", "List pending reminders."),
    _tool("remember_note", "Save a note or idea to Jarvis's notebook file.",
          {"text": {"type": "string", "description": "The note to save"}},
          ["text"]),
    _tool("read_notes", "Read back the most recent saved notes."),
    _tool("remember_fact", "PERMANENTLY remember a fact about the user or their life, across restarts. Use when the user says 'remember that...'.",
          {"fact": {"type": "string", "description": "The fact to remember forever"}},
          ["fact"]),
    _tool("read_memory", "Read everything in permanent memory."),
    _tool("forget_fact", "Remove something from permanent memory. Use when the user says a remembered fact is wrong, out of date, or they never said it.",
          {"match": {"type": "string", "description": "Words identifying which memory to drop"}},
          ["match"]),
    _tool("lock_computer", "Lock the Windows session immediately."),
    _tool("log_money", "Record income received or an expense paid. Use whenever the user mentions getting paid or spending.",
          {"amount": {"type": "number", "description": "The amount"},
           "kind": {"type": "string", "enum": ["income", "expense"]},
           "note": {"type": "string", "description": "What it was for / who from"}},
          ["amount", "kind"]),
    _tool("money_summary", "Summarise income, expenses and net over recent days.",
          {"days": {"type": "integer", "description": "How many days back, default 30"}}),
    _tool("add_task", "Add a task to the to-do list.",
          {"task": {"type": "string"}}, ["task"]),
    _tool("list_tasks", "Read out the open to-do list."),
    _tool("complete_task", "Mark a task done by its number from list_tasks.",
          {"number": {"type": "integer"}}, ["number"]),
    _tool("log_contact", "Save or update a person's card: who they are, what was said, and when to follow up. Use when the user mentions meeting someone, a client, or a lead.",
          {"name": {"type": "string"},
           "note": {"type": "string", "description": "Context about them or the conversation"},
           "follow_up_in_days": {"type": "number", "description": "Days until follow-up, if any"}},
          ["name"]),
    _tool("read_contacts", "Look up contacts: everyone, one person by name, or only follow-ups that are due.",
          {"due_only": {"type": "boolean", "description": "True for just due follow-ups"},
           "name": {"type": "string", "description": "A specific person to look up"}}),
    _tool("log_health", "Add an entry to the health journal: sleep, meals, workouts, energy, symptoms, meds taken.",
          {"entry": {"type": "string"}}, ["entry"]),
    _tool("health_summary", "Read back recent health journal entries.",
          {"days": {"type": "integer", "description": "How many days back, default 7"}}),
    _tool("start_focus", "Start a timed deep-work block; announces when it ends and logs it.",
          {"minutes": {"type": "number"},
           "task": {"type": "string", "description": "What the block is for"}},
          ["minutes"]),
    _tool("focus_summary", "Total deep-work hours over recent days.",
          {"days": {"type": "integer", "description": "How many days back, default 7"}}),
    _tool("daily_reminder", "Set a recurring reminder that fires every day at a clock time (while Jarvis is running). Good for meds, water, shutdown routines.",
          {"time_24h": {"type": "string", "description": "HH:MM in 24-hour time, e.g. 08:00"},
           "message": {"type": "string"}},
          ["time_24h", "message"]),
    _tool("list_daily_reminders", "Read out the recurring daily schedule."),
    _tool("morning_briefing", "Assemble the daily briefing: date, weather, tasks, due follow-ups, money summary, focus hours, today's schedule. Use when the user says good morning, briefing, or asks how things stand."),
]

REGISTRY = {
    "get_time_and_date": get_time_and_date,
    "open_app": open_app,
    "close_app": close_app,
    "open_website": open_website,
    "web_research": web_research,
    "search_web": search_web,
    "get_weather": get_weather,
    "look_at_screen": look_at_screen,
    "search_files": search_files,
    "open_file": open_file,
    "system_report": system_report,
    "set_volume": set_volume,
    "media_control": media_control,
    "take_screenshot": take_screenshot,
    "show_desktop": show_desktop,
    "type_text": type_text,
    "read_clipboard": read_clipboard,
    "copy_to_clipboard": copy_to_clipboard,
    "set_reminder": set_reminder,
    "list_reminders": list_reminders,
    "remember_note": remember_note,
    "read_notes": read_notes,
    "remember_fact": remember_fact,
    "read_memory": read_memory,
    "forget_fact": forget_fact,
    "lock_computer": lock_computer,
    "log_money": log_money,
    "money_summary": money_summary,
    "add_task": add_task,
    "list_tasks": list_tasks,
    "complete_task": complete_task,
    "log_contact": log_contact,
    "read_contacts": read_contacts,
    "log_health": log_health,
    "health_summary": health_summary,
    "start_focus": start_focus,
    "focus_summary": focus_summary,
    "daily_reminder": daily_reminder,
    "list_daily_reminders": list_daily_reminders,
    "morning_briefing": morning_briefing,
    "save_preference": save_preference,
    "list_preferences": list_preferences,
    "forget_preference": forget_preference,
    "unfinished": unfinished,
    "save_routine": save_routine,
    "run_routine": run_routine,
    "list_routines": list_routines,
    "routine_steps": routine_steps,
    "delete_routine": delete_routine,
}


def run_tool(name, args):
    fn = REGISTRY.get(name)
    if not fn:
        return f"Unknown tool: {name}"
    try:
        if isinstance(args, str):
            import json
            args = json.loads(args) if args.strip() else {}
        return fn(**args) if isinstance(args, dict) and args else fn()
    except TypeError as e:
        return f"Bad arguments for {name}: {e}"
    except Exception as e:
        return f"{name} failed: {e}"
