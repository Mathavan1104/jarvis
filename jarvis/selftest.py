"""Post-install self test. Prints a status board of every component.
Never crashes, always exits 0 — it's informational."""

import sys


def check(name, fn):
    try:
        msg = fn()
        print(f"  [ OK ]  {name}" + (f" — {msg}" if msg else ""))
        return True
    except Exception as e:
        print(f"  [FAIL]  {name} — {str(e)[:90]}")
        return False


def brain():
    import ollama
    import config
    ollama.list()  # raises if server unreachable
    names = []
    try:
        for m in ollama.list().get("models", []) if isinstance(ollama.list(), dict) else ollama.list().models:
            names.append(m.get("model") if isinstance(m, dict) else getattr(m, "model", ""))
    except Exception:
        pass
    if names and not any(config.MODEL in (n or "") for n in names):
        return f"server up, but {config.MODEL} not pulled yet"
    return f"model {config.MODEL}"


def ears():
    import faster_whisper  # noqa: F401
    return "faster-whisper installed (weights download on first run if needed)"


def mic():
    import sounddevice as sd
    d = sd.query_devices(kind="input")
    return f"input device: {d['name'][:40]}"


def wake():
    import openwakeword  # noqa: F401
    return "openWakeWord installed"


def voice():
    from pathlib import Path
    try:
        from piper import PiperVoice
        files = [f for f in (Path(__file__).parent / "voices").glob("*.onnx")
                 if f.stat().st_size > 1_000_000]
        if files:
            PiperVoice.load(str(files[0]))   # really load it, don't just look
            return "Piper neural voice loads OK"
        return "voice file missing/corrupt -> will auto re-download on first run, else Windows TTS"
    except Exception:
        import pyttsx3  # noqa: F401
        return "Windows TTS fallback"


def hands_check():
    import hands
    return f"{len(hands.TOOLS)} tools registered"


print()
print("  ------------- JARVIS SELF TEST -------------")
ok_brain = check("Brain (Ollama)", brain)
check("Ears (speech-to-text)", ears)
ok_mic = check("Microphone", mic)
w = check("Wake word", wake)
check("Voice", voice)
check("Hands (tools)", hands_check)
print("  --------------------------------------------")
if not ok_brain:
    print("  Brain issue: open the Ollama app (system tray), then run again.")
if not ok_mic:
    print("  Mic issue: Windows Settings > Privacy > Microphone > allow apps.")
if not w:
    print("  No wake word? He falls back to push-to-talk automatically.")
print()
sys.exit(0)
