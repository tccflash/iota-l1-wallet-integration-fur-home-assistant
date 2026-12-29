"""Data update coordinator for the IOTAppuHASS integration."""

from __future__ import annotations

import asyncio
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .client import Direction, NodeError, StakeSummary, Transaction
from .const import (
    CONF_ADDRESS,
    CONF_INCOMING_HOLD,
    CONF_NODE_URL,
    CONF_SCAN_INTERVAL,
    DEFAULT_INCOMING_HOLD,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .income import Income, Period, Totals, add_income
from .networks import network_of
from .price import Price, price_coordinator
from .timers import (
    NO_TIMERS,
    Timer,
    Timers,
    add_payment,
    is_below_minimum,
    seconds_per_coin,
)

_LOGGER = logging.getLogger(__name__)

# Limits per direction: when looking for the last transaction of a new wallet, and
# when catching up from a known point, where nothing may be skipped.
MAX_PAGES_NEW = 5
MAX_PAGES_CATCH_UP = 50

# The public endpoint is a group of nodes that can lag or order transactions
# differently. This much is therefore read again each time and matched by digest.
OVERLAP = timedelta(minutes=10)

STORAGE_VERSION = 1

type IotappuhassConfigEntry = ConfigEntry[IotappuhassCoordinator]


def wallet_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Return the store for what must survive a restart."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}")


def _transaction_to_json(transaction: Transaction) -> dict[str, Any]:
    return asdict(transaction) | {
        "amount": str(transaction.amount),
        "fee": None if transaction.fee is None else str(transaction.fee),
        "timestamp": transaction.timestamp.isoformat(),
    }


def _transaction_from_json(data: dict[str, Any]) -> Transaction:
    return Transaction(
        digest=data["digest"],
        direction=Direction(data["direction"]),
        amount=Decimal(data["amount"]),
        timestamp=datetime.fromisoformat(data["timestamp"]),
        counterparties=tuple(data["counterparties"]),
        fee=None if data["fee"] is None else Decimal(data["fee"]),
        is_stake=data["is_stake"],
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Progress:
    """How far the transactions of one direction were processed."""

    # Last relevant transaction. Kept because public nodes prune old ones (after
    # about 100 days on mainnet).
    last: Transaction | None = None
    # Newest transaction seen, relevant or not.
    newest: datetime | None = None
    # Newest transaction when the wallet was added. Nothing up to it is new.
    baseline: datetime | None = None
    # Relevant transactions already handled within OVERLAP before `newest`.
    handled: dict[str, datetime] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        """Return a storable form."""
        return {
            "last": self.last and _transaction_to_json(self.last),
            "newest": self.newest and self.newest.isoformat(),
            "baseline": self.baseline and self.baseline.isoformat(),
            "handled": {k: v.isoformat() for k, v in self.handled.items()},
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Progress:
        """Restore the progress."""
        return cls(
            last=data["last"] and _transaction_from_json(data["last"]),
            newest=data["newest"] and datetime.fromisoformat(data["newest"]),
            baseline=data["baseline"] and datetime.fromisoformat(data["baseline"]),
            handled={k: datetime.fromisoformat(v) for k, v in data["handled"].items()},
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Payment:
    """A newly received payment."""

    transaction: Transaction
    price: Price | None  # when it was noticed
    below_minimum: bool | None  # None if that depends on an unknown price


@dataclass(frozen=True, slots=True, kw_only=True)
class WalletData:
    """Everything the entities show."""

    balance: Decimal
    stakes: StakeSummary
    last_outgoing: Transaction | None
    last_incoming: Transaction | None
    incoming_until: datetime | None
    timers: Timers
    income: Income
    payments: tuple[Payment, ...]  # new since the previous update


class IotappuhassCoordinator(DataUpdateCoordinator[WalletData]):
    """Poll one wallet."""

    config_entry: IotappuhassConfigEntry

    def __init__(self, hass: HomeAssistant, entry: IotappuhassConfigEntry) -> None:
        """Initialize the coordinator."""
        options = entry.options
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=timedelta(
                seconds=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.address: str = entry.data[CONF_ADDRESS]
        self.network = network_of(entry.data)
        self.wallet_id = self.network.wallet_id(self.address)
        self._hold = timedelta(
            seconds=options.get(CONF_INCOMING_HOLD, DEFAULT_INCOMING_HOLD)
        )
        self._client = self.network.client(
            async_get_clientsession(hass),
            options.get(CONF_NODE_URL, self.network.node_url),
        )
        self._store = wallet_store(hass, entry.entry_id)
        # None until the wallet was read once: what it holds then is no new payment.
        self._progress: dict[Direction, Progress] | None = None
        self._timers: Timers = NO_TIMERS
        # Received amounts that cannot become time yet because the price is missing.
        self._waiting: tuple[Decimal, ...] = ()
        self._income: Income = {}
        # Time and amount of payments not yet counted in euro and dollar, because
        # the price is missing.
        self._unvalued: tuple[tuple[datetime, Decimal], ...] = ()
        self.prices = price_coordinator(hass)

    @property
    def price(self) -> Price | None:
        """Return the price of the wallet's coin, or None if it is not known."""
        return self.prices.get(self.network.key)

    async def _async_setup(self) -> None:
        """Load progress and timers."""
        if stored := await self._store.async_load():
            self._progress = {
                direction: Progress.from_json(stored["progress"][direction])
                for direction in Direction
            }
            self._timers = tuple(
                Timer.from_json(timer) if timer else None for timer in stored["timers"]
            )
            self._waiting = tuple(map(Decimal, stored.get("waiting", ())))
            self._income = {
                Period(period): Totals.from_json(totals)
                for period, totals in stored.get("income", {}).items()
            }
            self._unvalued = tuple(
                (datetime.fromisoformat(when), Decimal(amount))
                for when, amount in stored.get("unvalued", ())
            )

    @callback
    def async_follow_price(self) -> None:
        """Keep the price up to date: any payment is valued when it arrives."""
        self.config_entry.async_on_unload(
            self.prices.async_add_listener(self._price_updated)
        )

    @callback
    def _price_updated(self) -> None:
        if (self._waiting or self._unvalued) and self.price:
            self.config_entry.async_create_task(
                self.hass, self.async_request_refresh(), "process waiting payments"
            )

    def _start_timers(self, now: datetime) -> None:
        """Turn the waiting payments into running time if possible."""
        options, price = self.config_entry.options, self.price
        rate = seconds_per_coin(options, price)
        if rate is None:
            return
        for amount in self._waiting:
            if not is_below_minimum(amount, options, price):
                self._timers = add_payment(self._timers, amount, rate, options, now)
        self._waiting = ()

    def _value_income(self) -> None:
        """Count waiting payments in euro and dollar if possible."""
        if (price := self.price) is None:
            return
        for when, amount in self._unvalued:
            self._income = add_income(
                self._income, when, eur=amount * price.eur, usd=amount * price.usd
            )
        self._unvalued = ()

    async def _scan(self, direction: Direction) -> tuple[Progress, list[Transaction]]:
        """Return the new progress and unhandled transactions, oldest first."""
        old = self._progress[direction] if self._progress else Progress()
        newest = old.newest
        found: dict[str, Transaction] = {}
        cursor: str | None = None
        finished = False
        catching_up = self._progress is not None
        floor = old.newest - OVERLAP if old.newest else None
        for _ in range(MAX_PAGES_CATCH_UP if catching_up else MAX_PAGES_NEW):
            page = await self._client.get_transactions(self.address, direction, cursor)
            for timestamp, transaction in page.items:
                newest = max(newest or timestamp, timestamp)
                if catching_up:
                    finished = floor is not None and timestamp < floor
                else:
                    finished = bool(found) and timestamp < newest - OVERLAP
                if finished:
                    break
                if transaction:
                    found[transaction.digest] = transaction
            cursor = page.next_cursor
            if finished or cursor is None:
                break
        else:
            if catching_up:
                _LOGGER.warning(
                    "Too many %s transactions at once, the oldest were skipped",
                    direction,
                )

        new = sorted(
            (
                t
                for digest, t in found.items()
                if digest not in old.handled
                and not (old.baseline and t.timestamp <= old.baseline)
            ),
            key=lambda t: t.timestamp,
        )
        last = old.last
        for transaction in new:
            if last is None or transaction.timestamp >= last.timestamp:
                last = transaction
        handled = old.handled | {t.digest: t.timestamp for t in new}
        return (
            Progress(
                last=last,
                newest=newest,
                baseline=old.baseline if catching_up else newest,
                handled={
                    digest: timestamp
                    for digest, timestamp in handled.items()
                    if newest and timestamp >= newest - OVERLAP
                },
            ),
            new,
        )

    async def _async_update_data(self) -> WalletData:
        """Fetch the wallet."""
        try:
            (
                balance,
                stakes,
                (outgoing, _),
                (incoming, payments),
            ) = await asyncio.gather(
                self._client.get_balance(self.address),
                self._client.get_stakes(self.address),
                self._scan(Direction.OUTGOING),
                self._scan(Direction.INCOMING),
            )
        except NodeError as err:
            raise UpdateFailed(f"{self.network.name} node error: {err}") from err

        # From here on nothing can fail halfway: payments, timers, income and progress
        # are stored together, so that each payment counts exactly once.
        now = dt_util.utcnow()
        price = self.price
        incoming_until = self.data.incoming_until if self.data else None
        if self._progress is None:
            payments = []
        if payments:
            incoming_until = now + self._hold
            self._waiting += tuple(payment.amount for payment in payments)
            self._unvalued += tuple((p.timestamp, p.amount) for p in payments)
            for payment in payments:
                self._income = add_income(
                    self._income, payment.timestamp, coins=payment.amount
                )
        elif self.data is None and incoming.last:
            # First update after a start: only a recent payment counts.
            incoming_until = incoming.last.timestamp + self._hold

        before = (self._waiting, self._unvalued)
        self._value_income()
        if self._waiting:
            self._start_timers(now)
            if payments and self._waiting:
                _LOGGER.warning(
                    "Payment received, but the %s price is unknown. "
                    "The timer starts once it is available",
                    self.network.coin,
                )

        progress = {Direction.OUTGOING: outgoing, Direction.INCOMING: incoming}
        if progress != self._progress or before != (self._waiting, self._unvalued):
            self._progress = progress
            await self._store.async_save(
                {
                    "progress": {k: v.to_json() for k, v in progress.items()},
                    "timers": [timer and timer.to_json() for timer in self._timers],
                    "waiting": [str(amount) for amount in self._waiting],
                    "income": {k: v.to_json() for k, v in self._income.items()},
                    "unvalued": [
                        (when.isoformat(), str(amount))
                        for when, amount in self._unvalued
                    ],
                }
            )

        return WalletData(
            balance=balance,
            stakes=stakes,
            last_outgoing=outgoing.last,
            last_incoming=incoming.last,
            incoming_until=incoming_until,
            timers=self._timers,
            income=self._income,
            payments=tuple(
                Payment(
                    transaction=payment,
                    price=price,
                    below_minimum=is_below_minimum(
                        payment.amount, self.config_entry.options, price
                    ),
                )
                for payment in payments
            ),
        )
