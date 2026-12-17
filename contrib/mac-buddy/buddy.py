"""Freefall buddy for Windows and macOS: a glowing orb companion that listens, acts and talks back.

Runs one warm `freefall run --loop --voice` (capture, model connection and microphone stay
up between requests; scroll / new tab / open <app> run with no model call) and drives it.
  - Orb: idles by your cursor, rings pulse with your voice while listening, shimmers
    while thinking, flies with a comet trail to each click and bursts a ripple there,
    pulses while speaking. Amber = dry run. Hidden from screenshots, never clickable.
  - Talks back with Sarvam Bulbul (SARVAM_API_KEY), else the system voice (Windows or macOS).
  - Conversation: speak while it talks and it stops talking and listens. Speak while
    it works: "stop" / "wait" / "ruko" / "bas" halts it, anything else replaces the task.
  - Wake word: start or end with "Jarvis" ("Jarvis, open Chrome", "how are you, Jarvis?").
    For 15 s after it finishes speaking, follow-ups need no wake word. "Stop" always works. BUDDY_WAKE=off: answer everything.
  - Confirmations by voice: it asks "Should I press return?" and you say yes / no / haan / nahi.

  python buddy.py                       # dry run: plans, clicks nothing
  python buddy.py --live                # acts for real, asks before risky steps
  python buddy.py --live --no-confirm   # acts for real, never asks
  python buddy.py --selftest            # logic checks, no UI
  Push to talk: hold Right Ctrl (Windows) or Right Option (Mac).
  Started at sign-in (Windows Startup shortcut / macOS login agent); output goes to ~/.freefall/buddy.log
Extra args go straight to `freefall run`. Ctrl+C in the terminal quits.
"""
import ctypes, difflib, os, queue, re, signal, sqlite3, subprocess, sys, tempfile, threading, time, wave
from collections import deque

# Freefall runs from the same Python environment as buddy (python.exe, also when buddy runs under pythonw)
MAC, WIN = sys.platform == "darwin", sys.platform == "win32"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # buddy_*.py next to this file (-I leaves it out)
PY = os.path.join(os.path.dirname(sys.executable), "python.exe" if WIN else "python")

# --------------------------------------------------------------------------- parsing


def parse(line):
    """One freefall output line -> (kind, payload) or None."""
    if m := re.search(r"(?:posted|would post): mouse_move\(([\d.]+),([\d.]+)\)", line):
        return ("click" if "mouse_down" in line else "move"), (float(m[1]), float(m[2]))
    if "voice: " in line and "-> VAD" in line:
        return "listening", None
    if "mode=dry-run" in line:
        return "dryrun", True
    if "mode=LIVE" in line:
        return "dryrun", False
    if "] voice intent: " in line:
        return "speaking", None  # you started a sentence (its words come with the final)
    if m := re.search(r"voice final: ((['\"]).*\2)$", line):
        import ast
        try:  # Python repr: double quotes when the words contain an apostrophe ("let's")
            return "heard", ast.literal_eval(m[1])
        except (ValueError, SyntaxError):
            return "heard", m[1][1:-1]
    if re.search(r"\] task: ", line):
        return "task", None
    if re.search(r"\] turn \d+:", line):
        return "thinking", None
    if m := re.search(r"\] cmd [\d.]+\s+(.*)$", line):
        return "doing", m[1]
    if m := re.search(r'\] say: "(.*)"$', line):
        return "say", m[1]
    if m := re.search(r"\] result: (.*)$", line):
        text = m[1].split("): ", 1)[1] if "): " in m[1] else m[1]
        return "result", text
    if m := re.search(r"\] confirm: (.*?)(?: \((.*)\))?$", line):
        return "confirm", m[1]
    if "] ready:" in line:
        return "ready", None
    if "not confirmed" in line or "gate: deny" in line:
        return "caption", "Skipped: needs your OK"
    if "] interrupted" in line:
        return "caption", "Paused: you're using the mouse or keyboard"
    if line.startswith(("Traceback", "Error", "error", "No key")):
        return "error", line.strip()[:120]
    return None


def words(text):
    # not \w: it splits Indic words at their vowel signs (रुको -> र, क)
    return re.findall(r"[^\s.,!?;:\"'()।॥“”‘’-]+", text.lower())


STOP = {"stop", "wait", "pause", "cancel", "enough", "hold", "ruko", "ruk", "bas", "thehro", "roko",
        "रुको", "रुक", "बस", "ठहरो", "रोको", "निकलो"}
FILLER = {"um", "uh", "hmm", "ah", "so", "and", "mm", "hm", "erm", "uhm"}
YES = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "go", "do", "haan", "han", "ha", "ji", "हाँ", "हां", "हा", "जी", "ठीक"}
NO = {"no", "nope", "don't", "dont", "cancel", "stop", "nahi", "nahin", "mat", "नहीं", "नही", "मत"}


DANGLING = {"for", "to", "and", "or", "but", "the", "a", "an", "of", "with", "about", "my", "in", "on", "at",
            "that", "so", "like", "um", "uh", "hmm", "then", "because", "is", "are", "से", "और", "के", "की", "का", "को", "में",
            "just", "basically", "actually", "also", "maybe", "want", "need", "erm", "uhm", "matlab", "toh", "ante", "aur",
            "मतलब", "तो", "यानी", "अंटे", "అంటే", "అయితే", "ఇంకా", "మరి", "కానీ"}
# Said while it works, so it isn't silent: varied, in your language. THINK: when an answer takes a moment.
ACKS = {"en-IN": ["On it.", "Sure, one sec.", "Okay, doing it.", "Got it.", "Alright."],
        "hi-IN": ["ठीक है।", "एक सेकंड।", "हाँ, करता हूँ।"], "te-IN": ["సరే.", "ఒక్క నిమిషం.", "అలాగే, చేస్తాను."]}
THINK = {"en-IN": ["Hmm, let me see.", "One moment.", "Let me check."],
         "hi-IN": ["एक सेकंड, देखता हूँ।"], "te-IN": ["ఒక్క నిమిషం, చూస్తున్నాను."]}
THINK_S = 2.5  # a question with no answer yet after this long gets a "let me see"
NUDGE_S = 1.8  # mid-sentence pause this long: a soft "mm-hm" so you know it's still listening


def ack(text, table=None):
    import random
    lang = tts_language(text)
    return random.choice((table or ACKS).get(lang) or [ACK.get(lang, "On it.")])
ACK = {"hi-IN": "ठीक है।", "te-IN": "సరే.", "ta-IN": "சரி.", "kn-IN": "ಸರಿ.", "ml-IN": "ശരി.", "bn-IN": "ঠিক আছে।",
       "mr-IN": "ठीक आहे.", "gu-IN": "ઠીક છે.", "pa-IN": "ਠੀਕ ਹੈ.", "od-IN": "ଠିକ ଅଛି."}
HOLD_S = 4.0  # how long to wait for the rest of a sentence that stopped mid-way


def unfinished(text):
    """'type an email asking permission for' -> True: the speaker paused, they did not finish."""
    w = words(text)
    return bool(w) and w[-1] in DANGLING


# Wake words, as speech to text writes them. BUDDY_WAKE=off answers everything it hears.
WAKE = set() if os.environ.get("BUDDY_WAKE", "").lower() in ("off", "0", "no") else {
    "jarvis", "jarvish", "jarvi", "javis", "jervis", "jarves", "charvis", "jarus", "jaris", "jarwis", "hejarus",  # not "buddy": speech-to-text hears it as "body"
    "जार्विस", "जारविस", "జార్విస్", "ஜார்விஸ்", "ಜಾರ್ವಿಸ್", "ജാർവിസ്"}
FOLLOW_S = 15  # after a reply, keep listening this long without the wake word
MAX_FOLLOW = 2  # ...for at most this many requests in a row; then "Jarvis" again


def strip_wake(text):
    """'Hey Jarvis, open Chrome' -> 'open Chrome'; 'how are you, buddy?' -> 'how are you';
    None when no wake word is near the start (first 3 words) or at the very end."""
    w = words(text)
    hit = next((i for i, x in enumerate(w) if x in WAKE and (i < 3 or i == len(w) - 1)), None)
    if hit is None:
        return None
    out = re.sub(r"(?i)(?:\b(?:hey|hi|ok|okay|hello|so|um|uh)\b[\s,]*)*" + re.escape(w[hit]) + r"[\s,.!?]*", " ", text, count=1)
    return " ".join(out.split()).strip(" ,.!?")


QUESTION = {"what", "how", "why", "who", "whom", "whose", "when", "where", "which", "is", "are", "am", "do", "does",
            "did", "was", "were", "tell", "explain", "क्या", "कैसे", "क्यों", "कौन", "ఏమి", "ఎలా", "ఎందుకు"}
LEAD = {"so", "um", "uh", "and", "but", "hey", "ok", "okay", "well", "now", "jarvis", "buddy", "hi", "hello", "mhm"}


def is_question(text):
    """A question gets an answer, not "On it." first."""
    w = [x for x in words(text) if x not in LEAD]
    if not w:
        return False
    return w[0] in QUESTION or (text.rstrip().endswith("?") and w[0] not in ("can", "could", "will", "would", "please"))


def chunks(text, first=90, rest=240):
    """Sentences grouped so the first chunk is short (speech starts sooner) and the rest are fewer calls."""
    parts = [x for x in re.split(r"(?<=[.!?।॥])\s+", text.strip()) if x]
    out, cur = [], ""
    for sentence in parts:
        limit = first if not out else rest
        if cur and len(cur) + 1 + len(sentence) > limit:
            out.append(cur)
            cur = sentence
        else:
            cur = f"{cur} {sentence}".strip()
    return out + ([cur] if cur else [])


def load_keys(names=("ANTHROPIC_API_KEY", "SARVAM_API_KEY")):
    """API keys from Windows Credential Manager (or the macOS Keychain) when they are not in the environment.
    Windows, store once:  cmdkey /generic:freefall/SARVAM_API_KEY /user:freefall /pass:<key>
    Mac, store once:      security add-generic-password -s freefall/SARVAM_API_KEY -a freefall -w <key>"""
    if MAC:
        found = []
        for name in names:
            if os.environ.get(name):
                continue
            r = subprocess.run(["security", "find-generic-password", "-s", f"freefall/{name}", "-w"],
                               capture_output=True, text=True)
            if r.returncode == 0 and r.stdout.strip():
                os.environ[name] = r.stdout.strip()
                found.append(name)
        return found
    if not WIN:
        return []
    from ctypes import wintypes

    class CRED(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                    ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
                    ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                    ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
                    ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]

    adv = ctypes.windll.advapi32
    found = []
    for name in names:
        if os.environ.get(name):
            continue
        ptr = ctypes.POINTER(CRED)()
        if adv.CredReadW(f"freefall/{name}", 1, 0, ctypes.byref(ptr)):  # 1 = CRED_TYPE_GENERIC
            blob = bytes(ptr.contents.CredentialBlob[:ptr.contents.CredentialBlobSize])
            adv.CredFree(ptr)
            os.environ[name] = blob.decode("utf-16-le").strip()
            found.append(name)
    return found


def clean_runs(days=7):
    """Delete Freefall run folders (screenshots and logs) older than `days`."""
    import shutil, tomllib
    try:
        cfg = tomllib.loads(open(os.path.expanduser("~/.config/freefall/config.toml"), encoding="utf-8-sig").read())
    except (OSError, ValueError):
        cfg = {}
    runs = os.path.expanduser(cfg.get("runs_dir", "~/.freefall/runs"))
    cutoff, n = time.time() - days * 86400, 0
    for name in os.listdir(runs) if os.path.isdir(runs) else []:
        path = os.path.join(runs, name)
        if re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{6}", name) and os.path.isdir(path) and os.path.getmtime(path) < cutoff:
            shutil.rmtree(path, ignore_errors=True)
            n += 1
    return n


def slept(last, now, every=2.0):
    """A 2 s sleep that took over 20 s: the computer was asleep in between."""
    return now - last > every + 18


def single_instance():
    """False when another buddy is already running (two would act twice)."""
    if not WIN:
        import fcntl
        global _lock
        os.makedirs(os.path.expanduser("~/.freefall"), exist_ok=True)
        _lock = open(os.path.expanduser("~/.freefall/buddy.lock"), "w")
        try:
            fcntl.flock(_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # held until buddy exits
            return True
        except OSError:
            return False
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\FreefallBuddy")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


def yes_no(text):
    """True / False for a spoken answer to a confirmation, None if it is neither."""
    w = words(text)
    if not w or len(w) > 4:
        return None
    if any(x in NO for x in w):
        return False
    if any(x in YES for x in w):
        return True
    return None


def is_stop(text):
    w = words(text)
    return 0 < len(w) <= 3 and any(x in STOP for x in w)


OPEN = re.compile(r"(?i)^(?:(?:hey )?jarvis,? )?(?:(?:can|could|would|will) you )?(?:please |just )*open (?:up )?(?:the |my )?"
                  r"(.+?)(?: app| application)?(?: (?:in|on) (?:the |my )?desktop)?(?: again| please| now| for me)*[.?!]*$")
ALIASES = {"vs code": "visual studio code", "vscode": "visual studio code", "vsc": "visual studio code",
           "teams": "microsoft teams", "edge": "microsoft edge", "chrome": "google chrome", "settings": "settings"}
_apps = None


def start_apps():
    """Windows Start menu apps: {name: AppID}, read once (about a second) in the background at startup."""
    global _apps
    if _apps is None:
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "Get-StartApps | ForEach-Object { $_.Name + [char]9 + $_.AppID }"],
                                 capture_output=True, text=True, timeout=20, creationflags=0x08000000).stdout
            _apps = dict(l.split("\t", 1) for l in out.splitlines() if "\t" in l)
        except Exception:
            _apps = {}
    return _apps


def find_app(query, apps):
    """'teams' -> 'Microsoft Teams': an exact name, else the shortest name that contains the query."""
    q = re.sub(r"\s+", " ", query.lower().strip(" .?!"))
    q = ALIASES.get(q, q)
    if not q or q.startswith(("in ", "on ", "a new", "new ", "this", "that", "it")) or "/" in q or ".com" in q:
        return None
    names = [n for n in apps if q == n.lower()] or sorted((n for n in apps if q in n.lower()), key=len)
    return names[0] if names else None


def launch(text):
    """Open an app named in a plain "open X" request without touching the keyboard. Its name, or None."""
    m = OPEN.match(text.strip())
    if not m:
        return None
    if MAC:
        app = m[1].strip(" .?!")
        return app if subprocess.run(["open", "-a", app], capture_output=True).returncode == 0 else None
    name = find_app(m[1], start_apps())
    if name:
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{start_apps()[name]}"])
    return name


# Sarvam bulbul:v3 voices (its docs don't say which are female; "female" -> priya, "male" -> shubh: change to taste)
SPEAKERS = {"shubh", "aditya", "ritu", "priya", "neha", "rahul", "pooja", "rohan", "simran", "kavya", "amit", "dev",
            "ishita", "shreya", "ratan", "varun", "manan", "sumit", "roopa", "kabir", "aayan", "ashutosh", "advait",
            "anand", "tanya", "tarun", "sunny", "mani", "gokul", "vijay", "shruti", "suhani", "mohit", "kavitha",
            "rehan", "soham", "rupali"}
SPEAKER_FILE = os.path.expanduser("~/.freefall/speaker.txt")
VOICE_SWITCH = re.compile(r"(?i)\b(?:(female|woman|girl|lady)|(male|man|boy))\b.*\bvoice\b|\bvoice\b.*\b(?:(female|woman|girl|lady)|(male|man|boy))\b")
VOICE_NAME = re.compile(r"(?i)\b(?:use|switch to|change to|try)\s+(?:the\s+)?voice\s+(\w+)")


def saved_speaker():
    try:
        name = open(SPEAKER_FILE, encoding="utf-8").read().strip()
        return name if name in SPEAKERS else None
    except OSError:
        return None


def speaker_for(text):
    """'use a female voice' -> 'priya', 'use the voice kavya' -> 'kavya', else None."""
    if (m := VOICE_NAME.search(text)) and m[1].lower() in SPEAKERS:
        return m[1].lower()
    if m := VOICE_SWITCH.search(text):
        return "priya" if (m[1] or m[3]) else "shubh"
    return None


def is_noise(text):
    return all(x in FILLER for x in words(text))


def is_echo(heard, spoken):
    """Did the mic just pick up our own voice? Most heard words appear in what we said."""
    h, s = words(heard), words(spoken)
    if not h or not s:
        return False
    hit = sum(1 for x in h if x in set(s)) / len(h)
    return hit >= 0.6 or difflib.SequenceMatcher(None, " ".join(h), " ".join(s)).ratio() > 0.6


# Unicode block start -> Sarvam TTS language (the 11 Bulbul speaks). Devanagari is read as Hindi.
SCRIPTS = [(0x0900, "hi-IN"), (0x0980, "bn-IN"), (0x0A00, "pa-IN"), (0x0A80, "gu-IN"), (0x0B00, "od-IN"),
           (0x0B80, "ta-IN"), (0x0C00, "te-IN"), (0x0C80, "kn-IN"), (0x0D00, "ml-IN")]


def tts_language(text):
    for ch in text:
        for start, lang in SCRIPTS:
            if start <= ord(ch) < start + 0x80:
                return lang
    return "en-IN"


def selftest():
    global _apps
    _apps = {}  # never launch a real app from the self-test
    assert parse("[ 13.859]   posted: mouse_move(225.8,152.2) mouse_down(225.8,152.2) left") == ("click", (225.8, 152.2))
    assert parse("[ 13.859]   posted: mouse_move(225.8,152.2)") == ("move", (225.8, 152.2))
    assert parse("[  0.032] voice: microphone -> VAD -> sarvam:saaras:v4") == ("listening", None)
    assert parse("[ 27.500] voice final: 'Open notepad.'") == ("heard", "Open notepad.")
    assert parse("[ 27.500] voice intent: 'Open note'") == ("speaking", None)  # words wait for the final
    assert parse('[ 99.297] voice final: "So in the chat, type, let\'s go for lunch."') == ("heard", "So in the chat, type, let's go for lunch.")
    assert parse("[ 45.969] voice final: \"London's.\"") == ("heard", "London's.")  # partial guesses: wait for the finished sentence
    assert parse("[ 27.516] task: Open notepad.") == ("task", None)
    assert parse("[ 27.516] turn 1: frame #20 age 281 ms") == ("thinking", None)
    assert parse('[ 28.750] cmd 1.3  type "notepad"') == ("doing", 'type "notepad"')
    assert parse('[  0.172] say: "Hi there."') == ("say", "Hi there.")
    assert parse("[ 18.406] result: done after 4 turn(s), 9 command(s): Typed Hello.") == ("result", "Typed Hello.")
    assert parse("[ 25.484] result: asked after 1 turn(s), 1 command(s): What should I open?") == ("result", "What should I open?")
    assert parse("[  0.000] freefall 0.2.0 | mode=dry-run (nothing is injected) | s") == ("dryrun", True)
    assert parse("[  0.016] freefall 0.2.0 | mode=LIVE | s") == ("dryrun", False)
    assert parse("1.1    press win      250   1172") is None
    assert is_stop("Stop.") and is_stop("wait wait") and is_stop("रुको") and is_stop("bas karo")
    assert not is_stop("stop the music and open spotify now")
    assert is_noise("Um.") and not is_noise("open chrome")
    assert speaker_for("can you switch your tone to a female voice") == "priya" and speaker_for("use a male voice") == "shubh"
    assert speaker_for("use the voice kavya") == "kavya" and speaker_for("open notepad") is None
    apps = {"Microsoft Teams": "a", "Microsoft Edge": "b", "Visual Studio Code": "c", "Outlook (new)": "d", "Google Chrome": "e"}
    pick = lambda t: (m := OPEN.match(t)) and find_app(m[1], apps)
    assert pick("Open Microsoft Teams app in desktop.") == "Microsoft Teams" and pick("Can you open VS Code?") == "Visual Studio Code"
    assert pick("Can you open Teams again?") == "Microsoft Teams" and pick("open outlook") == "Outlook (new)" and pick("Can you just open the Teams?") == "Microsoft Teams"
    assert not pick("Can you just open in Chrome?") and not pick("Open Outlook in Microsoft Edge.")
    assert not pick("Can you open a VS Code content observability code?") and not pick("open the downloads folder")
    assert parse("[  4.2] confirm: press return (the focused element is unknown)") == ("confirm", "press return")
    assert parse("[  0.0] ready: send 'task <text>'") == ("ready", None)
    assert yes_no("Yes, do it.") is True and yes_no("haan") is True and yes_no("हाँ") is True
    assert yes_no("No, don't.") is False and yes_no("nahi") is False
    assert yes_no("open the notepad and type hello") is None
    assert unfinished("So, um, type email asking permission for.") and not unfinished("open notepad")
    assert unfinished("can you just") and unfinished("ఆ file open చేసి అంటే") and unfinished("मुझे बताओ मतलब")
    assert ack("open notepad") in ACKS["en-IN"] and ack("నోట్‌ప్యాడ్ తెరువు") in ACKS["te-IN"] and is_noise("Mm-hm.")
    sent = []
    fake_voice = type("V", (), {"echo": lambda s, t: False, "stop": lambda s: None, "say": lambda s, t: None})()
    r = Runner.__new__(Runner)
    r.voice, r.emit, r.send = fake_voice, lambda ev: None, sent.append
    r.busy = r.asking = False
    r.held, r.hold_gen, r.hold_lock = "", 0, threading.Lock()
    r.muted, r.ptt_t = False, 0.0
    r._enrolled = lambda: False  # tests run the same whether or not this PC learned a voice
    r.awake_until = float("inf")  # the hold / busy checks below run as if awake
    r.heard("type an email asking permission for")
    assert sent == [] and r.held
    r.heard("leave tomorrow.")
    assert sent == ["task type an email asking permission for leave tomorrow."], sent
    r.heard("open notepad")
    assert sent[-1] == "task open notepad"
    r.busy = True
    r.heard("Same 5.")
    assert sent[-1] == "task open notepad"  # a fragment while busy changes nothing
    r.busy = False
    r.chain = 0  # (the follow-up limit is tested on its own below)
    r.heard("so, um, open the")
    r._release(r.hold_gen)
    assert sent[-1] == "task so, open the" and not r.held  # "um" cleaned out
    assert is_question("So how are you") and is_question("which project is exciting to you?")
    assert not is_question("can you open chrome?") and not is_question("open notepad")
    c = chunks("The sidebar headings are Pinned, claude-cert and koru. Current projects include Content Observability review, koru, knowing SD, Header v2 CSS variables and more. The most active one is Freefall. Ask me about any of them.")
    assert len(c[0]) <= 90 and len(c) >= 2 and " ".join(c) == "The sidebar headings are Pinned, claude-cert and koru. Current projects include Content Observability review, koru, knowing SD, Header v2 CSS variables and more. The most active one is Freefall. Ask me about any of them."
    assert len(chunks("a. " * 200)) > 3 and chunks("Just one.") == ["Just one."]
    if WAKE:
        r.busy = r.asking = False; r.held = ""; r.awake_until = 0.0; r.ptt_t = 0.0
        fake_voice.last_end, fake_voice.speaking = 0.0, False
        assert not r.visible()  # just started or just woke: hidden
        r.awake_until = time.monotonic() + 5
        assert r.visible()  # talking with it
        r.awake_until = 0.0; r.busy = True
        assert r.visible()  # working
        r.busy = False; r.muted = True; r.awake_until = time.monotonic() + 5
        assert not r.visible()  # paused from the tray
        r.muted = False; r.awake_until = 0.0
    assert slept(100.0, 160.0) and not slept(100.0, 102.5) and not slept(100.0, 110.0)
    assert strip_wake("Hey Jarvis, open Chrome.") == "open Chrome"
    assert strip_wake("So how are you, Jarvis?") == "So how are you"
    assert strip_wake("ఇప్పుడు ఇది upload చేసి free fall body.") is None  # "body" is not a wake word
    assert strip_wake("Jarvis?") == "" and strip_wake("open chrome") is None
    assert strip_wake("I told somebody about the body of the email today") is None  # not near start/end
    if WAKE:
        r.awake_until, r.busy, n = 0.0, False, len(sent)
        r.heard("Let's talk about the meeting recording.")
        assert len(sent) == n  # the room, not us
        r.heard("Jarvis, open notepad")
        assert sent[-1] == "task open notepad"
        n = len(sent); r.awake_until = time.monotonic() + 10
        r.heard("आता"); assert len(sent) == n  # lone word in the follow-up window: ignored
        r._enrolled = lambda: False  # no voice learned: the room rules apply
        r.busy = True; r.heard("what are you doing there"); assert len(sent) == n  # working: room talk ignored
        r._enrolled = lambda: True; r.heard("take notes in that meeting"); assert sent[-1] == "task take notes in that meeting"
        r._enrolled = lambda: False  # voice learned: follow-ups while busy reach it (others are filtered by voice)
        r.busy = False; echo0, r.voice.echo = r.voice.echo, (lambda t: True)  # sounds like what it just said...
        class Mic:  # ...but the mic heard you after it stopped talking: an answer, not an echo
            clip = None
            def utterance(self, end): return self.clip
        r.mic = Mic(); n = len(sent); r.awake_until = time.monotonic() + 10
        r.heard("the teams calendar on screen"); assert len(sent) == n  # nothing after its speech: echo
        r.mic.clip = [0.1]; r._owner = lambda began: True
        r.heard("the teams calendar on screen"); assert sent[-1] == "task the teams calendar on screen"
        r.mic, r.voice.echo = None, echo0
        r.busy = False
        r.chain = 0; r.heard("open the downloads folder"); r.heard("now scroll down a bit")
        n = len(sent); r.heard("we should talk about the demo later"); assert len(sent) == n  # third in a row: ignored
        r.heard("Jarvis, scroll up"); assert sent[-1] == "task scroll up" and r.chain == 0  # the wake word resets it
        r.awake_until = time.monotonic() + 5
        r.heard("now type hello world")
        assert sent[-1] == "task now type hello world"  # follow-up, no wake word
        r.awake_until = 0.0
        fake_voice.last_end = time.monotonic() - 10  # finished a long answer 10 s ago
        r.heard("which one is most exciting")
        assert sent[-1] == "task which one is most exciting"
        fake_voice.last_end = time.monotonic() - 20
        r.heard("which one is most exciting to me")
        assert sent[-1] == "task which one is most exciting"  # too late: the room again
        fake_voice.last_end = 0.0
        r.ptt_t = time.monotonic()
        r.heard("what time is it in London")
        assert sent[-1] == "task what time is it in London"  # Right Ctrl held: no wake word needed
        r.ptt_t = 0.0
        r.muted = True
        r.heard("Jarvis, open notepad please")
        assert sent[-1] == "task what time is it in London"  # paused from the tray
        r.muted = False
        r.awake_until, r.busy = 0.0, True
        r.heard("stop")
        assert sent[-1] == "stop"  # stop always works while it works
        r.busy = False
    b = BargeIn(); b.ratio = 3
    assert not any(b.feed(0.01, True) for _ in range(6))  # learning the bleed
    assert not any(b.feed(0.012, True) for _ in range(20))  # our own voice: no barge
    assert [b.feed(0.2, True) for _ in range(7)].count(True) == 1  # you talk: fires once
    assert not b.feed(0.2, False)
    assert is_echo("opened notepad and typed hello", "Opened Notepad and typed Hello World.")
    assert not is_echo("open chrome please", "Opened Notepad and typed Hello World.")
    assert tts_language("नोटपैड खोल दिया") == "hi-IN" and tts_language("Done.") == "en-IN"
    assert tts_language("நோட்பேட்") == "ta-IN"
    print("selftest ok")


# --------------------------------------------------------------------------- voice out


class Voice:
    """Speaks one line at a time and can be cut off mid-word (barge-in).
    Sarvam Bulbul when SARVAM_API_KEY is set (SARVAM_TTS_SPEAKER, default shubh), else the system voice
    (Windows SAPI, macOS `say`)."""

    def __init__(self, emit):
        self.emit, self.key = emit, os.environ.get("SARVAM_API_KEY")
        self.speaker = os.environ.get("SARVAM_TTS_SPEAKER") or saved_speaker() or "shubh"
        self.q, self.idle, self.cut = queue.Queue(), threading.Event(), threading.Event()
        self.idle.set()
        self.current, self.recent, self.ps, self.n = "", deque(maxlen=4), None, 0
        self.last_end = 0.0  # when it last stopped talking
        from concurrent.futures import ThreadPoolExecutor
        self.pool = ThreadPoolExecutor(1)  # makes the next sentence while this one plays
        threading.Thread(target=self._run, daemon=True).start()

    @property
    def speaking(self):
        return not self.idle.is_set()

    def say(self, text):
        self.idle.clear()
        self.q.put(" ".join(text.split())[:2500])

    def stop(self):
        while not self.q.empty():
            self.q.get_nowait()
        self.cut.set()

    def echo(self, heard):
        """Heard text matches what we're saying, or said in the last 4 s."""
        now = time.monotonic()
        said = [self.current] if self.speaking else []
        said += [t for t, end in self.recent if now - end < 4]
        return any(is_echo(heard, s) for s in said)

    def _sarvam(self, text, path):
        import base64, json, urllib.request
        body = json.dumps({"text": text, "language_code": tts_language(text), "model": "bulbul:v3",
                           "speaker": self.speaker}).encode()
        req = urllib.request.Request("https://api.sarvam.ai/text-to-speech", body, method="POST", headers={
            "api-subscription-key": self.key, "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            open(path, "wb").write(base64.b64decode("".join(json.load(r)["audios"])))

    def _sapi(self, text, path):
        if MAC:
            subprocess.run(["say", "--file-format=WAVE", "--data-format=LEI16@22050", "-o", path, text], check=True)
            return
        if self.ps is None:
            cmd = ("Add-Type -AssemblyName System.Speech;"
                   "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                   "while(($l=[Console]::In.ReadLine()) -ne $null){ $p,$t=$l.Split('|',2);"
                   "$s.SetOutputToWaveFile($p); $s.Speak($t); $s.SetOutputToNull(); [Console]::Out.WriteLine('ok') }")
            self.ps = subprocess.Popen(["powershell", "-NoProfile", "-Command", cmd], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, text=True, encoding="utf-8",
                                       creationflags=subprocess.CREATE_NO_WINDOW)
        self.ps.stdin.write(f"{path}|{text}\n"); self.ps.stdin.flush()
        self.ps.stdout.readline()

    def _synth(self, text, path):
        try:
            if not self.key:
                raise RuntimeError("no SARVAM_API_KEY")
            self._sarvam(text, path)
        except Exception as e:
            if not getattr(self, "_warned", False):
                print(f"[buddy] Sarvam voice failed ({type(e).__name__}: {e}); using the system voice")
                self._warned = True
            self._sapi(text, path)
        return path

    def _play(self, path):
        """Start playing a WAV without waiting; returns a stop function."""
        if MAC:
            proc = subprocess.Popen(["afplay", path])
            return proc.terminate
        import winsound
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
        return lambda: winsound.PlaySound(None, 0)

    def _run(self):
        while True:
            text = self.q.get()
            self.cut.clear()
            self.current = text
            self.emit(("speak", text))
            parts = chunks(text)
            self.n += 1
            fut = self.pool.submit(self._synth, parts[0], self._path())
            for i in range(len(parts)):
                path = fut.result()
                if i + 1 < len(parts):
                    fut = self.pool.submit(self._synth, parts[i + 1], self._path())
                if self.cut.is_set():
                    break
                with wave.open(path) as w:
                    seconds = w.getnframes() / w.getframerate()
                stop = self._play(path)
                if self.cut.wait(seconds + 0.05):
                    stop()  # barge-in: stop mid-word
                    break
            self.recent.append((text, time.monotonic()))
            self.last_end = time.monotonic()
            self.current = ""
            if self.q.empty():
                self.idle.set()
                self.emit(("quiet", None))

    def _path(self):
        self.n += 1  # three names in turn: one playing, one being made, one spare
        return os.path.join(tempfile.gettempdir(), f"buddy_say_{self.n % 3}.wav")


class MicBuffer:
    """The last 20 s of buddy's own microphone stream, to cut out an utterance for the voice check."""

    def __init__(self, seconds=20):
        self.blocks = deque(maxlen=int(seconds * 20))  # 50 ms blocks

    def push(self, block, rms, speaking):
        self.blocks.append((time.monotonic(), block.reshape(-1).copy(), rms, speaking))

    def utterance(self, end):
        """Your last sentence before `end` (the transcript arrives after you stop talking): the loud blocks
        of the last stretch of speech, skipping buddy's own voice. None if nothing was heard."""
        import numpy as np
        blocks = [b for b in list(self.blocks) if b[0] <= end]
        if not blocks:
            return None
        noise = float(np.percentile([b[2] for b in blocks], 20))
        loud = max(noise * 3, 0.004)
        parts, gap = [], 0
        for t, block, rms, speaking in reversed(blocks):
            if speaking or end - t > 15:
                break
            if rms >= loud:
                parts.append(block)
                gap = 0
            elif parts:
                gap += 1
                if gap > 16:  # 0.8 s of quiet: the sentence started here
                    break
        return np.concatenate(parts[::-1]).astype("float32") if parts else None


VOICE_LEARN = {"learn my voice", "remember my voice", "recognise my voice", "recognize my voice", "enroll my voice",
               "learn my voice please", "only listen to me"}
VOICE_FORGET = {"forget my voice", "listen to everyone", "stop recognising my voice", "stop recognizing my voice"}


class BargeIn:
    """Your voice over the speakers' bleed, while buddy talks -> True once, so it stops at once
    instead of after your sentence is transcribed. Learns the bleed level during each reply.
    BUDDY_BARGE (default 3) = how much louder than the bleed you must be; 0 turns it off."""

    BLOCKS = 6  # 6 x 50 ms of loud voice = 0.3 s

    def __init__(self):
        self.ratio = float(os.environ.get("BUDDY_BARGE", "3"))
        self.floor, self.n, self.loud, self.fired = 0.0, 0, 0, False

    def feed(self, rms, speaking):
        if not speaking or self.ratio <= 0:
            self.floor, self.n, self.loud, self.fired = 0.0, 0, 0, False
            return False
        self.n += 1
        if self.n <= 6:  # first 0.3 s of a reply: learn how loud our own voice is in the mic
            self.floor = max(self.floor, rms)
            return False
        # ponytail: level-only, no echo cancellation; headphones make it exact, BUDDY_BARGE tunes speakers
        self.loud = self.loud + 1 if rms > max(self.floor * self.ratio, 0.02) else 0
        if self.loud >= self.BLOCKS and not self.fired:
            self.fired = True
            return True
        return False


# --------------------------------------------------------------------------- freefall loop


def ptt_down():
    """Push-to-talk key held: Right Ctrl on Windows, Right Option on a Mac (most Macs have no right Ctrl)."""
    if WIN:
        return bool(ctypes.windll.user32.GetAsyncKeyState(0xA3) & 0x8000)
    if MAC:
        try:
            import Quartz
            return bool(Quartz.CGEventSourceKeyState(Quartz.kCGEventSourceStateCombinedSessionState, 61))
        except Exception:
            return False
    return False


def release_modifiers():
    """After killing a run mid-action, let go of any Ctrl/Shift/Alt it may still hold."""
    if MAC:
        try:
            import Quartz
            for code in (55, 56, 58, 59, 54, 60, 61, 62):  # command, shift, option, control (left and right)
                Quartz.CGEventPost(Quartz.kCGHIDEventTap, Quartz.CGEventCreateKeyboardEvent(None, code, False))
        except Exception:
            pass
        return
    for vk in (0x10, 0x11, 0x12):
        ctypes.windll.user32.keybd_event(vk, 0, 2, 0)


class Runner:
    """One warm `freefall run --loop`; buddy decides what speech becomes a task, a stop or an answer."""

    def __init__(self, extra, emit, voice):
        extra = list(extra)
        self.once = None
        if "--text" in extra:  # test mode: one task, then quit
            i = extra.index("--text")
            self.once = extra[i + 1]
            del extra[i:i + 2]
        if "--live" in extra and "--yes-live" not in extra:
            extra.append("--yes-live")  # buddy has no terminal prompt to answer
        self.args = [PY, "-m", "freefall", "run", "--loop", *([] if self.once else ["--voice"]), *extra]
        import buddy_hands
        self.hands = None
        if buddy_hands.available():  # files, web, terminal: Freefall hands such requests over
            self.hands = buddy_hands.Hands(self.ask, self._hands_done)
            self.args.append("--hands")
        self.answer, self.answered = None, threading.Event()
        import buddy_teach
        self.recorder, self.taught, self.naming = buddy_teach.Recorder(), None, False
        self.proactive, self.context, self.context_until = None, "", 0.0
        self.mic, self.voiceid, self.enrolling = None, None, None  # main() gives the mic buffer
        if not self.once:  # the Mac asks for Calendar access once; don't hold up start-up for it
            threading.Thread(target=self._start_proactive, daemon=True).start()
        self.quiet = "--quiet" in extra
        if self.quiet:
            extra.remove("--quiet")
            self.args = [a for a in self.args if a != "--quiet"]
        self.emit, self.voice = emit, voice
        self.muted, self.ptt_t = False, 0.0
        self.proc, self.stopped, self.busy, self.asking = None, False, False, False
        self.held, self.hold_gen, self.hold_lock = "", 0, threading.Lock()
        self.awake_until, self.utt_start = 0.0, None
        threading.Thread(target=self._loop, daemon=True).start()
        if not self.once:
            threading.Thread(target=self._watch_sleep, daemon=True).start()

    def working(self):
        """Freefall is doing a task, or the hands are on one."""
        hands = getattr(self, "hands", None)
        return bool(self.busy or (hands and hands.busy))

    def ask(self, question):
        """Ask out loud and wait for yes / no (hands' permission questions). No answer in 30 s = no."""
        self.answered.clear()
        self.answer, self.asking = None, "hands"
        self.voice.say(question)
        self.emit(("confirm", question.removeprefix("Should I ").rstrip("?")))
        self.answered.wait(30)
        self.asking = False
        return bool(self.answer)

    def _hands_done(self, text):
        print(f"[hands] result: {text}")
        self.emit(("result", text))
        self.voice.say(text)
        self.awake_until = time.monotonic() + FOLLOW_S

    def _watch_sleep(self, every=2.0):
        """Lid closed, lid opened: the clock jumped while this thread was frozen. The microphone stream
        Freefall held may be dead after sleep, so restart it with a fresh one."""
        last = time.time()
        while not self.stopped:
            time.sleep(every)
            now = time.time()
            if slept(last, now, every):
                print(f"[buddy] woke after {now - last:.0f} s asleep; restarting the microphone")
                self.waking, self.busy, self.asking = True, False, False
                self.awake_until, self.voice.last_end = 0.0, 0.0  # the orb stays hidden until "Jarvis"
                self.send("quit")  # the loop below starts Freefall again, fresh capture and microphone
            last = now

    def send(self, line):
        try:
            self.proc.stdin.write(line + "\n")
            self.proc.stdin.flush()
        except (OSError, AttributeError):
            pass

    def quit(self):
        self.stopped = True
        if self.proc and self.proc.poll() is None:
            self.send("quit")
            try:
                self.proc.wait(3)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                release_modifiers()

    def heard(self, text):
        if is_noise(text) or (self.voice.echo(text) and not self._spoke_after()):
            return  # filler, or our own voice through the speakers
        began, self.utt_start = getattr(self, "utt_start", None) or time.monotonic(), None
        if self.muted:
            return
        if getattr(self, "enrolling", None) is not None:
            return self._enroll(text, began)
        if not self._addressed(text, began):
            return
        if not self._owner(began):
            print(f"[voice] not your voice, ignored: {text!r}")
            return
        text = strip_wake(text) or text
        text = re.sub(r"(?i)\b(\w+)(?:[\s,]+\1\b)+", r"\1", text)  # "open open Outlook" -> "open Outlook"
        text = re.sub(r"(?i)(?:^|(?<=\s))(?:um+|uh+|hmm+|erm|uhm)\b[,.]?\s*", "", text).strip() or text  # "um, open" -> "open"
        with self.hold_lock:
            if self.held:  # the rest of a paused sentence
                text, self.held = f"{self.held.rstrip(' .,!?')} {text}", ""
            if unfinished(text) and not (self.asking and yes_no(text) is not None):
                self.hold_gen += 1
                self.held, gen = text, self.hold_gen
                self.voice.stop()
                self.emit(("listening", None))
                self.emit(("caption", text + " …"))
                threading.Timer(HOLD_S, self._release, (gen,)).start()
                threading.Timer(NUDGE_S, self._nudge, (gen,)).start()
                return
        self._act(text)

    def _addressed(self, text, began=None):
        """Jarvis rules: the wake word, or a follow-up soon after a reply, a yes/no to a question,
        the rest of a paused sentence, or "stop" while it works."""
        if not WAKE or self.held or self.asking or (self.working() and is_stop(text)):
            return True
        if self.ptt_t >= (began or time.monotonic()) - 1.0:  # Right Ctrl held while you spoke
            return True
        stripped = strip_wake(text)
        if stripped is None:  # a follow-up: you started talking while it spoke or soon after
            room = not self._enrolled()  # your voice learned = other people are filtered already
            if room and self.working():
                return False  # while it works only "Jarvis ..." or "stop" reach it, not the room
            if len(words(text)) < 2 and yes_no(text) is None and not self._asked():
                return False  # a lone word in the room ("aata", "okay") is not a request
            if room and getattr(self, "chain", 0) >= MAX_FOLLOW and not self._asked():
                return False  # two follow-ups in a row already: say "Jarvis" again
            began = began or time.monotonic()
            last_end = getattr(self.voice, "last_end", 0.0)
            ok = getattr(self.voice, "speaking", False) or began < max(self.awake_until, last_end + FOLLOW_S)
            self.chain = getattr(self, "chain", 0) + ok
            return ok
        self.chain = 0
        if not stripped:  # just "Jarvis?"
            self.voice.stop()
            self.voice.say("Yes?")
            self.emit(("caption", "Yes?"))
            self.awake_until = time.monotonic() + FOLLOW_S
            return False
        return True

    def _spoke_after(self):
        """The mic heard you after buddy stopped talking: an answer that repeats its words, not an echo."""
        mic = getattr(self, "mic", None)
        return mic is not None and not getattr(self.voice, "speaking", False) and mic.utterance(time.monotonic()) is not None

    def _enrolled(self):
        return os.path.exists(os.path.expanduser("~/.freefall/voice.npy"))

    def _asked(self):
        """Did its last reply end with a question? Then a one-word answer ("both") is for it."""
        v = self.voice
        last = getattr(v, "current", "") if getattr(v, "speaking", False) else (v.recent[-1][0] if getattr(v, "recent", None) else "")
        return str(last).rstrip().endswith("?")

    def visible(self):
        """The orb is on screen only while you are talking with it: after "Jarvis", while it works,
        speaks or asks, and until the follow-up window runs out. Never just because it started or woke."""
        if self.muted:
            return False
        if not WAKE:
            return True
        watching = getattr(self, "recorder", None) is not None and self.recorder.recording
        return bool(self.working() or self.asking or self.held or watching or self.awake_left() > 0)

    def awake_left(self):
        """Seconds left in which no wake word is needed (for the orb's ring)."""
        if not WAKE or self.muted:
            return 0.0
        if self.voice.speaking or self.asking or time.monotonic() - self.ptt_t < 0.3:
            return FOLLOW_S
        return max(0.0, max(self.awake_until, self.voice.last_end + FOLLOW_S) - time.monotonic())

    def _nudge(self, gen):
        """Still paused mid-sentence: a soft "mm-hm" (not if you've started talking again)."""
        if gen == self.hold_gen and self.held and not getattr(self, "utt_start", None):
            self.voice.say("Mm-hm.")

    def _think(self, n):
        """A question still unanswered after THINK_S: say "let me see" instead of sitting silent."""
        if n == getattr(self, "asked_n", 0) and self.busy and not getattr(self.voice, "speaking", False):
            self.voice.say(ack(self.last_q, THINK))

    def _release(self, gen):
        with self.hold_lock:
            if gen != self.hold_gen or not self.held:
                return
            text, self.held = self.held, ""
        self._act(text)  # they never finished it: go with what they said

    def _act(self, text):
        if self.asking == "hands":  # the hands asked "Should I ...?"
            if yes_no(text) is None and len(words(text)) < 3:
                return  # a stray word in the room is not an answer: keep waiting
            self.answer = yes_no(text)
            self.answered.set()
            self.voice.stop()
            self.emit(("caption", "Okay." if self.answer else "Okay, I won't."))
            if self.answer is not None:
                return
            # anything longer is a new request: the question counts as "no", then go on
        if self.asking:  # answering "Should I ...?"
            answer = yes_no(text)
            if answer is not None:
                self.asking = False
                self.voice.stop()
                self.send("yes" if answer else "no")
                self.emit(("caption", "Okay." if answer else "Okay, I won't."))
                return
        if self.working() and not is_stop(text) and len(words(text)) < 3 and not self._enrolled():
            return  # "Common." / "7." from the room must not cancel a task halfway; say 3+ words to replace it
        self.voice.stop()  # barge-in: stop talking, listen
        if self.working() and is_stop(text):
            self.send("stop")
            if getattr(self, "hands", None):
                self.hands.stop()
            self.emit(("caption", "Stopped. Listening…"))
            self.voice.say("Okay, stopped.")
            return
        if self._voice_cmd(text):
            return
        if getattr(self, "recorder", None) is not None and self._teach(text):
            return
        if name := launch(text):
            self.emit(("heard", text))
            self._reply(f"Opening {name}.")
            return
        self.emit(("heard", text))
        if not is_question(text):  # questions get their answer, not "On it." first
            self.voice.say(ack(text))
        else:
            self.asked_n, self.last_q = getattr(self, "asked_n", 0) + 1, text
            threading.Timer(THINK_S, self._think, (self.asked_n,)).start()
        if getattr(self, "context", "") and time.monotonic() < self.context_until:
            text = f"{text} ({self.context})"  # "yes, join it" after "your meeting starts in 5 minutes"
            self.context = ""
        self.send(f"task {text}")  # a running task is stopped first

    def _start_proactive(self):
        import buddy_proactive
        self.proactive = buddy_proactive.Proactive(self._speak_up, lambda: self.muted or self.working() or bool(self.asking))

    def _speak_up(self, text, context=""):
        """Proactive: say it, open the follow-up window, and remember what "yes, join it" refers to."""
        print(f"[proactive] {text}")
        self._reply(text)
        self.context, self.context_until = context, time.monotonic() + FOLLOW_S + 30

    def _clip(self, began):
        return self.mic.utterance(time.monotonic()) if getattr(self, "mic", None) is not None else None

    def _voiceid(self):
        if self.voiceid is None:
            import buddy_voiceid
            self.voiceid = buddy_voiceid.VoiceID()
        return self.voiceid

    def _owner(self, began):
        """False only when you enrolled your voice and this clearly isn't it."""
        import os.path
        if getattr(self, "mic", None) is None or not os.path.exists(os.path.expanduser("~/.freefall/voice.npy")):
            return True
        clip = self._clip(began)
        return clip is None or self._voiceid().is_owner(clip) is not False

    def _enroll(self, text, began):
        clip = self._clip(began)
        if clip is not None and len(clip) >= 1.2 * 16000:
            self.enrolling.append(clip)
        n = len(self.enrolling)
        if n < 3:
            self._reply("Good. Two more." if n == 1 else "One more." if n == 2 else "Say a full sentence, please.")
            return
        clips, self.enrolling = self.enrolling, None
        ok = self._voiceid().enroll(clips)
        self._reply("Got it. From now on I only listen to you." if ok else "I couldn't hear you clearly. Try again later.")

    def _voice_cmd(self, text):
        t = " ".join(words(text))
        if name := speaker_for(text):
            self.voice.speaker = name
            os.makedirs(os.path.dirname(SPEAKER_FILE), exist_ok=True)
            open(SPEAKER_FILE, "w", encoding="utf-8").write(name)
            self._reply("Okay, this is my new voice." if getattr(self.voice, "key", None) else
                        "Voice changes need a Sarvam key; I'm using the Windows voice.")
            return True
        if t in VOICE_LEARN:
            if getattr(self, "mic", None) is None:
                self._reply("I can't reach the microphone, so I can't learn your voice.")
            else:
                self.enrolling = []
                self._reply("Okay. Say three sentences, anything you like, one after another.")
            return True
        if t in VOICE_FORGET:
            self._voiceid().forget()
            self._reply("Done. I'll listen to everyone again.")
            return True
        return False

    def _reply(self, text):
        self.emit(("caption", text))
        self.voice.say(text)
        self.awake_until = time.monotonic() + FOLLOW_S

    def _teach(self, text):
        """Teach by showing: watch me / done, call it X / do my X / forget the X routine. True if handled."""
        import buddy_teach as T
        t = text.strip(" .!?")
        if self.recorder.recording:
            m = T.STOP.match(t)
            if not m and not is_stop(t):
                return True  # talking while showing is not a command
            self.taught = self.recorder.stop()
            if not self.taught:
                self._reply("I didn't see you do anything, so there's nothing to save.")
            elif m and m["name"]:
                self._save_routine(m["name"])
            else:
                self.naming = True
                self._reply(f"Got it, {len(self.taught)} steps. What should I call it?")
            return True
        if self.naming:
            self.naming = False
            m = T.NAMING.match(t)
            self._save_routine(m["name"] if m else t)
            return True
        if T.START.match(t):
            self.recorder.start()
            self._reply("Watching. Do it once, then say: Jarvis, done, call it, and a name.")
            return True
        routines = T.load()
        if T.LIST.match(t):
            self._reply(("I know: " + ", ".join(routines) + ".") if routines else "You haven't taught me anything yet.")
            return True
        if (m := T.FORGET.match(t)) and (name := T.find(m["name"], routines)):
            del routines[name]
            T.save(routines)
            self._reply(f"Forgot the {name} routine.")
            return True
        if (m := T.RUN.match(t)) and (name := T.find(m["name"], routines)):
            self.emit(("heard", text))
            self.voice.say(ack(text))
            self.send("task " + T.describe(name, routines[name]["steps"]))
            return True
        return False

    def _save_routine(self, name):
        import buddy_teach as T
        name = T.clean_name(name) or "routine"
        routines = T.load()
        routines[name] = {"steps": self.taught, "taught": time.strftime("%Y-%m-%d")}
        T.save(routines)
        self.taught = None
        self._reply(f"Saved. Say: Jarvis, do my {name}.")

    def _loop(self):
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        db, fails = os.path.expanduser("~/.freefall/tasks.sqlite"), 0
        while not self.stopped:
            if os.path.exists(db):  # tasks left open by older runs would ride along in every prompt
                with sqlite3.connect(db) as con:
                    con.execute("UPDATE tasks SET status='done' WHERE status!='done'")
            started, last_heard, spoke = time.monotonic(), "", False
            self.busy = self.asking = False
            self.proc = subprocess.Popen(self.args, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
            for line in self.proc.stdout:
                ev = parse(line.rstrip())
                if not self.quiet or (ev and ev[0] in ("heard", "say", "result", "confirm", "error")) \
                        or "Traceback" in line or "Error" in line:
                    print(line, end="")
                if not ev:
                    continue
                kind, val = ev
                if kind == "speaking":
                    self.utt_start = self.utt_start or time.monotonic()
                    with self.hold_lock:
                        if self.held:  # the rest of a paused sentence is coming: restart the wait
                            self.hold_gen += 1
                            threading.Timer(HOLD_S, self._release, (self.hold_gen,)).start()
                    continue
                if kind == "heard":
                    try:
                        self.heard(val)
                    except Exception:  # a bug in one utterance must not leave buddy deaf
                        import traceback; traceback.print_exc()
                    continue
                if kind == "ready" and self.once:
                    self.send(f"task {self.once}")
                elif kind == "task":
                    self.busy, spoke = True, False
                elif kind == "result":
                    self.busy = self.asking = False
                    self.awake_until = time.monotonic() + FOLLOW_S  # follow-ups need no wake word
                    import buddy_hands
                    if getattr(self, "hands", None) and (request := buddy_hands.handoff(val)):
                        try:
                            from freefall.cli import foreground_app, foreground_title
                            if title := foreground_title():
                                request += f" (The window in front is {foreground_app() or 'an app'}, titled {title!r}.)"
                        except Exception:
                            pass
                        print(f"[hands] {request}")
                        self.emit(("thinking", None))
                        self.hands.run(request)
                        continue  # the answer is spoken when the hands finish
                elif kind == "confirm":
                    self.asking = True
                    self.voice.say(f"Should I {val}?")
                self.emit(ev)
                if kind == "say":
                    spoke = True
                    self.awake_until = time.monotonic() + FOLLOW_S
                    self.voice.say(val)
                elif kind == "result" and not spoke:  # the result usually repeats the last `say`
                    self.voice.say(val)
                if kind == "result" and getattr(self, "proactive", None) and (brief := self.proactive.briefing()):
                    self.voice.say(brief)  # first chat of the day: today's meetings, after the answer
                if kind == "result" and self.once:
                    self.voice.idle.wait()
                    self.send("quit")
            self.proc.wait()
            if self.once:
                self.emit(("quit", None))
                return
            if self.stopped:
                return
            # cold restart after a crash; give up if it keeps dying at once (missing key, bad config)
            fails = fails + 1 if time.monotonic() - started < 5 else 0
            if fails >= 3:
                self.emit(("error", "Freefall keeps failing to start; see the terminal"))
                return
            if getattr(self, "waking", False):  # back from sleep: stay hidden and quiet until "Jarvis"
                self.waking, fails = False, 0
                self.awake_until, self.voice.last_end = 0.0, 0.0
            else:
                self.emit(("caption", "Restarting…"))


# --------------------------------------------------------------------------- the orb


def main():
    if not MAC:
        threading.Thread(target=start_apps, daemon=True).start()  # so the first "open X" is instant
    if sys.stdout is None:  # started by pythonw (Windows startup): no console, so log to a file
        # (on a Mac the login item sends output to the same log itself)
        log = os.path.expanduser("~/.freefall/buddy.log")
        if os.path.exists(log) and os.path.getsize(log) > 2_000_000:
            os.replace(log, log + ".old")
        sys.stdout = sys.stderr = open(log, "a", encoding="utf-8", buffering=1)
        print(f"--- buddy started {time.strftime('%Y-%m-%d %H:%M:%S')}")
    if not single_instance():
        sys.exit("buddy is already running (see the tray icon); quit that one first")
    if found := load_keys():
        print(f"[buddy] keys from Credential Manager: {', '.join(found)}")
    if n := clean_runs():
        print(f"[buddy] removed {n} run folder(s) older than 7 days")
    from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
    from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QCursor, QFont, QFontMetricsF, QGuiApplication,
                               QPainter, QPainterPath, QPen, QRadialGradient)
    from PySide6.QtWidgets import QApplication, QWidget
    import math

    app = QApplication(sys.argv[:1])  # Qt makes the process per-monitor DPI aware itself
    if MAC:
        try:  # a menu-bar helper: no Dock icon, never steals focus from the app you're using
            from AppKit import NSApplication
            NSApplication.sharedApplication().setActivationPolicy_(1)  # accessory
        except Exception:
            pass
    events = queue.Queue()

    class Orb(QWidget):
        def __init__(self):
            super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
                             | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
            for a in (Qt.WA_TranslucentBackground, Qt.WA_ShowWithoutActivating, Qt.WA_TransparentForMouseEvents):
                self.setAttribute(a)
            if MAC:
                self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)  # tool windows hide when buddy is not the active app
            scr = QGuiApplication.primaryScreen()
            # ponytail: primary monitor only; one Orb per QScreen if you use several
            self.setGeometry(scr.geometry())
            self.dpr = 1.0 if MAC else scr.devicePixelRatio()  # Freefall reports points on a Mac, pixels on Windows
            self.state, self.dry, self.caption, self.caption_t = "idle", False, "Starting…", time.monotonic()
            self.pos, self.target, self.ripple_at = QPointF(QCursor.pos()), None, None
            self.trail, self.ripples, self.level = deque(maxlen=28), [], 0.0
            self.flash, self.t0 = (None, 0.0), time.monotonic()
            self.shown = 0.0  # 0 hidden .. 1 visible: the orb comes up only once you say "Jarvis"
            self._mic()
            QTimer(self, timeout=self.tick, interval=16).start()

        def _mic(self):
            try:
                import sounddevice as sd

                def cb(data, *_):
                    rms = float((data.astype("float32") ** 2).mean() ** 0.5)
                    mic.push(data, rms, voice.speaking)
                    self.level = max(rms * 12, self.level * 0.85)
                    if barge.feed(rms, voice.speaking):
                        voice.stop()  # you started talking: stop mid-word and listen

                self.stream = sd.InputStream(channels=1, samplerate=16000, blocksize=800, callback=cb)
                self.stream.start()
            except Exception as e:  # the orb still pulses, just not with your voice
                print(f"[buddy] mic level unavailable: {e}")

        def showEvent(self, e):
            if MAC:
                try:  # keep it out of screenshots, on every Space, over full-screen apps
                    import objc
                    win = objc.objc_object(c_void_p=int(self.winId())).window()
                    if os.environ.get("BUDDY_VISIBLE_IN_CAPTURE") != "1":
                        win.setSharingType_(0)  # NSWindowSharingNone
                    win.setCollectionBehavior_(1 | 256)  # canJoinAllSpaces | fullScreenAuxiliary
                    win.setIgnoresMouseEvents_(True)
                except Exception as ex:
                    print(f"[buddy] orb window setup: {ex}")
                return
            if not WIN:
                return
            hwnd, u = int(self.winId()), ctypes.windll.user32
            # noactivate | toolwindow | transparent (click-through)
            u.SetWindowLongW(hwnd, -20, u.GetWindowLongW(hwnd, -20) | 0x8000000 | 0x80 | 0x20)
            if os.environ.get("BUDDY_VISIBLE_IN_CAPTURE") != "1":  # set it to record or screen-share the orb
                u.SetWindowDisplayAffinity(hwnd, 0x11)  # WDA_EXCLUDEFROMCAPTURE: Claude never sees the orb

        def say(self, text):
            self.caption, self.caption_t = text, time.monotonic()

        def handle(self, kind, val):
            if kind == "quit":
                return app.quit()
            if kind == "dryrun":
                self.dry = val
            elif kind == "listening":
                if self.state not in ("speaking",):
                    self.state = "listening"
                    self.say("Listening…")
            elif kind == "heard":
                self.state = "thinking"
                self.say(f"“{val}”")
            elif kind == "thinking":
                self.state = "thinking"
            elif kind == "doing":
                self.state = "working"
                self.say(val)
            elif kind in ("move", "click"):
                self.state = "working"
                self.target = QPointF(val[0] / self.dpr, val[1] / self.dpr)
                if kind == "click":
                    self.ripple_at = self.target
            elif kind == "say":
                self.say(val)
            elif kind == "result":
                self.flash = ("done", time.monotonic())
                self.target = None
                self.say(val)
            elif kind == "speak":
                self.state = "speaking"
            elif kind == "quiet":
                self.state = "listening"
            elif kind == "caption":
                self.say(val)
            elif kind == "confirm":
                self.state = "speaking"
                self.say(f"Should I {val}?  Say yes or no")
            elif kind == "error":
                self.flash = ("error", time.monotonic())
                self.say(val)

        def tick(self):
            while not events.empty():
                self.handle(*events.get())
            cur = QPointF(QCursor.pos()) + QPointF(34, 30)
            goal = self.target if self.target is not None else cur
            k = 0.22 if self.target is not None else 0.14
            d = goal - self.pos
            self.pos += d * k
            if abs(d.x()) + abs(d.y()) > 3:
                self.trail.append(QPointF(self.pos))
            elif self.trail:
                self.trail.popleft()
            if self.ripple_at is not None and abs(d.x()) + abs(d.y()) < 8:
                self.ripples.append((QPointF(self.ripple_at), time.monotonic()))
                self.ripple_at = None
            self.ripples = [r for r in self.ripples if time.monotonic() - r[1] < 0.9]
            self.level *= 0.92
            want = 1.0 if runner.visible() else 0.0
            self.shown += (want - self.shown) * (0.18 if want else 0.06)  # quick in, slow fade out
            if ptt_down():  # Right Ctrl (Windows) / Right Option (Mac): push to talk
                if time.monotonic() - runner.ptt_t > 0.3:
                    voice.stop()  # pressing it also cuts buddy off
                runner.ptt_t = time.monotonic()
            self.update()

        def palette(self):
            kind, at = self.flash
            if kind and time.monotonic() - at < 1.2:
                return (QColor(60, 230, 140), QColor(170, 255, 210)) if kind == "done" else (QColor(255, 70, 90), QColor(255, 170, 170))
            if self.dry:
                return QColor(255, 165, 40), QColor(255, 225, 150)
            return QColor(124, 92, 255), QColor(0, 225, 255)

        def paintEvent(self, _):
            if self.shown < 0.02:
                return  # asleep: nothing on screen until "Jarvis"
            p = QPainter(self)
            p.setOpacity(self.shown)
            p.setRenderHint(QPainter.Antialiasing)
            t = time.monotonic() - self.t0
            main_c, accent = self.palette()
            idle = self.state == "idle"
            r = (9 if idle else 15) * (1 + 0.07 * math.sin(t * 3))
            if self.state == "listening":
                r += self.level * 10
            if self.state == "speaking":
                r += 2.5 + 2.5 * math.sin(t * 14)
            kind, at = self.flash
            if kind == "error" and time.monotonic() - at < 0.5:
                self.pos += QPointF(math.sin(t * 90) * 4, 0)  # shake once
            c = self.pos

            def glow(center, radius, color, alpha):
                g = QRadialGradient(center, radius)
                g.setColorAt(0, QColor(color.red(), color.green(), color.blue(), alpha))
                g.setColorAt(0.4, QColor(color.red(), color.green(), color.blue(), alpha // 3))
                g.setColorAt(1, QColor(color.red(), color.green(), color.blue(), 0))
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(g))
                p.drawEllipse(center, radius, radius)

            p.setCompositionMode(QPainter.CompositionMode_Plus)  # additive light
            n = len(self.trail)
            for i, pt in enumerate(self.trail):  # comet tail
                f = (i + 1) / n
                glow(pt, 4 + f * r * 1.6, accent if i % 2 else main_c, int(30 + f * 120))
            for pt, born in self.ripples:  # click burst
                age = (time.monotonic() - born) / 0.9
                for j in range(3):
                    a = max(0.0, age - j * 0.12)
                    pen = QPen(QColor(accent.red(), accent.green(), accent.blue(), int(255 * (1 - a) ** 2)))
                    pen.setWidthF(1 + 4 * (1 - a))
                    p.setPen(pen); p.setBrush(Qt.NoBrush)
                    p.drawEllipse(pt, 8 + a * 80, 8 + a * 80)
            left = runner.awake_left()
            glow(c, r * 3.4, main_c, (150 if not idle else 70) if (left or not WAKE) else 40)  # halo, dim when asleep
            if left > 0:  # awake: a ring that runs down until the wake word is needed again
                pen = QPen(QColor(120, 255, 230, 230), 2.5)
                p.setPen(pen); p.setBrush(Qt.NoBrush)
                rr = r + 5
                p.drawArc(QRectF(c.x() - rr, c.y() - rr, 2 * rr, 2 * rr), 90 * 16, int(-360 * 16 * left / FOLLOW_S))
            if self.state == "listening":  # voice rings
                for j in range(3):
                    ph = (t * 0.8 + j / 3) % 1
                    pen = QPen(QColor(accent.red(), accent.green(), accent.blue(), int(210 * (1 - ph))))
                    pen.setWidthF(2)
                    p.setPen(pen); p.setBrush(Qt.NoBrush)
                    rr = r + 6 + ph * (26 + self.level * 70)
                    p.drawEllipse(c, rr, rr)
            if self.state in ("thinking", "working"):  # spinning shimmer
                g = QConicalGradient(c, -t * 300)
                for stop, col in ((0, accent), (0.33, main_c), (0.66, QColor(255, 80, 200)), (1, accent)):
                    g.setColorAt(stop, col)
                pen = QPen(QBrush(g), 4)
                p.setPen(pen); p.setBrush(Qt.NoBrush)
                p.drawEllipse(c, r + 9, r + 9)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            core = QRadialGradient(c - QPointF(r * 0.3, r * 0.35), r * 1.3)  # glassy core
            core.setColorAt(0, QColor(255, 255, 255, 250))
            core.setColorAt(0.35, accent)
            core.setColorAt(1, main_c.darker(140))
            p.setPen(QPen(QColor(255, 255, 255, 140), 1.2))
            p.setBrush(QBrush(core))
            p.drawEllipse(c, r, r)

            age = time.monotonic() - self.caption_t
            if self.caption and age < 9 and not idle:  # caption bubble
                text = self.caption if len(self.caption) < 110 else self.caption[:107] + "…"
                tag = "DRY RUN" if self.dry else ""
                font = QFont("Segoe UI", 11)
                fm = QFontMetricsF(font)
                w = min(fm.horizontalAdvance(text), 460) + 28
                lines = max(1, math.ceil(fm.horizontalAdvance(text) / 460))
                h = lines * fm.height() + 20 + (16 if tag else 0)
                x = c.x() + r + 18
                if x + w > self.width() - 10:
                    x = c.x() - r - 18 - w
                y = min(max(10, c.y() - h / 2), self.height() - h - 10)
                fade = min(1.0, (9 - age) / 1.5)
                box = QRectF(x, y, w, h)
                path = QPainterPath(); path.addRoundedRect(box, 14, 14)
                p.setOpacity(fade * self.shown)
                p.fillPath(path, QColor(14, 12, 26, 225))
                edge = QConicalGradient(box.center(), t * 120)
                edge.setColorAt(0, accent); edge.setColorAt(0.5, main_c); edge.setColorAt(1, accent)
                p.setPen(QPen(QBrush(edge), 1.6)); p.setBrush(Qt.NoBrush); p.drawPath(path)
                ty = y + 10
                if tag:
                    p.setFont(QFont("Segoe UI", 8, QFont.Bold)); p.setPen(QColor(255, 190, 80))
                    p.drawText(QPointF(x + 14, ty + 10), tag); ty += 16
                p.setFont(font); p.setPen(QColor(245, 245, 255))
                p.drawText(QRectF(x + 14, ty, w - 28, h - (ty - y) - 8), Qt.TextWordWrap, text)
                p.setOpacity(self.shown)
            p.end()

    voice = Voice(events.put)
    barge = BargeIn()
    mic = MicBuffer()
    runner = Runner(sys.argv[1:], events.put, voice)
    runner.mic = mic
    orb = Orb()
    orb.show()

    from PySide6.QtGui import QAction, QIcon, QPixmap
    from PySide6.QtWidgets import QMenu, QSystemTrayIcon
    pix = QPixmap(32, 32); pix.fill(Qt.transparent)
    pp = QPainter(pix); pp.setRenderHint(QPainter.Antialiasing)
    pp.setBrush(QColor(90, 200, 255)); pp.setPen(Qt.NoPen); pp.drawEllipse(4, 4, 24, 24); pp.end()
    tray = QSystemTrayIcon(QIcon(pix), app)
    tray.setToolTip("Freefall buddy")
    menu = QMenu()
    pause = QAction("Pause listening", menu, checkable=True)

    def toggle(on):
        runner.muted = on
        if on:
            voice.stop()
        events.put(("caption", "Paused: not listening" if on else "Listening again"))
    pause.toggled.connect(toggle)
    menu.addAction(pause)
    menu.addAction("Quit", lambda: quit_all())
    tray.setContextMenu(menu)
    tray.show()

    def quit_all(*_):
        runner.quit()
        voice.stop()
        app.quit()

    signal.signal(signal.SIGINT, quit_all)
    app.exec()
    runner.quit()


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
