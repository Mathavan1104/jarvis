"""
JARVIS — a local, private voice assistant.

Run:
  python jarvis.py             wake-word mode: say "Hey Jarvis", then talk
  python jarvis.py --ptt       push-to-talk: press Enter, then talk
  python jarvis.py --text      type instead of talk (great for testing)
  python jarvis.py --mictest   check the microphone: device list + live levels

While he's speaking, press any key to cut him off.
Say or type "go offline" / "shut down" / "goodbye" to quit.
"""

import os
# scipy/scikit-learn (via openWakeWord) load the Intel Fortran runtime, which
# installs a console-control handler that ABORTS the whole process on any
# window-close / logoff / Ctrl event with "forrtl: error (200)" and no Python
# traceback. Disable that handler so console events reach Python normally.
# Must be set before numpy/scipy are imported below.
os.environ.setdefault("FOR_DISABLE_CONSOLE_CTRL_HANDLER", "1")

import sys
import time

import config
import hands
import hud
from brain import Brain
from voice import Voice

QUIT_PHRASES = ("go offline", "shut down", "power down", "goodbye jarvis")
QUIT_EXACT = {"exit", "quit", "goodbye", "bye", "stop"}


def mic_test():
    """Show every audio device, then 10 seconds of live mic levels."""
    import queue as q_
    import numpy as np  # noqa: F401
    import sounddevice as sd
    from ears import SAMPLE_RATE, BLOCK, _rms, Mixer, mic_channels

    print("\nAll audio devices (inputs have 'in' channels > 0):\n")
    print(sd.query_devices())
    dev = getattr(config, "MIC_DEVICE", None)
    try:
        d = sd.query_devices(dev if dev is not None else None, kind="input")
        print(f"\nUsing input: {d['name']}")
    except Exception as e:
        print(f"\nNo usable input device: {e}")
        print("Fix the mic in Windows sound settings, then run this again.")
        return

    print("\nSpeak normally for 10 seconds - the bars should jump when you talk:\n")
    qq = q_.Queue()

    def cb(indata, frames, t, status):
        qq.put(indata.copy())

    mono = Mixer()
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=mic_channels(dev),
                        dtype="int16", blocksize=BLOCK, callback=cb, device=dev):
        t0 = time.time()
        while time.time() - t0 < 10:
            level = 0.0
            for _ in range(4):                     # ~0.3 s per bar
                level = max(level, _rms(mono(qq.get())))
            bars = int(min(level, 3000) / 60)
            print(f"  {'#' * bars}{'.' if bars == 0 else ''}  {level:6.0f}")
    print("\nIf the bars never moved: Windows Settings > Privacy & security >")
    print("Microphone > allow desktop apps. If the wrong device was used, set")
    print("MIC_DEVICE = <number from the list above> in config.py")


def wants_to_quit(text: str) -> bool:
    low = text.lower().strip().rstrip(".!")
    return low in QUIT_EXACT or any(p in low for p in QUIT_PHRASES)


def key_pressed() -> bool:
    """True if the user hit a key (Windows console). Consumes the keys."""
    try:
        import msvcrt
        hit = False
        while msvcrt.kbhit():
            msvcrt.getch()
            hit = True
        return hit
    except Exception:
        return False


def chime():
    try:
        import numpy as np
        import sounddevice as sd
        t = np.linspace(0, 0.12, int(16000 * 0.12), False)
        tone = (0.22 * np.sin(2 * np.pi * 950 * t) * np.exp(-t * 16)).astype(np.float32)
        sd.play(tone, 16000)
        sd.wait()
    except Exception:
        pass


def main():
    if "--mictest" in sys.argv:
        mic_test()
        return
    text_mode = "--text" in sys.argv
    ptt = "--ptt" in sys.argv
    mic = getattr(config, "MIC_DEVICE", None)

    print("=" * 50)
    print("   J A R V I S   -   local, private, yours")
    print("=" * 50)

    hud.start(getattr(config, "SHOW_HUD", True))
    hud.set("thinking", "starting up")

    brain = Brain()
    voice = Voice()
    hands.set_speaker(voice.enqueue)   # lets reminders speak out loud
    hands.start_scheduler()            # fires daily reminders while running

    ears = None
    waker = None
    if not text_mode:
        from ears import Ears, WakeWord
        ears = Ears(config.WHISPER_MODEL, config.SILENCE_SECONDS, device=mic)
        if not ptt:
            try:
                print("[wake]  loading wake-word model ...")
                waker = WakeWord(config.WAKE_THRESHOLD, device=mic)
                print('\n  Say "Hey Jarvis" to begin. Press any key while he')
                print("  talks to cut him off.  (Ctrl+C to stop)\n")
            except Exception as e:
                print(f"[wake]  wake word unavailable ({e}) -> push-to-talk mode")
                ptt = True
        if ptt:
            print("\n  Push-to-talk: press Enter, then speak.  (Ctrl+C to stop)\n")

    voice.say(f"Online and ready, {config.USER_TITLE}.")

    def handle(user: str) -> bool:
        """Process one utterance. Returns False when it's time to quit."""
        print(f"  You:    {user}")
        hud.user_said(user)
        if wants_to_quit(user):
            voice.say(f"Going offline. Goodbye, {config.USER_TITLE}.")
            return False
        key_pressed()  # clear any stray keypresses
        hud.set("thinking")
        print("  Jarvis: ", end="", flush=True)

        def on_sentence(s):
            print(s, end=" ", flush=True)
            hud.set("speaking")
            hud.replied(s)
            voice.enqueue(s)

        brain.think(user, on_sentence=on_sentence, interrupt_check=key_pressed)
        print()
        voice.wait(interrupt_check=key_pressed)
        hud.set("waking")
        time.sleep(0.15)   # let the speakers go quiet before the mic opens
        return True

    try:
        while True:
          # One bad utterance shouldn't end the session: anything unexpected is
          # reported and he goes back to listening instead of dying silently.
          try:
            if text_mode:
                user = input("  You: ").strip()
                if not user:
                    continue
                if not handle(user):
                    break

            elif waker and not ptt:
                hud.set("waking")
                waker.wait()            # blocks until "Hey Jarvis"
                chime()
                hud.set("listening")
                print("  ... listening ...")
                user = ears.listen(wait_for_speech=6)
                if not user:
                    hud.set("waking")
                    print("  (heard nothing, going back to sleep)\n")
                    continue
                if not handle(user):
                    break
                # follow-up window: keep talking without re-waking
                while True:
                    follow = ears.listen(wait_for_speech=config.FOLLOWUP_WINDOW)
                    if not follow:
                        print('  (back to sleep - say "Hey Jarvis" to wake)\n')
                        break
                    if not handle(follow):
                        return

            else:   # push-to-talk
                input("  [Enter to talk] ")
                chime()
                print("  ... listening ...")
                user = ears.listen(wait_for_speech=6)
                if not user:
                    print("  (heard nothing)\n")
                    continue
                if not handle(user):
                    break

          except KeyboardInterrupt:
                raise
          except Exception:
                import traceback
                print("\n  [error] something went wrong - still listening:\n")
                traceback.print_exc()
                try:
                    voice.say("I ran into an error there, but I'm still here.")
                except Exception:
                    pass

    except KeyboardInterrupt:
        print("\n  [interrupted]")
        try:
            voice.say("Goodbye.")
        except Exception:
            pass


if __name__ == "__main__":
    main()
