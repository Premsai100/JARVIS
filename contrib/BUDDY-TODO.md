# Buddy: later

Ideas parked for later. Tier 1 (hands lane, proactive, teach by showing, screen awareness) and
Tier 3 (undo, private mode, cost meter, recognise your voice) are being built; these wait.

## Tier 2: feels magical

- [ ] **Your own wake word and voice.** Pick the name ("Friday", "Chitti") and the Sarvam voice in
      config. Optional on-device wake-word model so nothing is transcribed until the wake word (a download).
- [ ] **Hinglish-first commands.** "Chrome kholo", "Vishnu ko message bhejo ki main late hoon":
      instant commands and the planner understand Indian-language and mixed phrasing directly.
- [ ] **Routines and schedules.** "Every morning at 9: open Teams, Outlook and Jira, read my calendar."
      "Good night" closes everything and pauses listening. (Builds on teach-by-showing routines.)
- [ ] **Phone as a remote.** Paired, local-network-only page to talk to buddy from the phone.
      Security first: pairing code, no internet exposure.
- [ ] **Multi-monitor and follow-up references.** Orb on every screen; "the file I opened earlier",
      "send that to him too".
- [ ] **Learn from corrections.** "No, the other one" writes a tip into app-notes.json automatically.

## Left over from Tier 1

- [ ] **Meeting reminders and briefing on Windows.** The new Outlook has no local calendar API; options are
      Microsoft Graph (an app registration and sign-in) or the hands lane with a calendar connector.
- [ ] **Hands lane in private mode.** Private mode blocks the planner, so requests that don't need the
      screen ("search the web for…") can't reach the hands until "back".

## Tier 4: for a team or company

- [ ] **Shared app tips.** A team app-notes file (internal tools) merged with each person's own.
- [ ] **Meeting copilot.** "Jarvis, note that as an action item" during a call; afterwards a
      summary and Jira tickets. (Builds on the hands lane and proactive Jarvis.)
