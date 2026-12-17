"""Proactive Jarvis: speaks up on its own, rarely.
  - Meetings: "Your Standup meeting starts in 5 minutes. Want me to join it?" (once per meeting)
  - Daily briefing: the first time you wake it each day, after its reply: today's meetings.
  - Long tasks: hands-lane jobs announce themselves when they finish (buddy_hands).
Calendar: the macOS Calendar app (all your accounts in it) via EventKit. On Windows the new Outlook has
no local calendar to read, so meetings and the briefing are off there (see BUDDY-TODO).
BUDDY_PROACTIVE=off silences all of it; BUDDY_MEETING_MIN (default 5) is the warning time.
"""
import datetime as dt
import os
import re
import sys
import threading
import time

LINK = re.compile(r"https://[^\s<>\"]*(?:teams\.microsoft\.com|teams\.live\.com|zoom\.us|meet\.google\.com|webex\.com)[^\s<>\"]*")
BRIEFED = os.path.expanduser("~/.freefall/briefed.txt")


def enabled():
    return os.environ.get("BUDDY_PROACTIVE", "").lower() not in ("off", "0", "no")


class Calendar:
    """Today's events from the Mac Calendar app; empty list elsewhere or without permission."""

    def __init__(self):
        self.store, self.ok = None, False
        if sys.platform != "darwin":
            return
        try:
            import EventKit
            self.store = EventKit.EKEventStore.alloc().init()
            done = threading.Event()

            def granted(ok, err):
                self.ok = bool(ok)
                done.set()
            if hasattr(self.store, "requestFullAccessToEventsWithCompletion_"):  # macOS 14+
                self.store.requestFullAccessToEventsWithCompletion_(granted)
            else:
                self.store.requestAccessToEntityType_completion_(EventKit.EKEntityTypeEvent, granted)
            done.wait(60)
            if not self.ok:
                print("[proactive] no Calendar access: allow it in System Settings > Privacy & Security > Calendars")
        except Exception as e:
            print(f"[proactive] calendar unavailable: {e}")

    def events(self, start, end):
        """[(start datetime, title, meeting link or None)] between start and end, all-day events left out."""
        if not self.ok:
            return []
        from Foundation import NSDate
        pred = self.store.predicateForEventsWithStartDate_endDate_calendars_(
            NSDate.dateWithTimeIntervalSince1970_(start.timestamp()), NSDate.dateWithTimeIntervalSince1970_(end.timestamp()), None)
        out = []
        for ev in self.store.eventsMatchingPredicate_(pred) or []:
            if ev.isAllDay():
                continue
            when = dt.datetime.fromtimestamp(ev.startDate().timeIntervalSince1970())
            text = " ".join(str(x or "") for x in (ev.URL() and ev.URL().absoluteString(), ev.location(), ev.notes()))
            link = LINK.search(text)
            out.append((when, str(ev.title() or "a meeting"), link[0] if link else None))
        return sorted(out)


def spoken_time(t):
    return t.strftime("%I:%M %p").lstrip("0").replace(":00 ", " ")


def briefing(events, now):
    """'Good morning. You have 3 meetings today; the first is Standup at 10 AM.'"""
    part = "Good morning" if now.hour < 12 else "Good afternoon" if now.hour < 17 else "Good evening"
    ahead = [e for e in events if e[0] >= now]
    if not ahead:
        return f"{part}. No more meetings today."
    first = ahead[0]
    n = len(ahead)
    return f"{part}. You have {n} meeting{'s' if n > 1 else ''} left today; the next is {first[1]} at {spoken_time(first[0])}."


def due_briefing(today=None):
    """True the first time this is asked on a given day (remembered across restarts)."""
    today = today or time.strftime("%Y-%m-%d")
    try:
        if open(BRIEFED, encoding="utf-8").read().strip() == today:
            return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(BRIEFED), exist_ok=True)
    with open(BRIEFED, "w", encoding="utf-8") as f:
        f.write(today)
    return True


class Proactive:
    """Checks the calendar every minute; say(text, context) speaks and remembers what a follow-up refers to."""

    def __init__(self, say, quiet=lambda: False):
        self.say, self.quiet = say, quiet
        self.cal = Calendar() if enabled() else None
        self.warned = set()
        self.lead = float(os.environ.get("BUDDY_MEETING_MIN", "5"))
        if self.cal and self.cal.ok:
            threading.Thread(target=self._run, daemon=True).start()

    def today(self):
        now = dt.datetime.now()
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return self.cal.events(start, start + dt.timedelta(days=1)) if self.cal else []

    def briefing(self):
        """Today's briefing text, or None when there is no calendar or it was given already today."""
        if not (self.cal and self.cal.ok) or not due_briefing():
            return None
        return briefing(self.today(), dt.datetime.now())

    def _run(self):
        while True:
            try:
                now = dt.datetime.now()
                for when, title, link in self.cal.events(now, now + dt.timedelta(minutes=self.lead + 1)):
                    key = (when.isoformat(), title)
                    mins = round((when - now).total_seconds() / 60)
                    if key in self.warned or mins < 0 or self.quiet():
                        continue
                    self.warned.add(key)
                    soon = "now" if mins <= 0 else f"in {mins} minute{'s' if mins != 1 else ''}"
                    text = f"Your {title} meeting starts {soon}." + (" Want me to join it?" if link else "")
                    self.say(text, f"You just told the user: '{text}'" + (f" The meeting link is {link}." if link else ""))
            except Exception as e:
                print(f"[proactive] {e}")
            time.sleep(60)


def selftest():
    now = dt.datetime(2026, 12, 17, 9, 0)
    evs = [(dt.datetime(2026, 12, 17, 10, 0), "Standup", None), (dt.datetime(2026, 12, 17, 14, 30), "Review", None)]
    assert briefing(evs, now) == "Good morning. You have 2 meetings left today; the next is Standup at 10 AM."
    assert briefing([], dt.datetime(2026, 12, 17, 18)) == "Good evening. No more meetings today."
    assert spoken_time(dt.datetime(2026, 1, 1, 14, 30)) == "2:30 PM"
    assert LINK.search("join https://teams.microsoft.com/l/meetup-join/abc here")[0].endswith("abc")


if __name__ == "__main__":
    selftest()
    print("proactive selftest ok")
