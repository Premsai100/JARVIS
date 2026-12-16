"""settle_quiet_s: after an action, wait until the screen stops changing
(an app still opening), not just for its first change."""

import asyncio
from types import SimpleNamespace

from freefall.brain.loop import Brain, BrainConfig
from freefall.capture.ring import FrameRing
from freefall.clock import SessionClock
from freefall.types import Frame


def settle_seconds(quiet: float, changes: int) -> float:
    clock, ring = SessionClock(), FrameRing()
    me = SimpleNamespace(
        cfg=BrainConfig(dry_run=False, app_response_timeout_s=1.0, settle_quiet_s=quiet, settle_max_s=2.0),
        clock=clock, ring=ring, feedback=[], _last_dispatch_t=0.0, _last_dispatch_client_t=None,
        _last_posted_client_t=None, _last_mutating_cmd=None, _moved_since_mutation=lambda _t: True,
    )

    async def go():
        async def screen():  # the app redraws `changes` times, 0.1 s apart
            for i in range(changes):
                await asyncio.sleep(0.1)
                ring.push(Frame(jpeg=b"", width=1, height=1, t=clock.now(), seq=i + 1))

        task = asyncio.create_task(screen())
        start = clock.now()
        await Brain._settle(me)
        took = clock.now() - start
        task.cancel()
        return took

    return asyncio.run(go())


def test_settle_returns_at_first_change_when_off():
    assert settle_seconds(0.0, changes=5) < 0.3


def test_settle_waits_for_the_screen_to_be_still():
    took = settle_seconds(0.25, changes=5)
    assert 0.7 < took < 1.2  # last change at 0.5 s, then 0.25 s of stillness


def test_settle_is_capped():
    assert settle_seconds(0.25, changes=40) < 2.6
