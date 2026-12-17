# Freefall buddy for Windows

A voice assistant that sees your screen and acts on it. Say **"Jarvis"**, ask for something
("open Teams and go to Sai's chat", "scroll down", "how are you?"), and a glowing orb appears,
talks back, and clicks and types for you.

Built on [Freefall](https://github.com/walidboulanouar/freefall) (MIT licence, see
`LICENSE-freefall.txt`), with Windows changes: an always-on mode, Sarvam speech in Indian languages,
memory, per-app tips, and the orb companion (`buddy.py`). This is a modified build, not an
official Freefall release.

## What the keys are for

| Key | What it does | Without it |
|---|---|---|
| **Anthropic** (console.anthropic.com) | The brain: looks at the screen and decides what to do. Every step sends a screenshot, so it costs a little per use | **Required**, or another AI provider (path C) |
| **Sarvam AI** (dashboard.sarvam.ai) | Hearing (English + Indian languages) and a natural voice | Optional: free on-device English hearing and the built-in Windows voice (path B) |

Everyone needs: Windows 10 or 11, a microphone, speakers or headphones (headphones work best), and
[Python 3.12 or 3.13](https://www.python.org/downloads/windows/) with **"Add python.exe to PATH"** ticked.

## Path A: you have both keys (full experience)

1. Install Python (above).
2. Unzip this folder, open PowerShell in it, and run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install.ps1
   ```
3. Save your keys, then **close PowerShell and open a new window**:
   ```powershell
   [Environment]::SetEnvironmentVariable('ANTHROPIC_API_KEY', 'your-anthropic-key', 'User')
   [Environment]::SetEnvironmentVariable('SARVAM_API_KEY', 'your-sarvam-key', 'User')
   ```
   (Or keep them in Windows Credential Manager:
   `cmdkey /generic:freefall/ANTHROPIC_API_KEY /user:freefall /pass:your-key`, same for `SARVAM_API_KEY`.)
4. **Try it safely first (dry run: listens and talks, clicks nothing):**
   ```powershell
   & "$env:USERPROFILE\.freefall\venv\Scripts\python.exe" "$env:USERPROFILE\.freefall\buddy.py"
   ```
   Say *"Jarvis, how are you?"*, then *"Jarvis, open Notepad"*. You should hear a reply and see the orb.
5. **Go live** when you're happy (it still asks before risky steps):
   ```powershell
   & "$env:USERPROFILE\.freefall\venv\Scripts\python.exe" "$env:USERPROFILE\.freefall\buddy.py" --live
   ```
6. Optional: start it at sign-in (see *Start with Windows* below). Add `--quiet` for a tidy terminal.

You get hearing in English and Indian languages, Sarvam's natural voice, and replies in the language you spoke.

## Path B: Anthropic key, no Sarvam

Same as Path A, with two changes:

- Step 2: install with on-device speech (a one-time ~670 MB download, then works offline):
  ```powershell
  powershell -ExecutionPolicy Bypass -File .\install.ps1 -LocalSpeech
  ```
- Step 3: set only `ANTHROPIC_API_KEY`.

Differences: hearing is **English only**, replies use the **Windows voice** (more robotic), and it
uses more CPU, so older laptops may feel slower.

## Path C: no Anthropic key

You still need an AI that can read screenshots. Options:

1. **Get an Anthropic key (recommended, the tested setup).** Sign up at console.anthropic.com and
   add a small credit. Buddy uses Claude Haiku, the cheapest model, so a few dollars lasts a long time.
   Then follow Path A or B.
2. **Use a key you already have:** OpenAI, Google Gemini (has a free tier) or OpenRouter. Install
   as in Path A or B, then edit `%USERPROFILE%\.config\freefall\config.toml`:
   - change the `provider` line, e.g. `provider = "gemini:gemini-3.1-flash-lite"`
   - delete the `escalate = "anthropic:..."` line (it needs an Anthropic key)
   - set that provider's key as an environment variable (Credential Manager only works for the
     Anthropic and Sarvam keys):
     ```powershell
     [Environment]::SetEnvironmentVariable('GEMINI_API_KEY', 'your-gemini-key', 'User')   # or OPENAI_API_KEY / OPENROUTER_API_KEY
     ```
3. **Fully free and offline (Ollama):** a vision model running on your own PC. Needs a powerful
   computer, and is much slower and less accurate.

Options 2 and 3 are supported by Freefall but untested with buddy, whose personality and speed
were tuned on Claude. Expect rougher results.

## First-day tips

- Say **"Jarvis"** first. Follow-ups within 15 seconds don't need it (until it has learned your voice, only two in a row).
- **"Stop"** or **Esc twice** halts everything. When it asks *"Should I…?"*, answer **yes** or **no**.
- Use **headphones**. With loud speakers it can hear itself.
- Keep passwords and private documents **off screen** while it runs: screenshots go to the AI provider.
- Don't use `--no-confirm` until you trust it.

## How to talk to it

| Do this | What happens |
|---|---|
| Say **"Jarvis, open Notepad"** (or "buddy …") | The orb appears and does it. Simple things (open an app, scroll, new tab) need no AI and take well under a second |
| Keep talking within 15 s of its reply | Up to two follow-ups need no wake word; the cyan ring shows the time left |
| "Jarvis, use a female voice" / "male voice" / "use the voice kavya" | Changes its Sarvam voice and remembers it |
| Hold **Right Ctrl** while speaking | Counts as talking to it, no wake word |
| Talk while it speaks | It stops and listens |
| Say **"stop" / "wait" / "ruko" / "bas"** | It halts the current task |
| It asks "Should I …?" | Answer **yes / no / haan / nahi** |
| Press **Esc twice** | Stops everything immediately |
| Tray icon → **Pause listening** / **Quit** | Mute it or close it |

Say "remember that …" to store a preference, and "forget everything" to clear the memory.

## What else it can do

| Say | What happens |
|---|---|
| **"Jarvis, what am I looking at?"** / "explain this error" / "read this to me" / "translate this into Hindi" | Answers about the screen without clicking anything |
| **"Jarvis, find the PDF I downloaded yesterday and summarise it"** / "look up Sarvam's latest model" / "make a to-do list from this folder" | The **hands**: files, folders, the web, a terminal and code (Claude Code's engine). Reading and searching happen straight away; **creating or changing files and running commands are asked out loud first** ("Should I create the file notes.md?"). Long results go to `Documents/Jarvis`. When a long job finishes, it tells you |
| **"Jarvis, watch me"** … do the task once … **"Jarvis, done, call it timesheet"** | Learns a routine by watching your clicks and typing. Later: **"Jarvis, do my timesheet"**. "What routines do you know?", "forget the timesheet routine". Don't type passwords while it watches; typing on sign-in or banking windows isn't kept |
| **"Jarvis, undo that"** | Reverses its last task: closes what it opened, removes what it typed. Says so when something can't be undone (a sent message) |
| **"Jarvis, go private"** / **"Jarvis, back"** | Private mode: nothing about the screen leaves the computer until you say "back" (simple commands like scroll still work). It also goes private by itself on windows titled like sign-in, banking or OTP pages (`private_titles` in config.toml) |
| **"Jarvis, how much have I spent today?"** | Today's AI cost estimate, all lanes together. Set `daily_limit_usd` in config.toml to stop using AI after that much a day |
| **"Jarvis, learn my voice"**, then three sentences | From then on it only obeys your voice (others are ignored). "Jarvis, forget my voice" turns it off. Too strict or too loose: set `BUDDY_VOICE_MATCH` (default 0.45). The first time downloads a ~28 MB voice model |
| (nothing: it speaks up) | When a long hands job finishes, it tells you. Meeting reminders and a morning briefing work on Mac only for now (the new Outlook has no local calendar to read) |

Turn the hands off with `BUDDY_HANDS=off`; pick their model with `BUDDY_HANDS_MODEL` (default `claude-sonnet-5-5`) and the most one request may spend with `BUDDY_HANDS_BUDGET` (default `1.0`, US$). They use your Anthropic key, never your Claude account, and don't load your Claude Code plugins or settings.

## Safety and privacy: please read

- **Screenshots of your screen go to Anthropic** on every step of a task. Don't use it while
  passwords, API keys or private documents are visible. It refuses to look while a password manager
  (1Password, Bitwarden, KeePass…) is in front.
- **Your speech goes to Sarvam** to be turned into text (unless you installed `-LocalSpeech`).
- `--live` asks before risky actions (sending, deleting, paying). **`--no-confirm` turns every
  confirmation off.** With an always-on microphone, a misheard sentence could send a message, so keep
  confirmations on.
- Everything stays on your PC otherwise: settings in `%USERPROFILE%\.config\freefall\config.toml`;
  memory, app tips, logs and run history in `%USERPROFILE%\.freefall`.

## Start with Windows

```powershell
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.freefall\add-startup.ps1"
```
It starts hidden and only appears when you say "Jarvis". Undo with `remove-startup.ps1`.
Its output goes to `%USERPROFILE%\.freefall\buddy.log`.

## Customise

- **Personality, models, screenshot size:** `%USERPROFILE%\.config\freefall\config.toml`
- **Tips per app** (shortcuts it should use in Teams, Chrome, Outlook…): `%USERPROFILE%\.freefall\app-notes.json`
- **Wake word off** (answer everything it hears): set `BUDDY_WAKE=off`
- **Talk-over too sensitive with loud speakers:** set `BUDDY_BARGE=5` (or `0` to turn it off)

## Uninstall

1. Quit buddy from the tray, run `remove-startup.ps1` if you added it.
2. Delete `%USERPROFILE%\.freefall` and `%USERPROFILE%\.config\freefall`.
3. Remove the keys: `[Environment]::SetEnvironmentVariable('ANTHROPIC_API_KEY', $null, 'User')` (same for `SARVAM_API_KEY`).

## Troubleshooting

- **Nothing happens when I talk:** check the keys are set (open a new window after setting them), and run
  `& "$env:USERPROFILE\.freefall\venv\Scripts\python.exe" -m freefall doctor`.
- **"buddy is already running":** one is in the tray; quit it first.
- **It says "done" but nothing happened:** you are in dry run. Add `--live`.
