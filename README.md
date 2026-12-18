# JARVIS — a fully local voice assistant for Windows

Say **"Hey Jarvis"**, talk, and he talks back — and actually *does* things on
your PC. Everything runs on your own machine through [Ollama](https://ollama.com):
no cloud, no API keys, no subscription.

He can control apps, read your screen (local vision model), remember things
across sessions, set reminders, research the web, and run a lightweight
"chief-of-staff" mode that tracks money, tasks, contacts and health as plain
files in `./data` that you own.

## Install

1. Clone or download this repository.
2. Double-click **`jarvis/INSTALL_EVERYTHING.bat`**. It installs Python and
   Ollama, downloads the local AI models, and puts a **JARVIS** icon on your
   desktop.
3. Double-click the desktop icon, say *"Hey Jarvis"*, and talk.

The spoken-voice model (`en_GB-alan-medium.onnx`, ~60 MB) is **not** in this
repo — the installer downloads it for you.

**Full documentation, every voice command, tuning and troubleshooting:**
see [`jarvis/README.md`](jarvis/README.md).

## How it's built

Every ability is a small, self-contained function in `jarvis/hands.py`, and
there is deliberately **no** "run any arbitrary command" tool — Jarvis can only
do what's explicitly listed, so a confused model can't damage your system.

## License

[MIT](LICENSE).
