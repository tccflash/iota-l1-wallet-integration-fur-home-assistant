"""Add up received payments per day, month and year."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from homeassistant.util import dt as dt_util

ZERO = Decimal(0)


class Period(StrEnum):
    """A calendar period in Home Assistant's time zone."""

    DAY = "day"
    MONTH = "month"
    YEAR = "year"


def period_start(period: Period, when: datetime) -> datetime:
    """Return the local start of the period `when` is in."""
    # Takes the date as it is, so it has to be the local one.
    start = dt_util.start_of_local_day(dt_util.as_local(when))
    if period is Period.DAY:
        return start
    first = start.date().replace(day=1)
    if period is Period.YEAR:
        first = first.replace(month=1)
    return dt_util.start_of_local_day(first)


@dataclass(frozen=True, slots=True, kw_only=True)
class Totals:
    """What was received in one period."""

    start: datetime
    coins: Decimal = ZERO  # native coin of the network
    token: Decimal = ZERO  # accepted stablecoin
    eur: Decimal = ZERO  # all coins together
    usd: Decimal = ZERO

    def to_json(self) -> dict[str, Any]:
        """Return a storable form."""
        return {
            "start": self.start.isoformat(),
            "iota": str(self.coins),  # stored under this name since 0.4.0
            "token": str(self.token),
            "eur": str(self.eur),
            "usd": str(self.usd),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Totals:
        """Restore the totals."""
        return cls(
            start=datetime.fromisoformat(data["start"]),
            coins=Decimal(data["iota"]),
            token=Decimal(data.get("token", 0)),
            eur=Decimal(data["eur"]),
            usd=Decimal(data["usd"]),
        )


# The latest period of each kind that had a payment.
type Income = Mapping[Period, Totals]


def current_totals(income: Income, period: Period, now: datetime) -> Totals:
    """Return the totals of the running period."""
    start = period_start(period, now)
    totals = income.get(period)
    return totals if totals and totals.start == start else Totals(start=start)


def add_income(
    income: Income,
    when: datetime,
    *,
    coins: Decimal = ZERO,
    token: Decimal = ZERO,
    eur: Decimal = ZERO,
    usd: Decimal = ZERO,
) -> Income:
    """Return the income after a payment received at `when`."""
    result = dict(income)
    for period in Period:
        old = income.get(period)
        if old and old.start > period_start(period, when):
            continue  # belongs to a period that is already over
        totals = current_totals(income, period, when)
        result[period] = Totals(
            start=totals.start,
            coins=totals.coins + coins,
            token=totals.token + token,
            eur=totals.eur + eur,
            usd=totals.usd + usd,
        )
    return result
