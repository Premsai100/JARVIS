# Freefall buddy for macOS

A voice assistant that sees your screen and acts on it. Say **"Jarvis"**, ask for something
("open Safari and search for flights", "scroll down", "how are you?"), and a glowing orb appears,
talks back, and clicks and types for you.

Built on [Freefall](https://github.com/walidboulanouar/freefall) (MIT licence, see
`LICENSE-freefall.txt`) with extra features: an always-on fast mode, Sarvam speech in Indian
languages, memory, per-app tips, and the orb companion (`buddy.py`). This is a modified build, not an
official Freefall release.

> **Early Mac build.** This package was built and tested on Windows; the Mac parts (voice, Keychain,
> push-to-talk, orb window, login agent) are written for macOS but you are among the first to run
> them. If something misbehaves, send back the terminal output or `~/.freefall/buddy.log`.

## What the keys are for

| Key | What it does | Without it |
|---|---|---|
| **Anthropic** (console.anthropic.com) | The brain: looks at the screen and decides what to do. Every step sends a screenshot, so it costs a little per use | **Required**, or another AI provider (path C) |
| **Sarvam AI** (dashboard.sarvam.ai) | Hearing (English + Indian languages) and a natural voice | Optional: free on-device English hearing and the built-in Mac voice (path B) |

Everyone needs: macOS 13 or newer, a microphone, speakers or headphones (headphones work best), and
**Python 3.12 or 3.13** from [python.org](https://www.python.org/downloads/macos/) or `brew install python@3.12`.

## Path A: you have both keys (full experience)

1. Install Python (above).
2. Unzip this folder, open **Terminal** in it, and run:
   ```bash
   bash install.sh
   ```
3. Save your keys in the Keychain. Each command asks for the key, so it never shows on screen or in history:
   ```bash
   security add-generic-password -s freefall/ANTHROPIC_API_KEY -a freefall -w
   security add-generic-password -s freefall/SARVAM_API_KEY -a freefall -w
   ```
4. **Give Terminal its permissions** in System Settings > Privacy & Security:
   **Microphone, Screen Recording, Accessibility, Input Monitoring** (add Terminal, or iTerm if you use it).
   Then **quit Terminal completely (Cmd+Q) and reopen it**: macOS applies them only to a new launch.
5. **Try it safely first (dry run: listens and talks, clicks nothing):**
   ```bash
   ~/.freefall/venv/bin/python ~/.freefall/buddy.py
   ```
   Say *"Jarvis, how are you?"*, then *"Jarvis, open TextEdit"*. You should hear a reply and see the orb.
6. **Go live** when you're happy (it still asks before risky steps):
   ```bash
   ~/.freefall/venv/bin/python ~/.freefall/buddy.py --live
   ```
7. Optional: start it at login (see *Start at login* below). Add `--quiet` for a tidy terminal.

## Path B: Anthropic key, no Sarvam

Same as Path A, with two changes:

- Step 2: install with on-device speech (a one-time ~670 MB download, then works offline):
  ```bash
  bash install.sh --local-speech
  ```
- Step 3: save only the Anthropic key.

Differences: hearing is **English only**, replies use the **Mac voice**, and it uses more CPU.

## Path C: no Anthropic key

You still need an AI that can read screenshots. Options:

1. **Get an Anthropic key (recommended).** Sign up at console.anthropic.com and add a small credit.
   Buddy uses Claude Haiku, the cheapest model, so a few dollars lasts a long time. Then follow Path A or B.
2. **Use a key you already have:** OpenAI, Google Gemini (has a free tier) or OpenRouter. Install
   as in Path A or B, then edit `~/.config/freefall/config.toml`:
   - change the `provider` line, e.g. `provider = "gemini:gemini-3.1-flash-lite"`
   - delete the `escalate = "anthropic:..."` line (it needs an Anthropic key)
   - put that provider's key in your shell profile, e.g. add `export GEMINI_API_KEY=...` to `~/.zshrc`
     (the Keychain route only covers the Anthropic and Sarvam keys)
3. **Fully free and offline (Ollama):** a vision model running on your own Mac. Needs a powerful
   Mac, and is much slower and less accurate.

Options 2 and 3 are supported by Freefall but untested with buddy. Expect rougher results.

## First-day tips

- Say **"Jarvis"** first. Follow-ups within 15 seconds don't need it (until it has learned your voice, only two in a row).
- **"Stop"** or **Esc twice** halts everything. When it asks *"Should I…?"*, answer **yes** or **no**.
- Hold **Right Option** while speaking to talk to it without the wake word.
- Use **headphones**. With loud speakers it can hear itself.
- Keep passwords and private documents **off screen** while it runs: screenshots go to the AI provider.
- Don't use `--no-confirm` until you trust it.

## How to talk to it

| Do this | What happens |
|---|---|
| Say **"Jarvis, open TextEdit"** (or "buddy …") | The orb appears and does it. Simple things (open an app, scroll, new tab) need no AI and take well under a second |
| Keep talking within 15 s of its reply | Up to two follow-ups need no wake word; the cyan ring shows the time left |
| "Jarvis, use a female voice" / "male voice" / "use the voice kavya" | Changes its Sarvam voice and remembers it |
| Hold **Right Option** while speaking | Counts as talking to it, no wake word |
| Talk while it speaks | It stops and listens |
| Say **"stop" / "wait" / "ruko" / "bas"** | It halts the current task |
| It asks "Should I …?" | Answer **yes / no / haan / nahi** |
| Press **Esc twice** | Stops everything immediately |
| Menu-bar icon → **Pause listening** / **Quit** | Mute it or close it |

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
| (nothing: it speaks up) | **Meeting reminders** 5 minutes before events in your Calendar app ("Your Standup starts in 5 minutes. Want me to join it?"), and a **morning briefing** after your first chat of the day. Allow Calendar access when asked. `BUDDY_PROACTIVE=off` silences it |

Turn the hands off with `BUDDY_HANDS=off`; pick their model with `BUDDY_HANDS_MODEL` (default `claude-sonnet-5-5`) and the most one request may spend with `BUDDY_HANDS_BUDGET` (default `1.0`, US$). They use your Anthropic key, never your Claude account, and don't load your Claude Code plugins or settings.

## Safety and privacy: please read

- **Screenshots of your screen go to Anthropic** on every step of a task. It refuses to look while a
  password manager (1Password, Bitwarden, Keychain Access, Passwords…) is in front.
- **Your speech goes to Sarvam** to be turned into text (unless you installed `--local-speech`).
- `--live` asks before risky actions (sending, deleting, paying). **`--no-confirm` turns every
  confirmation off.** With an always-on microphone, a misheard sentence could send a message.
- Everything else stays on your Mac: settings in `~/.config/freefall/config.toml`; memory, app tips,
  logs and run history in `~/.freefall`.

## Start at login

```bash
bash ~/.freefall/add-startup.sh
```
It starts hidden and only appears when you say "Jarvis". Undo with `bash ~/.freefall/remove-startup.sh`.
Output goes to `~/.freefall/buddy.log`.

Started this way, macOS checks permissions for **Python itself**, not Terminal. The script prints the
Python path: if buddy doesn't hear you or can't act after login, add that path under Microphone,
Screen Recording, Accessibility and Input Monitoring (use the **+** button, then Cmd+Shift+G to paste the path).

## Customise

- **Personality, models, screenshot size:** `~/.config/freefall/config.toml`
- **Tips per app** (shortcuts for Teams, Chrome, Safari, Outlook…): `~/.freefall/app-notes.json`
  (app names as shown in the menu bar, e.g. "Google Chrome")
- **Wake word off** (answer everything it hears): `BUDDY_WAKE=off ~/.freefall/venv/bin/python ~/.freefall/buddy.py`
- **Talk-over too sensitive with loud speakers:** set `BUDDY_BARGE=5` the same way (or `0` to turn it off)

## Uninstall

1. Quit buddy from the menu bar, run `bash ~/.freefall/remove-startup.sh` if you added it.
2. `rm -rf ~/.freefall ~/.config/freefall`
3. Remove the keys: `security delete-generic-password -s freefall/ANTHROPIC_API_KEY` (same for `SARVAM_API_KEY`).

## Troubleshooting

- **Nothing happens when I talk / it can't see or click:** permissions (step 4), then quit and reopen
  Terminal. Check with `~/.freefall/venv/bin/python -m freefall doctor`.
- **"buddy is already running":** one is in the menu bar; quit it first.
- **It says "done" but nothing happened:** you are in dry run. Add `--live`.
- **The orb shows up in its own screenshots:** harmless; tell the person who sent you this.
