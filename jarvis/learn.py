"""Passive learning — Jarvis notices what's worth keeping.

`remember_fact` only fires when the user explicitly says "remember that".
This module watches ordinary conversation instead: after each exchange it
asks the model whether anything durable was revealed, and quietly appends
what it finds to jarvis_memory.md, which is loaded into his system prompt
at every startup.

It runs on a daemon thread AFTER the reply has already been spoken, so it
never adds latency to a conversation, and a failure here is silent by
design — losing a fact is annoying, crashing the assistant is not.
"""

import re
import threading
from difflib import SequenceMatcher
from pathlib import Path

import ollama

import config

_HERE = Path(__file__).parent
MEMORY_FILE = _HERE / "jarvis_memory.md"

# Exchanges shorter than this are greetings and acknowledgements, not facts.
_MIN_CHARS = 12

_INSTRUCTION = """You maintain the long-term memory of a personal assistant.

Below is one exchange between the assistant and the person it works for.
Extract only DURABLE facts about that person — things still true next month
and useful to recall later.

There are two kinds worth keeping, and you must label which:

FACT: something true about them or their world — habits, deadlines, recurring
commitments, people and the relationship, tools and businesses, goals,
constraints, health routines.

PREF: a standing instruction about how the assistant should behave, said
outright or implied by a correction. Anything phrased as "always", "never",
"from now on", "I prefer", "don't do that", "shorter", "stop asking" is a PREF.

NOT worth keeping: anything the assistant said about itself, one-off
questions, small talk, weather, the current time, anything already obvious,
and anything you are guessing rather than were told.

Reply with at most two lines, each starting "FACT: " or "PREF: ".
Write facts in the third person, e.g. "FACT: Files GST on the 20th".
Write preferences as an instruction, e.g. "PREF: Keep money answers to the
number, no commentary".
If there is nothing durable here, reply with exactly: NONE"""


_STOP = {"a", "an", "the", "of", "on", "in", "at", "to", "for", "and", "is",
         "are", "his", "her", "their", "them", "they", "he", "she", "it",
         "each", "every", "user", "users"}


def _normalise(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", text.lower()).strip()


def _keywords(text: str):
    """Significant words, clipped so 'month' and 'monthly' agree.

    Digits are kept whatever their length: "8 AM" and "10 PM" are different
    facts, and dropping the number would silently merge them."""
    return {w[:5] for w in _normalise(text).split()
            if w not in _STOP and (len(w) > 2 or w.isdigit())}


def _digits(text: str):
    return set(re.findall(r"\d+", text))


def _overlap(a: str, b: str) -> float:
    ka, kb = _keywords(a), _keywords(b)
    if not ka or not kb:
        return 0.0
    return len(ka & kb) / len(ka | kb)


def _existing_facts():
    if not MEMORY_FILE.exists():
        return []
    return [ln.lstrip("-* ").strip()
            for ln in MEMORY_FILE.read_text(encoding="utf-8").splitlines()
            if ln.strip()]


def _is_new(fact: str, known) -> bool:
    """Reject near-duplicates so memory doesn't fill with restatements.

    Substring matching alone isn't enough — the model rephrases, so "every
    month" and "each month" would both be stored. Compare loosely instead."""
    n = _normalise(fact)
    if len(n) < 8:
        return False
    for k in known:
        kn = _normalise(k)
        # Different numbers mean genuinely different facts — 8 AM and 10 PM
        # read as near-identical text, so check this before any similarity.
        if _digits(fact) != _digits(k):
            continue
        if n == kn or n in kn or kn in n:
            return False
        if SequenceMatcher(None, n, kn).ratio() > 0.85:
            return False
        if _overlap(fact, k) > 0.65:     # same fact, reworded
            return False
    return True


def _extract(user_text: str, reply_text: str):
    reply = ollama.chat(
        model=config.MODEL,
        messages=[
            {"role": "system", "content": _INSTRUCTION},
            {"role": "user",
             "content": f"User said: {user_text}\n\nAssistant replied: {reply_text}"},
        ],
        stream=False,
    )
    msg = reply.get("message") if isinstance(reply, dict) else getattr(reply, "message", None)
    content = (msg.get("content") if isinstance(msg, dict)
               else getattr(msg, "content", "")) or ""
    if "NONE" in content.upper()[:40]:
        return []
    out = []
    for line in content.splitlines():
        line = line.strip().lstrip("-*• ").strip()
        # the model sometimes narrates instead of listing; skip those
        if not line or line.endswith(":") or len(line) > 160:
            continue
        upper = line.upper()
        if upper.startswith("PREF:"):
            out.append(("pref", line[5:].strip()))
        elif upper.startswith("FACT:"):
            out.append(("fact", line[5:].strip()))
    return out[:2]


def _run(user_text: str, reply_text: str):
    try:
        import hud
        hud.set("learning", "reviewing that exchange")
        items = _extract(user_text, reply_text)
        if not items:
            return
        noted = []

        facts = [t for kind, t in items if kind == "fact"]
        if facts:
            known = _existing_facts()
            fresh = []
            for f in facts:
                if _is_new(f, known):
                    fresh.append(f)
                    known.append(f)
            if fresh:
                with open(MEMORY_FILE, "a", encoding="utf-8") as fh:
                    for f in fresh:
                        fh.write(f"- {f}\n")
                noted += fresh

        # Preferences are deliberately NOT written here. A preference goes into
        # the system prompt as a standing instruction about how to behave, so
        # writing one without the user saying so turns a guess — or a sentence
        # the model read off a web page — into a permanent order. They are only
        # surfaced; save_preference still fires when the user actually asks.
        prefs = [t for kind, t in items if kind == "pref"]
        if prefs:
            print(f"\n        [noticed] you may want: "
                  f"{' | '.join(prefs)}  (say \"remember that\" to keep it)")

        if noted:
            print(f"\n        [learned] {' | '.join(noted)}")
    except Exception:
        pass          # never let learning disturb the conversation
    finally:
        try:
            import hud
            hud.set("waking")      # hand the display back to the main loop
        except Exception:
            pass


def remember_async(user_text: str, reply_text: str):
    """Fire-and-forget: look for durable facts without blocking the reply."""
    if not getattr(config, "AUTO_LEARN", True):
        return
    if len(user_text.strip()) < _MIN_CHARS or not reply_text.strip():
        return
    threading.Thread(target=_run, args=(user_text, reply_text),
                     daemon=True).start()
