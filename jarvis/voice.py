"""
JARVIS's voice, v2.

- Runs on a background thread with a queue, so the brain can keep
  generating while earlier sentences are already being spoken.
- stop() cuts him off mid-sentence (used for keyboard interrupt).
- Triple fallback: Piper neural voice -> Windows TTS -> silent print,
  so a broken audio setup never crashes the whole assistant.
"""

import io
import queue as _q
import threading
import time
import wave
from pathlib import Path

VOICES_DIR = Path(__file__).parent / "voices"


class Voice:
    def __init__(self):
        self.mode = "silent"
        self._piper = None
        self._pyttsx = None          # created lazily inside the worker thread
        try:
            self._piper = self._load_piper(allow_repair=True)
            self.mode = "piper"
        except Exception as e:
            try:
                import pyttsx3  # noqa: F401 - just checking availability
                self.mode = "pyttsx3"
                print(f"[voice] Piper unavailable ({e}) -> Windows TTS fallback")
            except Exception:
                self.mode = "silent"
                print(f"[voice] No TTS available ({e}) -> text only")

        self._queue = _q.Queue()
        self._playing = False
        worker = threading.Thread(target=self._worker, daemon=True)
        worker.start()

    def _load_piper(self, allow_repair=False):
        """Load the neural voice; if the file is corrupt (e.g. a rate-limited
        download saved junk), delete it, re-download once, and retry."""
        from piper import PiperVoice
        onnx_files = [f for f in sorted(VOICES_DIR.glob("*.onnx"))
                      if f.stat().st_size > 1_000_000]   # junk pages are tiny
        bad = [f for f in sorted(VOICES_DIR.glob("*.onnx"))
               if f.stat().st_size <= 1_000_000]
        try:
            if not onnx_files:
                raise FileNotFoundError("no valid .onnx voice in ./voices")
            v = PiperVoice.load(str(onnx_files[0]))
            print(f"[voice] Piper ready: {onnx_files[0].name}")
            return v
        except Exception:
            if not allow_repair:
                raise
            print("[voice] voice file corrupt or missing - re-downloading it once...")
            import subprocess
            import sys
            for f in bad + onnx_files:
                for p in (f, f.with_suffix(".onnx.json")):
                    try:
                        p.unlink()
                    except Exception:
                        pass
            VOICES_DIR.mkdir(exist_ok=True)
            subprocess.run(
                [sys.executable, "-m", "piper.download_voices", "en_GB-alan-medium"],
                cwd=str(VOICES_DIR), timeout=180,
                capture_output=True)
            return self._load_piper(allow_repair=False)

    # ------------------------------------------------------------------
    #  Public API
    # ------------------------------------------------------------------
    def enqueue(self, text: str):
        """Queue a chunk of speech; returns immediately."""
        text = (text or "").strip()
        if text:
            self._queue.put(text)

    def say(self, text: str):
        """Speak and block until finished."""
        self.enqueue(text)
        self.wait()

    def busy(self) -> bool:
        return self._playing or not self._queue.empty()

    def stop(self):
        """Cut him off: drop queued speech and stop current playback."""
        try:
            while True:
                self._queue.get_nowait()
        except _q.Empty:
            pass
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass

    def wait(self, interrupt_check=None) -> bool:
        """Block until speech finishes. Returns False if interrupted."""
        while self.busy():
            if interrupt_check and interrupt_check():
                self.stop()
                print("  [interrupted]")
                return False
            time.sleep(0.05)
        return True

    # ------------------------------------------------------------------
    #  Worker
    # ------------------------------------------------------------------
    def _worker(self):
        while True:
            text = self._queue.get()
            self._playing = True
            try:
                self._speak_now(text)
            except Exception as e:
                print(f"[voice] error: {e}")
            finally:
                self._playing = False

    def _speak_now(self, text: str):
        if self.mode == "piper":
            self._speak_piper(text)
        elif self.mode == "pyttsx3":
            self._speak_pyttsx(text)
        else:
            print(f"  (voice muted) {text}")

    def _speak_piper(self, text: str):
        import numpy as np
        import sounddevice as sd

        buf = io.BytesIO()
        wav_out = wave.open(buf, "wb")
        try:
            if hasattr(self._piper, "synthesize_wav"):   # newer piper
                self._piper.synthesize_wav(text, wav_out)
            else:                                        # older piper-tts
                self._piper.synthesize(text, wav_out)
        finally:
            try:
                wav_out.close()
            except Exception:
                pass

        buf.seek(0)
        with wave.open(buf, "rb") as wf:
            rate = wf.getframerate()
            channels = wf.getnchannels()
            frames = wf.readframes(wf.getnframes())
        audio = np.frombuffer(frames, dtype=np.int16)
        if channels > 1:
            audio = audio.reshape(-1, channels)
        sd.play(audio, rate)
        sd.wait()   # unblocks immediately if stop() calls sd.stop()

    def _speak_pyttsx(self, text: str):
        # pyttsx3 must be created and used on the same thread
        if self._pyttsx is None:
            import pyttsx3
            eng = pyttsx3.init()
            eng.setProperty("rate", 180)
            try:
                for v in eng.getProperty("voices"):
                    ident = ((v.id or "") + " " + (v.name or "")).lower()
                    if any(k in ident for k in ("george", "ryan", "en-gb", "david")):
                        eng.setProperty("voice", v.id)
                        break
            except Exception:
                pass
            self._pyttsx = eng
        self._pyttsx.say(text)
        self._pyttsx.runAndWait()
