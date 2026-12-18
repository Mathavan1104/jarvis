"""Direct commands — executed without asking the model.

A 7B model is unreliable at the easy things: told "open YouTube" it will
sometimes call open_website and sometimes just *say* "Opening YouTube" while
doing nothing. Pushing back helps, but it can refuse twice and win.

So plain imperatives never reach the model at all. They are matched here and
run straight away, which is both reliable and instant — no generation round
trip on top of an already slow CPU transcription.

Only unambiguous phrasings are matched. Anything with room for doubt falls
through to the model, which is still the right tool for real conversation.
"""

import re

# Sites people name without a domain. Anything containing a dot is treated as
# a URL too, so "open bbc.co.uk" works without being listed.
SITES = {
    "youtube": "youtube.com", "yt": "youtube.com",
    "google": "google.com", "gmail": "mail.google.com",
    "github": "github.com", "reddit": "reddit.com",
    "facebook": "facebook.com", "instagram": "instagram.com",
    "twitter": "twitter.com", "x": "x.com",
    "whatsapp": "web.whatsapp.com", "netflix": "netflix.com",
    "amazon": "amazon.in", "flipkart": "flipkart.com",
    "linkedin": "linkedin.com", "chatgpt": "chatgpt.com",
    "claude": "claude.ai", "maps": "maps.google.com",
    "drive": "drive.google.com", "spotify web": "open.spotify.com",
}

_FILLER = r"(?:please\s+|can you\s+|could you\s+|jarvis[,\s]+)*"
_TAIL = r"(?:\s+(?:for me|please|now))*[.!?]*$"


def _clean(target: str) -> str:
    t = target.strip().strip(".!?,").lower()
    t = re.sub(r"^(?:the|a|an|up)\s+", "", t)
    # "youtube in chrome" / "spotify on my pc" -> drop the trailing clause
    t = re.sub(r"\s+(?:in|on|using|with)\s+[\w\s]+$", "", t)
    return t.strip()


def match(text: str):
    """Return (tool_name, args) for a clear command, else None."""
    if not text:
        return None
    t = text.strip()
    low = re.sub(r"\s+", " ", t.lower()).strip()

    m = re.match(_FILLER + r"(?:open|launch|start|bring up|pull up|go to)\s+(.+?)"
                 + _TAIL, low)
    if m:
        target = _clean(m.group(1))
        if not target:
            return None
        if target in SITES:
            return "open_website", {"url": SITES[target]}
        if re.search(r"\.[a-z]{2,}", target) or target.startswith("www"):
            return "open_website", {"url": target}
        return "open_app", {"app_name": target}

    m = re.match(_FILLER + r"(?:close|quit|kill|exit)\s+(.+?)" + _TAIL, low)
    if m:
        target = _clean(m.group(1))
        if target and target not in ("this", "that", "it"):
            return "close_app", {"app_name": target}

    m = re.match(_FILLER + r"(?:set\s+)?volume\s+(?:to\s+)?(\d{1,3})" + _TAIL, low)
    if m:
        return "set_volume", {"level": int(m.group(1))}

    if re.match(_FILLER + r"(?:take\s+a\s+)?screenshot" + _TAIL, low):
        return "take_screenshot", {}

    if re.match(_FILLER + r"lock\s+(?:the\s+)?(?:computer|pc|screen|laptop)" + _TAIL, low):
        return "lock_computer", {}

    if re.match(_FILLER + r"show\s+(?:the\s+)?desktop" + _TAIL, low):
        return "show_desktop", {}

    m = re.match(_FILLER + r"(next|previous|pause|play|stop)\s*(?:track|song)?" + _TAIL, low)
    if m:
        word = m.group(1)
        action = {"next": "next", "previous": "previous", "pause": "playpause",
                  "play": "playpause", "stop": "playpause"}[word]
        return "media_control", {"action": action}

    return None
