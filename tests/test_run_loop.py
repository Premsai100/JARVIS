"""run --loop helpers: instant commands without a model, Windows open, kill switch re-arm."""

from types import SimpleNamespace

from freefall.cli import instant_lines, windows_open_lines
from freefall.safety.killswitch import KillSwitch

FRAME = SimpleNamespace(width=1024, height=576)


def test_scroll_is_instant():
    lines = instant_lines("scroll down", FRAME, None, None, platform="windows")
    assert lines and lines[0].startswith("scroll ")


def test_open_becomes_start_menu_steps_on_windows():
    lines = instant_lines("open notepad", FRAME, None, None, platform="windows")
    assert lines == windows_open_lines(lines[2].split(" ", 1)[1].strip('"'))
    assert lines[0] == "press cmd" and lines[-1] == "press return" and "notepad" in lines[2].lower()


def test_browser_shortcut_only_in_a_browser():
    assert instant_lines("new tab", FRAME, None, "chrome", platform="windows") == ["press control+t"]
    assert instant_lines("new tab", FRAME, None, "notepad", platform="windows") is None


def test_real_tasks_go_to_the_planner():
    assert instant_lines("open notepad and type hello", FRAME, None, None, platform="windows") is None
    assert instant_lines("what is on my screen", FRAME, None, None, platform="windows") is None


def test_killswitch_rearms():
    k = KillSwitch()
    k.trigger("Esc pressed twice")
    assert k.stopped
    k.reset()
    assert not k.stopped and k.reason is None


def test_spoken_requests_still_match():
    from freefall.cli import spoken

    assert spoken("Can you open the Chrome once?") == "open Chrome"
    assert spoken("So can you open a new tab?") == "new tab"
    assert spoken("Now open the Chrome in full screen.") == "open Chrome in full screen"
    assert instant_lines("Can you open a new tab?", FRAME, None, "chrome", platform="windows") == ["press control+t"]
    assert instant_lines("Can you open the Microsoft Edge?", FRAME, None, None, platform="windows")[2] == 'type "Microsoft Edge"'
    assert instant_lines("Now open the Chrome in full screen.", FRAME, None, None, platform="windows") is None


def test_spoken_lead_words():
    from freefall.cli import spoken

    assert spoken("But open notepad.") == "open notepad"
    assert spoken("Yeah, um, scroll down") == "scroll down"


def test_fillers_inside_are_dropped():
    assert instant_lines("um, can you open uh Chrome?", FRAME, None, None, platform="windows")[2] == 'type "Chrome"'


def test_private_spend_undo_commands():
    from freefall.cli import PRIVATE_OFF, PRIVATE_ON, UNDO, _SPEND, spoken

    assert spoken("Jarvis go private please").lower().replace("jarvis ", "") in PRIVATE_ON
    assert "back" in PRIVATE_OFF and "undo that" in UNDO
    assert _SPEND.search("how much have i spent today") and _SPEND.search("what did it cost today")
    assert not _SPEND.search("open the cost sheet")


def test_spend_ledger(tmp_path):
    from freefall import spend

    assert spend.price("anthropic:claude-haiku-5-5", 1_000_000, 0) == 0.10
    assert spend.price("unknown-model", 10, 10) == 0.0
    spend.add(tmp_path, 0.25)
    assert abs(spend.add(tmp_path, 0.5) - 0.75) < 1e-9
    assert spend.spoken_total(tmp_path, 2) == "About $0.75 today. Your daily limit is $2.00."
