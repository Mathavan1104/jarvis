"""JARVIS's face — screen presence and the pop-up panel.

Three layers, all click-through and all out of alt-tab:

  - a thin glow round the screen edge, coloured by what he's doing
  - a small always-there pill, so you can see he's alive
  - a panel that SLIDES UP when he wakes, showing the conversation live:
    what he heard, what tools he's running, and what he's saying back

The panel is the point: you should never have to go and find his console.
He surfaces himself when you call him and gets out of the way when done.

Runs on its own thread. If tkinter is unavailable, or anything at all goes
wrong while drawing, the whole module degrades to doing nothing rather than
taking the assistant down with it.
"""

import queue
import threading

STATES = {
    "idle":      ("#1f3a5f", "Idle"),
    "waking":    ("#00b3a4", "Say “Hey Jarvis”"),
    "listening": ("#00c853", "Listening…"),
    "thinking":  ("#ffab00", "Thinking…"),
    "tool":      ("#7c4dff", "Working"),
    "speaking":  ("#2979ff", "Speaking"),
    "learning":  ("#8d6e63", "Learning"),
    "error":     ("#d50000", "Error"),
}

BORDER = 3
_BUSY = {"thinking", "tool", "listening", "speaking"}
TICK_MS = 60


def _linger_ticks():
    """How long the pop-up stays after he's done, from config (seconds)."""
    try:
        import config
        secs = float(getattr(config, "HUD_TIMEOUT_SECONDS", 5))
    except Exception:
        secs = 5.0
    return max(1, int(secs * 1000 / TICK_MS))

_q = queue.Queue()
_started = False


# ---------------------------------------------------------------- public API

def set(state: str, detail: str = ""):      # noqa: A001 - deliberate short name
    """What he's doing now. Safe from any thread, never blocks."""
    if _started:
        _q.put(("state", state, detail))


def user_said(text: str):
    """Show what he heard, so a mishearing is obvious immediately."""
    if _started:
        _q.put(("user", text, ""))


def replied(text: str):
    """Append a sentence of his reply as it's spoken."""
    if _started:
        _q.put(("reply", text, ""))


def start(enabled: bool = True):
    global _started
    if _started or not enabled:
        return
    _started = True
    threading.Thread(target=_run, daemon=True).start()


# ------------------------------------------------------------------ internals

def _click_through(win):
    """Ignore the mouse, stay out of alt-tab, never steal focus (Windows)."""
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        GWL_EXSTYLE = -20
        LAYERED, TRANSPARENT, TOOLWINDOW, NOACTIVATE = 0x80000, 0x20, 0x80, 0x8000000
        cur = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        ctypes.windll.user32.SetWindowLongW(
            hwnd, GWL_EXSTYLE,
            cur | LAYERED | TRANSPARENT | TOOLWINDOW | NOACTIVATE)
    except Exception:
        pass        # cosmetic only


def _run():
    try:
        import math
        import tkinter as tk
    except Exception:
        return

    try:
        BG, FG, DIM = "#0d1117", "#e6edf3", "#8b949e"
        root = tk.Tk()
        root.withdraw()
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        colour = STATES["idle"][0]

        # ---- edge glow -------------------------------------------------
        edges = []
        for w, h, x, y in ((sw, BORDER, 0, 0), (sw, BORDER, 0, sh - BORDER),
                           (BORDER, sh, 0, 0), (BORDER, sh, sw - BORDER, 0)):
            e = tk.Toplevel(root)
            e.overrideredirect(True)
            e.attributes("-topmost", True)
            e.geometry(f"{w}x{h}+{x}+{y}")
            e.configure(bg=colour)
            e.attributes("-alpha", 0.75)
            _click_through(e)
            edges.append(e)

        # ---- status pill: rides with the panel, hidden when he's idle ----
        pill = tk.Toplevel(root)
        pill.overrideredirect(True)
        pill.attributes("-topmost", True)
        pill.attributes("-alpha", 0.0)
        pill.configure(bg=BG)
        pdot = tk.Label(pill, text="●", fg=colour, bg=BG, font=("Segoe UI", 13))
        pdot.pack(side="left", padx=(11, 6), pady=6)
        ptext = tk.Label(pill, text="JARVIS", fg=FG, bg=BG,
                         font=("Segoe UI Semibold", 10))
        ptext.pack(side="left", padx=(0, 14), pady=6)
        pill.update_idletasks()
        pill.geometry(f"+{sw - pill.winfo_width() - 22}+{sh - 108}")
        _click_through(pill)

        # ---- the pop-up panel ------------------------------------------
        PW = min(760, int(sw * 0.62))
        panel = tk.Toplevel(root)
        panel.overrideredirect(True)
        panel.attributes("-topmost", True)
        panel.attributes("-alpha", 0.0)
        panel.configure(bg=BG)

        accent = tk.Frame(panel, bg=colour, height=4)
        accent.pack(fill="x", side="top")

        head = tk.Frame(panel, bg=BG)
        head.pack(fill="x", padx=22, pady=(15, 4))
        dot = tk.Label(head, text="●", fg=colour, bg=BG, font=("Segoe UI", 15))
        dot.pack(side="left", padx=(0, 9))
        status = tk.Label(head, text="Listening…", fg=FG, bg=BG,
                          font=("Segoe UI Semibold", 13))
        status.pack(side="left")

        heard = tk.Label(panel, text="", fg=DIM, bg=BG, wraplength=PW - 48,
                         justify="left", anchor="w",
                         font=("Segoe UI", 11, "italic"))
        heard.pack(fill="x", padx=22, pady=(6, 0))

        answer = tk.Label(panel, text="", fg=FG, bg=BG, wraplength=PW - 48,
                          justify="left", anchor="w", font=("Segoe UI", 12))
        answer.pack(fill="x", padx=22, pady=(8, 18))

        panel_x = (sw - PW) // 2
        hidden_y, shown_y = sh - 120, sh - 260
        panel.geometry(f"{PW}x150+{panel_x}+{hidden_y}")
        _click_through(panel)

        cur = {"state": "idle", "detail": "", "phase": 0.0,
               "vis": 0.0, "want": 0.0, "linger": 0, "reply": ""}

        def tick():
            # drain every pending message, applying each in order
            while True:
                try:
                    kind, a, b = _q.get_nowait()
                except queue.Empty:
                    break

                if kind == "state" and a in STATES:
                    cur["state"], cur["detail"] = a, b
                    col, label = STATES[a]
                    shown = f"{label} {b}".strip() if b else label
                    for wdg in (dot, pdot):
                        wdg.configure(fg=col)
                    accent.configure(bg=col)
                    status.configure(text=shown[:52])
                    ptext.configure(text=f"JARVIS · {shown}"[:44])
                    for e in edges:
                        e.configure(bg=col)

                    if a == "listening":            # a new exchange begins
                        heard.configure(text="")
                        answer.configure(text="")
                        cur["reply"] = ""
                        cur["want"], cur["linger"] = 1.0, 0
                    elif a in ("thinking", "tool", "speaking", "learning"):
                        cur["want"], cur["linger"] = 1.0, 0
                    elif a == "waking":             # done - let it linger
                        if cur["want"] > 0:
                            cur["linger"] = _linger_ticks()

                elif kind == "user":
                    heard.configure(text=f"“{a}”" if a else "")
                    cur["want"], cur["linger"] = 1.0, 0

                elif kind == "reply":
                    cur["reply"] = (cur["reply"] + " " + a).strip()
                    answer.configure(text=cur["reply"][-400:])
                    cur["want"], cur["linger"] = 1.0, 0

            # linger countdown, then retreat
            if cur["linger"] > 0:
                cur["linger"] -= 1
                if cur["linger"] == 0:
                    cur["want"] = 0.0

            # slide + fade toward the wanted visibility; the pill rides along
            # so nothing at all is left on screen once he's finished
            if abs(cur["vis"] - cur["want"]) > 0.005:
                cur["vis"] += (cur["want"] - cur["vis"]) * 0.22
                if cur["vis"] < 0.006:
                    cur["vis"] = 0.0
                y = int(hidden_y + (shown_y - hidden_y) * cur["vis"])
                try:
                    panel.geometry(f"{PW}x150+{panel_x}+{y}")
                    panel.attributes("-alpha", 0.97 * cur["vis"])
                    pill.attributes("-alpha", 0.92 * cur["vis"])
                except Exception:
                    pass

            # breathe the border while busy so idle never looks like working
            if cur["state"] in _BUSY:
                cur["phase"] = (cur["phase"] + 0.13) % (2 * math.pi)
                alpha = 0.5 + 0.32 * (1 + math.sin(cur["phase"])) / 2
            else:
                alpha = 0.34
            for e in edges:
                try:
                    e.attributes("-alpha", alpha)
                except Exception:
                    pass

            root.after(60, tick)

        root.after(60, tick)
        root.mainloop()
    except Exception:
        return
