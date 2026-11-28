"""Pacing for one run's model calls: a sliding-window limit, a shared pause after a streak of
rate limits, and a cap on the calls a run may make. Numbers live in config.py.

All parallel calls of a run share one Pacer: the five reviewers go through the same window. The
pacer is kept in process memory by run id, so the stages of a run on the same server share it;
a fresh server starts a fresh window, and the call cap still holds because it is counted from
the run's own step records.
"""

from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import config

Clock = Callable[[], float]
Sleep = Callable[[float], Awaitable[None]]
WINDOW_S = 60.0


@dataclass
class Pacer:
    clock: Clock
    calls_per_minute: int = config.MODEL_CALLS_PER_MINUTE
    started: deque[float] = field(default_factory=deque)
    rate_limit_streak: int = 0
    paused_until: float = 0.0
    last_used: float = 0.0

    def wait_needed(self) -> float:
        """Seconds until the next call may start: the shared pause, then the window."""
        now = self.clock()
        while self.started and now - self.started[0] >= WINDOW_S:
            self.started.popleft()
        wait = max(0.0, self.paused_until - now)
        if len(self.started) >= self.calls_per_minute:
            wait = max(wait, self.started[0] + WINDOW_S - now)
        return wait

    async def acquire(self, sleep: Sleep, deadline: float | None = None) -> bool:
        """Wait for a free slot and take it. False when the wait would pass the deadline."""
        while (wait := self.wait_needed()) > 0:
            if deadline is not None and self.clock() + wait > deadline:
                return False
            await sleep(wait)
        now = self.clock()
        self.started.append(now)
        self.last_used = now
        return True

    def rate_limited(self) -> None:
        """Several rate limits in a row, from any step: every new call waits a few seconds."""
        self.rate_limit_streak += 1
        if self.rate_limit_streak >= config.RATE_LIMIT_STREAK:
            self.paused_until = max(self.paused_until, self.clock() + config.RATE_LIMIT_PAUSE_S)

    def answered(self) -> None:
        self.rate_limit_streak = 0


_PACERS: dict[str, Pacer] = {}


def pacer_for(run_id: str, clock: Clock) -> Pacer:
    """The run's shared pacer. Pacers idle for longer than the window are dropped."""
    now = clock()
    for key in [k for k, p in _PACERS.items() if now - p.last_used > 10 * WINDOW_S]:
        del _PACERS[key]
    pacer = _PACERS.get(run_id)
    if pacer is None or pacer.clock != clock:  # a bound method compares by its object
        pacer = Pacer(clock=clock)
        pacer.last_used = now
        _PACERS[run_id] = pacer
    return pacer


def forget_all() -> None:
    """Tests start each case with no shared state."""
    _PACERS.clear()
