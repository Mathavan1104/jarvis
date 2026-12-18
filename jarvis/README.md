# JARVIS v2 — your local voice assistant (Windows)

Say **"Hey Jarvis"**, talk, and he talks back — and actually *does* things on
your PC. Everything runs on your machine. No cloud, no API keys, no fees.

## What's new in v3 — chief-of-staff mode

Jarvis now runs four areas of your life, all stored as plain files in
`./data` that you own and can open in Excel or Notepad anytime:

- **Money** — "log payment received, fifteen thousand, WordPress client" /
  "what did I earn this month?" Income, expenses, net, biggest win.
- **Productivity** — task list ("add task: invoice the client", "what's on
  my list?", "mark two done"), plus timed focus blocks that announce when
  they end and add up ("start a 50 minute focus block on the ebook" →
  "how many deep work hours this week?").
- **Networking** — a voice CRM. "Log contact Arjun, printing business, met
  at the meetup, follow up in five days" — then he surfaces due follow-ups
  in your briefing so leads stop dying quietly.
- **Health** — journal ("log health: slept 7.5 hours, gym done") and
  recurring daily reminders at clock times ("every day at 8 AM remind me
  to take my meds") that speak up while he's running. He tracks and
  reminds; he doesn't play doctor.
- **"Good morning, Jarvis"** → one spoken briefing: date, weather, open
  tasks, due follow-ups, month's money, week's focus hours, today's schedule.
- **He knows who he works for** — `USER_PROFILE` in `config.py` is injected
  into his brain at startup. It's pre-filled for a freelance business;
  edit it to make him yours.

## What's new in v2.2

- **Bigger brain by default: gpt-oss:20b** (21B parameters, mixture-of-experts
  — noticeably smarter reasoning than the old 7B, without a 3x slowdown
  since it only activates ~3.6B parameters per token). Adds ~13 GB to the
  download. Needs roughly 16 GB VRAM to run fully on your GPU; with less,
  Ollama automatically offloads the rest to system RAM — still works, just
  slower rather than broken. If replies feel sluggish, `config.py` has a
  one-line fallback to `qwen2.5:14b` or the original `qwen2.5:7b`, both
  documented right there with their VRAM needs.

## What's new in v2.1

- **He can actually research the internet now** — ask a current-events
  question and `web_research` fetches and reads real results back to him,
  instead of just opening a browser tab (that's still `search_web`, for when
  you want to browse yourself). Works out of the box via free DuckDuckGo
  search, no signup. For noticeably cleaner results, get a free key at
  https://tavily.com (1,000 searches/month free, no card) and paste it into
  `TAVILY_API_KEY` in `config.py` — he auto-upgrades, no code changes needed.

## What's new in v2

- **He starts speaking in ~1 second** — replies stream sentence-by-sentence
  instead of waiting for the whole answer.
- **Interrupt him** — press any key while he's talking to cut him off.
- **He can SEE your screen** — "Jarvis, what's on my screen?" / "read this
  error and tell me what to do" (local vision model, nothing uploaded).
- **Permanent memory** — "remember that my client call is every Monday" and
  he'll still know it next week. Stored in `jarvis_memory.md`.
- **Reminders** — "remind me in 25 minutes to take a break" and he'll speak up.
- **Clipboard + typing** — "read my clipboard", "type out: On my way, give me
  ten minutes" (types into whatever window you click).
- **Weather, close apps, show desktop**, plus everything from v1.
- Every conversation is logged to `jarvis_log.txt`.

## Install — one double-click

1. Unzip this folder anywhere (e.g. `C:\JARVIS`).
2. Double-click **`INSTALL_EVERYTHING.bat`**.
   - If Windows shows a blue "protected your PC" screen: click
     **More info → Run anyway** (normal for downloaded scripts).
3. Wait. It auto-installs Python + Ollama, downloads ~9 GB of AI models
   (one time), puts a **JARVIS** icon on your desktop, and starts him.

Internet dropped mid-download? Run the installer again — it resumes.
**Already installed v1?** Unzip this over the old folder and run
`INSTALL_EVERYTHING.bat` once more; it only fetches what's new.

## Using him

Double-click the **JARVIS** desktop icon. Say "Hey Jarvis", wait for the
chime, speak. He keeps listening ~4 s after answering for follow-ups.
Press any key while he talks to interrupt. Say **"go offline"** to close.

Other modes: `run.bat --ptt` (press Enter to talk) or `run.bat --text` (type).

## Things to try saying

- "What's the news today?" / "What's the price of Bitcoin right now?"
- "What's on my screen right now?"
- "Remember that my GST filing is due on the 20th" → (next week) "when's my GST filing?"
- "Remind me in 30 minutes to follow up with the client"
- "Read my clipboard" / "Copy that to my clipboard"
- "Open Chrome" / "Close Spotify" / "Show the desktop"
- "What's the weather?" / "Weather in Chennai?"
- "Find files called invoice in downloads" → "Open the first one"
- "Set volume to 30" / "Next track" / "Take a screenshot"
- "Type out: Thanks for the call, I'll send the proposal tonight"
- "How's my system doing?" / "Lock the computer"

Plus anything conversational — he's a full LLM, in character.

## Tuning (`config.py`)

- Slow or GPU out of memory → `MODEL = "llama3.2:3b"`
- 12 GB+ GPU, want him smarter → `MODEL = "qwen2.5:14b"`
- Mishears you → `WHISPER_MODEL = "medium"`
- Wake word too eager / too deaf → nudge `WAKE_THRESHOLD`
- Cuts you off mid-sentence → raise `SILENCE_SECONDS` to `1.6`
- His name for you: `USER_TITLE`. Personality: `SYSTEM_PROMPT`.

## If something breaks

- **"Could not reach Ollama"** → open the Ollama app (system tray), retry.
- **Mic not heard** → Windows Settings → Privacy & security → Microphone →
  allow desktop apps. Test with `run.bat --ptt`.
- **Vision says model missing** → in a terminal: `ollama pull qwen2.5vl:3b`.
- **First "look at screen" is slow** → normal; the vision model loads on
  first use, then it's quick.
- **Whisper prints CPU not GPU** → still works, ~2 s slower. Force GPU:
  `.venv\Scripts\activate` then `pip install nvidia-cublas-cu12 nvidia-cudnn-cu12`.
- **Robotic voice** → the Piper voice didn't download; rerun the installer.
- **Anything else** → screenshot it and ask Claude, or open this folder in
  Claude Code and say *"run the installer and fix whatever breaks"*.

## Growing him

Every ability lives in **`hands.py`** as a small self-contained function —
24 of them now. Open this folder in Claude Code and say *"add a tool that
___"*: Google Calendar, smart lights, WhatsApp drafts, n8n webhooks, anything.

**Deliberate safety choice:** there is still no "run any command" tool.
Jarvis can only do what's explicitly listed, so a confused model can't wreck
your system. Keep it that way — specific tools, not blanket access.

## Honest limits

- 7B local model: brilliant butler, not movie-JARVIS. Deep work still
  belongs with Claude; this is hands-free control and quick answers.
- Reminders only fire while Jarvis is running.
- English by default (`language="en"` in `ears.py`; Whisper can do Tamil).
