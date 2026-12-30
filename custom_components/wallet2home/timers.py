"""Turn received coins into running time."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from .const import (
    CONF_MINIMUM,
    CONF_RATE_AMOUNT,
    CONF_RATE_CURRENCY,
    CONF_TIME_PER_IOTA,
    CONF_TIME_UNIT,
    CONF_TIMER_MODE,
    CURRENCY_EUR,
    CURRENCY_USD,
    DEFAULT_MINIMUM,
    DEFAULT_RATE_AMOUNT,
    DEFAULT_TIME_PER_IOTA,
    DEFAULT_TIME_UNIT,
    DEFAULT_TIMER_MODE,
    MODE_PARALLEL,
    TIMER_COUNT,
    UNIT_MILLISECONDS,
    UNIT_MINUTES,
    UNIT_SECONDS,
)
from .price import Price

ZERO = Decimal(0)

_SECONDS = {
    UNIT_MILLISECONDS: Decimal("0.001"),
    UNIT_SECONDS: Decimal(1),
    UNIT_MINUTES: Decimal(60),
}

# Keeps dates valid even if someone sends an enormous amount.
MAX_REMAINING = timedelta(days=365)

# A started timer runs at least this long. Otherwise a tiny payment could be over
# before its state is written, and no automation would notice it.
MIN_DURATION = timedelta(seconds=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class Timer:
    """A started timer. It is over once `ends` has passed."""

    ends: datetime
    duration: timedelta
    amount: Decimal  # native coin of the network
    token: Decimal = ZERO  # accepted stablecoin

    def to_json(self) -> dict[str, Any]:
        """Return a storable form."""
        return {
            "ends": self.ends.isoformat(),
            "duration": self.duration.total_seconds(),
            "amount": str(self.amount),
            "token": str(self.token),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Timer:
        """Restore a timer."""
        return cls(
            ends=datetime.fromisoformat(data["ends"]),
            duration=timedelta(seconds=data["duration"]),
            amount=Decimal(data["amount"]),
            token=Decimal(data.get("token", 0)),
        )


type Timers = tuple[Timer | None, ...]

NO_TIMERS: Timers = (None,) * TIMER_COUNT


def needs_price(options: Mapping[str, Any]) -> bool:
    """Return whether the running time depends on the market price."""
    return options.get(CONF_RATE_CURRENCY) in (CURRENCY_EUR, CURRENCY_USD)


def seconds_per_coin(options: Mapping[str, Any], price: Price | None) -> Decimal | None:
    """Return the running time one coin buys, or None if the price is missing."""
    seconds = Decimal(str(options.get(CONF_TIME_PER_IOTA, DEFAULT_TIME_PER_IOTA)))
    seconds *= _SECONDS[options.get(CONF_TIME_UNIT, DEFAULT_TIME_UNIT)]
    seconds /= Decimal(str(options.get(CONF_RATE_AMOUNT, DEFAULT_RATE_AMOUNT)))
    if needs_price(options):
        if price is None:
            return None
        seconds *= price.in_currency(options[CONF_RATE_CURRENCY])
    return seconds


def is_below_minimum(
    amount: Decimal, options: Mapping[str, Any], price: Price | None
) -> bool | None:
    """Return whether a payment is too small for a timer, None if not known yet."""
    minimum = Decimal(str(options.get(CONF_MINIMUM, DEFAULT_MINIMUM)))
    if not minimum:
        return False
    if needs_price(options):
        if price is None:
            return None
        amount *= price.in_currency(options[CONF_RATE_CURRENCY])
    return amount < minimum


def add_payment(
    timers: Timers,
    seconds: Decimal,
    options: Mapping[str, Any],
    now: datetime,
    *,
    amount: Decimal = ZERO,
    token: Decimal = ZERO,
    index: int | None = None,
) -> Timers:
    """Return the timers after `amount` or `token` was paid for some seconds.

    The settings decide which timer that is, unless there is an `index`.
    """
    seconds = min(seconds, Decimal(MAX_REMAINING.total_seconds()))
    duration = timedelta(seconds=float(seconds))
    running = {
        index: timer
        for index, timer in enumerate(timers)
        if timer is not None and timer.ends > now
    }
    if index is not None:
        pass
    elif options.get(CONF_TIMER_MODE, DEFAULT_TIMER_MODE) == MODE_PARALLEL:
        # First free timer. If all are running, paid time must not be lost: extend
        # the one that ends first.
        index = next(
            (i for i in range(TIMER_COUNT) if i not in running),
            min(running, key=lambda i: running[i].ends, default=0),
        )
    else:
        index = 0
    if current := running.get(index):
        ends = min(current.ends + duration, now + MAX_REMAINING)
        duration = current.duration + (ends - current.ends)
        amount += current.amount
        token += current.token
    else:
        duration = max(duration, MIN_DURATION)
        ends = now + duration
    timer = Timer(ends=ends, duration=duration, amount=amount, token=token)
    return (*timers[:index], timer, *timers[index + 1 :])
