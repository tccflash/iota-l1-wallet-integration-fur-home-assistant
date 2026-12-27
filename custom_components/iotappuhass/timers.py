"""Turn received IOTA into running time."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from .const import (
    CONF_TIME_PER_IOTA,
    CONF_TIME_UNIT,
    CONF_TIMER_MODE,
    DEFAULT_TIME_PER_IOTA,
    DEFAULT_TIME_UNIT,
    DEFAULT_TIMER_MODE,
    MODE_PARALLEL,
    TIMER_COUNT,
    UNIT_MILLISECONDS,
)

# Keeps dates valid even if someone sends an enormous amount.
MAX_REMAINING = timedelta(days=365)


@dataclass(frozen=True, slots=True, kw_only=True)
class Timer:
    """A started timer. It is over once `ends` has passed."""

    ends: datetime
    duration: timedelta
    amount: Decimal

    def to_json(self) -> dict[str, Any]:
        """Return a storable form."""
        return {
            "ends": self.ends.isoformat(),
            "duration": self.duration.total_seconds(),
            "amount": str(self.amount),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Timer:
        """Restore a timer."""
        return cls(
            ends=datetime.fromisoformat(data["ends"]),
            duration=timedelta(seconds=data["duration"]),
            amount=Decimal(data["amount"]),
        )


type Timers = tuple[Timer | None, ...]

NO_TIMERS: Timers = (None,) * TIMER_COUNT


def _duration(amount: Decimal, options: Mapping[str, Any]) -> timedelta:
    rate = Decimal(str(options.get(CONF_TIME_PER_IOTA, DEFAULT_TIME_PER_IOTA)))
    seconds = amount * rate
    if options.get(CONF_TIME_UNIT, DEFAULT_TIME_UNIT) == UNIT_MILLISECONDS:
        seconds /= 1000
    return timedelta(
        seconds=float(min(seconds, Decimal(MAX_REMAINING.total_seconds())))
    )


def add_payment(
    timers: Timers, amount: Decimal, options: Mapping[str, Any], now: datetime
) -> Timers:
    """Return the timers after a payment."""
    duration = _duration(amount, options)
    if not duration:
        return timers
    running = {
        index: timer
        for index, timer in enumerate(timers)
        if timer is not None and timer.ends > now
    }
    index = 0
    if options.get(CONF_TIMER_MODE, DEFAULT_TIMER_MODE) == MODE_PARALLEL:
        # First free timer. If all are running, paid time must not be lost: extend
        # the one that ends first.
        index = next(
            (i for i in range(TIMER_COUNT) if i not in running),
            min(running, key=lambda i: running[i].ends, default=0),
        )
    if current := running.get(index):
        ends = min(current.ends + duration, now + MAX_REMAINING)
        duration = current.duration + (ends - current.ends)
        amount += current.amount
    else:
        ends = now + duration
    timer = Timer(ends=ends, duration=duration, amount=amount)
    return (*timers[:index], timer, *timers[index + 1 :])
