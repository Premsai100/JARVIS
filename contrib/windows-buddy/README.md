# Freefall buddy for Windows

A voice assistant that sees your screen and acts on it. Say **"Jarvis"**, ask for something
("open Teams and go to Sai's chat", "scroll down", "how are you?"), and a glowing orb appears,
talks back, and clicks and types for you.

Built on [Freefall](https://github.com/walidboulanouar/freefall) (MIT licence, see
`LICENSE-freefall.txt`), with Windows changes: an always-on mode, Sarvam speech in Indian languages,
memory, per-app tips, and the orb companion (`buddy.py`). This is a modified build, not an
official Freefall release.

## What you need

- Windows 10 or 11, a microphone, speakers or headphones (headphones work best)
- [Python 3.12 or 3.13](https://www.python.org/downloads/windows/), with "Add python.exe to PATH" ticked
- An **Anthropic API key** (console.anthropic.com). Every step sends a screenshot to Claude, so this costs money per use.
- A **Sarvam AI key** (dashboard.sarvam.ai) for speech in English and Indian languages,
  **or** install with `-LocalSpeech` for free on-device English speech (a ~670 MB download)

## Install

1. Unzip this folder anywhere.
2. Open PowerShell in it and run:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install.ps1
   ```
   Options: `-LocalSpeech` (no Sarvam key needed), `-Startup` (start buddy at sign-in).
3. Set your keys once, then **open a new PowerShell window**:
   ```powershell
   [Environment]::SetEnvironmentVariable('ANTHROPIC_API_KEY', 'your-anthropic-key', 'User')
   [Environment]::SetEnvironmentVariable('SARVAM_API_KEY', 'your-sarvam-key', 'User')
   ```
   Or keep them in Windows Credential Manager instead:
   `cmdkey /generic:freefall/ANTHROPIC_API_KEY /user:freefall /pass:your-key` (same for `SARVAM_API_KEY`).

## Run

```powershell
& "$env:USERPROFILE\.freefall\venv\Scripts\python.exe" "$env:USERPROFILE\.freefall\buddy.py"          # dry run: talks and plans, clicks nothing
& "$env:USERPROFILE\.freefall\venv\Scripts\python.exe" "$env:USERPROFILE\.freefall\buddy.py" --live   # acts for real, asks before risky steps
```

Start with the dry run. Add `--quiet` for a tidy terminal.

## How to talk to it

| Do this | What happens |
|---|---|
| Say **"Jarvis, open Notepad"** (or "buddy …") | The orb appears and does it. Simple things (open an app, scroll, new tab) need no AI and take well under a second |
| Keep talking within 15 s of its reply | Follow-ups need no wake word; the cyan ring shows the time left |
| Hold **Right Ctrl** while speaking | Counts as talking to it, no wake word |
| Talk while it speaks | It stops and listens |
| Say **"stop" / "wait" / "ruko" / "bas"** | It halts the current task |
| It asks "Should I …?" | Answer **yes / no / haan / nahi** |
| Press **Esc twice** | Stops everything immediately |
| Tray icon → **Pause listening** / **Quit** | Mute it or close it |

Say "remember that …" to store a preference, and "forget everything" to clear the memory.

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
