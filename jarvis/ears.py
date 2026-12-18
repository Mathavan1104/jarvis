"""
JARVIS's ears — microphone in, text out.

- Ears.listen()   records until you stop talking, then transcribes (faster-whisper)
- WakeWord.wait() blocks until it hears "Hey Jarvis" (openWakeWord)

Whisper tries your GPU first and quietly falls back to CPU if CUDA
libraries aren't set up — see README troubleshooting to enable GPU.
"""

import queue
import time

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16000
BLOCK = 1280          # 80 ms per block at 16 kHz


def _rms(block) -> float:
    return float(np.sqrt(np.mean(block.astype(np.float32) ** 2)))


def mic_channels(device=None) -> int:
    """How many channels to open the mic with.

    Laptop mic arrays (Intel Smart Sound in particular) hand back a nearly
    silent stream when you ask them for a single channel, so we open every
    channel they offer and mix down ourselves."""
    try:
        info = sd.query_devices(device if device is not None else None, kind="input")
        return max(1, min(int(info["max_input_channels"]), 4))
    except Exception:
        return 1


class Mixer:
    """Folds a multi-channel block down to the mono int16 the models expect.

    Arrays commonly expose channels that are wired to nothing and sit at
    digital zero; averaging those in would just halve the volume, so the
    live channels are worked out once from the first real block and kept."""

    def __init__(self):
        self.live = None

    def __call__(self, block):
        if block.ndim == 1:
            return block
        if block.shape[1] == 1:
            return block.reshape(-1)
        if self.live is None:
            levels = [_rms(block[:, c]) for c in range(block.shape[1])]
            loudest = max(levels)
            if loudest > 2.0:      # a dead channel reads ~1, a live one far more
                self.live = [c for c, l in enumerate(levels)
                             if l > max(2.0, loudest * 0.1)]
        cols = self.live if self.live else list(range(block.shape[1]))
        mixed = block[:, cols].astype(np.float32).mean(axis=1)
        return np.rint(mixed).astype(np.int16)   # round, don't truncate quiet audio


class Ears:
    def __init__(self, whisper_model="small", silence_seconds=1.2, device=None):
        self.silence_seconds = silence_seconds
        # the microphone; kept separate from where whisper runs, since
        # overwriting one with the other made the mic unopenable
        self.device = device
        self.channels = mic_channels(device)
        print(f"[ears]  loading whisper '{whisper_model}' (first run downloads it) ...")
        from faster_whisper import WhisperModel

        def _load(dev, ctype):
            """Build the model AND prove it can decode.

            A CUDA model constructs happily even when cuBLAS/cuDNN are missing;
            it only dies on the first real transcription — which used to take
            the whole assistant down the moment the wake word fired. Decoding a
            second of silence here forces that failure to surface now, while
            there's still a CPU fallback to take."""
            m = WhisperModel(whisper_model, device=dev, compute_type=ctype)
            warmup = np.zeros(SAMPLE_RATE, dtype=np.float32)
            list(m.transcribe(warmup, language="en", beam_size=1)[0])
            return m

        try:
            self.stt = _load("cuda", "float16")
            self.compute = "GPU"
        except Exception as e:
            print(f"[ears]  GPU unusable ({str(e)[:70]}) -> using CPU")
            self.stt = _load("cpu", "int8")
            self.compute = "CPU"
        print(f"[ears]  whisper ready on {self.compute}")

    def record_command(self, wait_for_speech=7.0, max_seconds=25.0):
        """Record from the mic. Starts on speech, stops after trailing silence.
        Returns int16 numpy audio, or None if nothing was said."""
        q = queue.Queue()

        def cb(indata, frames, t, status):
            q.put(indata.copy())

        audio = []
        mono = Mixer()
        with sd.InputStream(samplerate=SAMPLE_RATE, channels=self.channels,
                            dtype="int16", blocksize=BLOCK, callback=cb,
                            device=self.device):
            # ~0.4 s of ambient noise to set the threshold
            ambient = [_rms(mono(q.get())) for _ in range(5)]
            threshold = max(float(np.median(ambient)) * 3.5, 120.0)

            started = False
            silent_blocks = 0
            need_silent = max(3, int(self.silence_seconds / 0.08))
            t0 = time.time()

            while True:
                block = mono(q.get())
                level = _rms(block)
                if not started:
                    if level > threshold:
                        started = True
                        audio.append(block)
                    elif time.time() - t0 > wait_for_speech:
                        return None
                else:
                    audio.append(block)
                    silent_blocks = silent_blocks + 1 if level < threshold else 0
                    if silent_blocks >= need_silent:
                        break
                    if time.time() - t0 > max_seconds:
                        break
        return np.concatenate(audio) if audio else None

    def transcribe(self, audio_i16) -> str:
        samples = audio_i16.astype(np.float32).flatten() / 32768.0
        segments, _info = self.stt.transcribe(
            samples, language="en", beam_size=1, vad_filter=True
        )
        return " ".join(s.text.strip() for s in segments).strip()

    def listen(self, wait_for_speech=7.0) -> str:
        audio = self.record_command(wait_for_speech=wait_for_speech)
        if audio is None or len(audio) < SAMPLE_RATE * 0.3:
            return ""
        return self.transcribe(audio)


class WakeWord:
    """Always-on listener for 'Hey Jarvis' (runs fully offline)."""

    def __init__(self, threshold=0.5, device=None):
        from openwakeword.model import Model
        try:
            # no-op if models are already downloaded (setup does this)
            from openwakeword.utils import download_models
            download_models()
        except Exception:
            pass
        self.model = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
        self.threshold = threshold
        self.device = device
        self.channels = mic_channels(device)

    def wait(self):
        """Blocks until 'Hey Jarvis' is heard. While waiting, prints
        feedback so a non-trigger is never a mystery: near-miss scores,
        or a warning if the mic appears silent."""
        q = queue.Queue()

        def cb(indata, frames, t, status):
            q.put(indata.copy())

        last_report = time.time()
        window_best = 0.0
        window_level = 0.0
        warned_silent = False

        mono = Mixer()
        with sd.InputStream(samplerate=SAMPLE_RATE, channels=self.channels,
                            dtype="int16", blocksize=BLOCK, callback=cb,
                            device=self.device):
            self.model.reset()
            while True:
                chunk = mono(q.get()).flatten()
                window_level = max(window_level, _rms(chunk))
                scores = self.model.predict(chunk)
                s = max(scores.values()) if scores else 0.0
                window_best = max(window_best, s)
                if s > self.threshold:
                    return
                now = time.time()
                if now - last_report > 4:
                    if window_best > 0.2:
                        print(f"  [wake] nearly heard it - score {window_best:.2f}, "
                              f"need {self.threshold:.2f}. Say 'Hey Jarvis' a touch "
                              f"clearer, or lower WAKE_THRESHOLD in config.py")
                    elif window_level < 30 and not warned_silent:
                        print("  [wake] the mic looks silent - run:  run.bat --mictest")
                        warned_silent = True
                    window_best = 0.0
                    window_level = 0.0
                    last_report = now
