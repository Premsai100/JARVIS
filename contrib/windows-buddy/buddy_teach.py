"""Teach by showing: "Jarvis, watch me" records your clicks and typing once; "Jarvis, done, call it
timesheet" saves it; "Jarvis, do my timesheet" hands the steps to the planner, which repeats them on
today's screen (finding the same buttons by what they are, not only where they were).

Positions are kept as a fraction of the screen, with the app and window title at each click.
Typing in a window whose title looks private (sign-in, banking) is not kept. Don't type passwords while
it watches. Windows: low-level hooks. Mac: a listen-only event tap (needs Input Monitoring).
"""
import json
import os
import re
import sys
import threading
import time

ROUTINES = os.path.expanduser("~/.freefall/routines.json")
START = re.compile(r"^(?:watch me|watch and learn|learn this|let me show you|i'll show you|ill show you|"
                   r"teach you|let me teach you|watch this)\b", re.I)
STOP = re.compile(r"^(?:done|that's it|thats it|stop watching|finished|i'm done|im done|that's all|thats all)\b"
                  r"(?:[\s,.]*(?:call it|name it|save it as)\s+(?P<name>.+))?", re.I)
NAMING = re.compile(r"^(?:call it|name it|save it as)\s+(?P<name>.+)", re.I)
RUN = re.compile(r"^(?:do|run|start|repeat)\s+(?:my|the)?\s*(?P<name>.+?)(?:\s+routine)?$", re.I)
FORGET = re.compile(r"^(?:forget|delete)\s+(?:my|the)?\s*(?P<name>.+?)\s+routine$", re.I)
LIST = re.compile(r"^what (?:routines|things) (?:do you know|have i taught you|can you do)", re.I)


def clean_name(name):
    return " ".join(re.sub(r"[^\w\s-]", "", name.lower()).split())


def load():
    try:
        with open(ROUTINES, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(routines):
    os.makedirs(os.path.dirname(ROUTINES), exist_ok=True)
    tmp = ROUTINES + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(routines, f, indent=1, ensure_ascii=False)
    os.replace(tmp, ROUTINES)


def find(name, routines):
    """The saved routine a spoken name means ('my time sheet' -> 'timesheet'), or None."""
    import difflib
    want = clean_name(name).replace(" ", "")
    keys = {k.replace(" ", ""): k for k in routines}
    hit = difflib.get_close_matches(want, list(keys), n=1, cutoff=0.75)
    return keys[hit[0]] if hit else None


def merge(events):
    """Raw events -> steps: typed characters joined, repeated scrolls folded."""
    steps = []
    for e in events:
        last = steps[-1] if steps else None
        if e["kind"] == "char" and last and last["kind"] == "type" and last.get("title") == e.get("title"):
            last["text"] += e["text"]
        elif e["kind"] == "char":
            steps.append({**e, "kind": "type"})
        elif e["kind"] == "scroll" and last and last["kind"] == "scroll" and last["dir"] == e["dir"]:
            last["n"] += 1
        else:
            steps.append(dict(e))
    return steps


def describe(name, steps):
    """The routine as a task for the planner."""
    out = [f'Do the routine "{name}" that the user taught you by doing it once. Their steps, in order. Positions '
           "are where they clicked then, as a share of the screen; today's screen may differ, so find the same "
           "button or field by what it is. Check each step worked before the next:"]
    for i, s in enumerate(steps, 1):
        where = f'In {s.get("app") or "the app in front"}' + (f' ("{s["title"][:60]}")' if s.get("title") else "")
        if s["kind"] == "click":
            what = f'{"right-" if s.get("button") == "right" else ""}clicked about {s["x"]:.0%} across, {s["y"]:.0%} down'
        elif s["kind"] == "type":
            what = f'typed "{s["text"]}"' if s.get("text") else "typed something private (ask the user for it)"
        elif s["kind"] == "key":
            what = f'pressed {s["key"]}'
        elif s["kind"] == "scroll":
            what = f'scrolled {s["dir"]} {s["n"]} time(s)'
        else:
            continue
        out.append(f"{i}. {where}: {what}")
    return " ".join(out)  # one line: buddy sends tasks to Freefall line by line


class Recorder:
    """Records the user's own clicks and keys (never injected ones) until stop()."""

    def __init__(self, private_titles=("password", "sign in", "log in", "login", "bank", "otp")):
        self.events, self.private_titles, self._stop = [], private_titles, None
        self.recording = False

    def _where(self):
        try:
            from freefall.cli import foreground_app, foreground_title
            return foreground_app() or "", foreground_title() or ""
        except Exception:
            return "", ""

    def _add(self, kind, **kw):
        app, title = self._where()
        if kind == "char" and any(k in title.lower() for k in self.private_titles):
            kw["text"] = ""  # typing on a sign-in / banking window is not kept
            if self.events and self.events[-1]["kind"] == "char" and not self.events[-1]["text"]:
                return
        self.events.append({"kind": kind, "app": app, "title": title, "t": time.time(), **kw})

    def start(self):
        self.events, self.recording = [], True
        threading.Thread(target=self._run_mac if sys.platform == "darwin" else self._run_win, daemon=True).start()

    def stop(self):
        self.recording = False
        if self._stop:
            self._stop()
        return merge(self.events)

    # ------------------------------------------------------------------ Windows
    def _run_win(self):
        import ctypes
        from ctypes import wintypes
        u, k = ctypes.windll.user32, ctypes.windll.kernel32
        LRESULT = ctypes.c_ssize_t
        u.CallNextHookEx.restype = LRESULT
        u.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        Proc = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

        class MS(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long), ("data", wintypes.DWORD),
                        ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        class KB(ctypes.Structure):
            _fields_ = [("vk", wintypes.DWORD), ("scan", wintypes.DWORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

        sw, sh = u.GetSystemMetrics(0) or 1, u.GetSystemMetrics(1) or 1
        names = {0x0D: "return", 0x09: "tab", 0x1B: "escape", 0x08: "backspace", 0x2E: "delete", 0x25: "left",
                 0x26: "up", 0x27: "right", 0x28: "down", 0x24: "home", 0x23: "end", 0x21: "page up", 0x22: "page down"}
        down = lambda vk: bool(u.GetAsyncKeyState(vk) & 0x8000)

        def mouse(n, w, l):
            if n == 0:
                m = ctypes.cast(l, ctypes.POINTER(MS)).contents
                if not m.flags & 1:  # not injected (buddy's own clicks are not the lesson)
                    if w in (0x201, 0x204):  # left / right button down
                        self._add("click", x=m.x / sw, y=m.y / sh, button="left" if w == 0x201 else "right")
                    elif w == 0x20A:  # wheel
                        self._add("scroll", dir="up" if ctypes.c_short(m.data >> 16).value > 0 else "down", n=1)
            return u.CallNextHookEx(None, n, w, l)

        def key(n, w, l):
            if n == 0 and w in (0x100, 0x104):  # key down / sys key down
                kb = ctypes.cast(l, ctypes.POINTER(KB)).contents
                if not kb.flags & 0x10 and kb.vk not in (0x10, 0x11, 0x12, 0x5B, 0x5C, 0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5):
                    mods = [m for m, vk in (("control", 0x11), ("alt", 0x12), ("win", 0x5B)) if down(vk)]
                    ch = u.MapVirtualKeyW(kb.vk, 2) & 0xFFFF
                    if kb.vk in names or mods:
                        name = names.get(kb.vk) or (chr(ch).lower() if ch else f"key {kb.vk}")
                        self._add("key", key="+".join(mods + (["shift"] if down(0x10) and mods else []) + [name]))
                    elif ch:
                        c = chr(ch)
                        shift = down(0x10) ^ bool(u.GetKeyState(0x14) & 1)  # shift xor caps lock
                        # ponytail: US layout for shifted symbols; letters and digits are right on any layout
                        c = c.upper() if shift else c.lower()
                        if down(0x10) and not c.isalpha():
                            c = dict(zip("1234567890-=[];',./`\\", '!@#$%^&*()_+{}:"<>?~|')).get(c, c)
                        self._add("char", text=c)
            return u.CallNextHookEx(None, n, w, l)

        mp, kp = Proc(mouse), Proc(key)  # keep the callbacks alive
        hm = u.SetWindowsHookExW(14, mp, k.GetModuleHandleW(None), 0)
        hk = u.SetWindowsHookExW(13, kp, k.GetModuleHandleW(None), 0)
        tid = k.GetCurrentThreadId()
        self._stop = lambda: u.PostThreadMessageW(tid, 0x12, 0, 0)  # WM_QUIT
        msg = wintypes.MSG()
        while self.recording and u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        u.UnhookWindowsHookEx(hm)
        u.UnhookWindowsHookEx(hk)

    # ------------------------------------------------------------------ macOS
    def _run_mac(self):
        import Quartz
        from AppKit import NSScreen
        frame = NSScreen.mainScreen().frame()
        sw, sh = frame.size.width or 1, frame.size.height or 1
        names = {36: "return", 48: "tab", 53: "escape", 51: "backspace", 117: "delete", 123: "left", 124: "right",
                 125: "down", 126: "up", 115: "home", 119: "end", 116: "page up", 121: "page down"}

        def cb(proxy, kind, ev, ref):
            if kind in (Quartz.kCGEventTapDisabledByTimeout, Quartz.kCGEventTapDisabledByUserInput):
                Quartz.CGEventTapEnable(tap, True)
                return ev
            if Quartz.CGEventGetIntegerValueField(ev, Quartz.kCGEventSourceStateID) == Quartz.kCGEventSourceStatePrivate:
                return ev  # posted by a program, not typed by you
            if kind in (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventRightMouseDown):
                p = Quartz.CGEventGetLocation(ev)
                self._add("click", x=p.x / sw, y=p.y / sh, button="left" if kind == Quartz.kCGEventLeftMouseDown else "right")
            elif kind == Quartz.kCGEventScrollWheel:
                d = Quartz.CGEventGetIntegerValueField(ev, Quartz.kCGScrollWheelEventDeltaAxis1)
                if d:
                    self._add("scroll", dir="up" if d > 0 else "down", n=1)
            elif kind == Quartz.kCGEventKeyDown:
                code = Quartz.CGEventGetIntegerValueField(ev, Quartz.kCGKeyboardEventKeycode)
                flags = Quartz.CGEventGetFlags(ev)
                mods = [m for m, f in (("command", Quartz.kCGEventFlagMaskCommand), ("control", Quartz.kCGEventFlagMaskControl),
                                       ("option", Quartz.kCGEventFlagMaskAlternate)) if flags & f]
                _, text = Quartz.CGEventKeyboardGetUnicodeString(ev, 4, None, None)
                if code in names or mods:
                    self._add("key", key="+".join(mods + [names.get(code) or (text or f"key {code}").lower()]))
                elif text:
                    self._add("char", text=text)
            return ev

        mask = (Quartz.CGEventMaskBit(Quartz.kCGEventLeftMouseDown) | Quartz.CGEventMaskBit(Quartz.kCGEventRightMouseDown)
                | Quartz.CGEventMaskBit(Quartz.kCGEventKeyDown) | Quartz.CGEventMaskBit(Quartz.kCGEventScrollWheel))
        tap = Quartz.CGEventTapCreate(Quartz.kCGSessionEventTap, Quartz.kCGHeadInsertEventTap,
                                      Quartz.kCGEventTapOptionListenOnly, mask, cb, None)
        if tap is None:
            print("[teach] can't watch input: allow Input Monitoring for this app in System Settings")
            self.recording = False
            return
        loop = Quartz.CFRunLoopGetCurrent()
        Quartz.CFRunLoopAddSource(loop, Quartz.CFMachPortCreateRunLoopSource(None, tap, 0), Quartz.kCFRunLoopCommonModes)
        Quartz.CGEventTapEnable(tap, True)
        self._stop = lambda: Quartz.CFRunLoopStop(loop)
        Quartz.CFRunLoopRun()


def selftest():
    ev = [{"kind": "click", "x": 0.5, "y": 0.25, "app": "chrome", "title": "Workday"},
          {"kind": "char", "text": "h", "app": "chrome", "title": "Workday"},
          {"kind": "char", "text": "i", "app": "chrome", "title": "Workday"},
          {"kind": "key", "key": "return", "app": "chrome", "title": "Workday"},
          {"kind": "scroll", "dir": "down", "n": 1, "app": "chrome", "title": ""},
          {"kind": "scroll", "dir": "down", "n": 1, "app": "chrome", "title": ""}]
    steps = merge(ev)
    assert [s["kind"] for s in steps] == ["click", "type", "key", "scroll"] and steps[1]["text"] == "hi" and steps[3]["n"] == 2
    d = describe("timesheet", steps)
    assert '1. In chrome ("Workday"): clicked about 50% across, 25% down' in d and 'typed "hi"' in d and "scrolled down 2" in d
    assert STOP.match("done, call it timesheet")["name"] == "timesheet" and STOP.match("that's it")
    assert START.match("watch me") and not START.match("watch the video")
    assert RUN.match("do my time sheet")["name"] == "time sheet"
    assert find("time sheet", {"timesheet": {}}) == "timesheet" and find("lunch order", {"timesheet": {}}) is None
    assert FORGET.match("forget the timesheet routine")["name"] == "timesheet"


if __name__ == "__main__":
    selftest()
    print("teach selftest ok")
