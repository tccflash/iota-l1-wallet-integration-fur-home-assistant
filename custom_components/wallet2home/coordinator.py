"""Data update coordinator for the Wallet2Home integration."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, replace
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
    CONF_PRICE_VALIDITY,
    CONF_SCAN_INTERVAL,
    DEFAULT_INCOMING_HOLD,
    DEFAULT_MANUAL_MINUTES,
    DEFAULT_PRICE_VALIDITY,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .income import ZERO, Income, Period, Totals, add_income
from .items import (
    Item,
    Offer,
    coins_of,
    difference_to,
    find_item,
    items_of,
    offers_of,
    tolerance_of,
    unlisted_starts_timer,
)
from .networks import network_of
from .price import Price, price_coordinator
from .timers import (
    NO_TIMERS,
    Timer,
    Timers,
    add_payment,
    is_below_minimum,
    needs_price,
    seconds_per_coin,
)

_LOGGER = logging.getLogger(__name__)

# The public endpoint is a group of nodes that can lag or order transactions
# differently. This much is therefore read again each time and matched by digest.
OVERLAP = timedelta(minutes=10)

STORAGE_VERSION = 1

RECENT_PAYMENTS = 10

type Wallet2HomeConfigEntry = ConfigEntry[Wallet2HomeCoordinator]


def wallet_store(hass: HomeAssistant, entry_id: str) -> Store[dict[str, Any]]:
    """Return the store for what must survive a restart."""
    return Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}")


# Someone who chose an item on a dashboard card has this long to pay for it, the same as
# the card shows the QR code.
CHOICE_VALIDITY = timedelta(minutes=5)
# The clocks of the networks are not exact, and a payment that was sent in time can be
# recorded a little later.
CHOICE_EARLY = timedelta(seconds=10)
CHOICE_LATE = timedelta(seconds=60)
MAX_CHOICES = 100


@dataclass(frozen=True, slots=True, kw_only=True)
class Choice:
    """An item that was chosen on a dashboard card.

    It counts for one payment made between `since` and `until`. That can be noticed much
    later, so it is kept for a while after its end.
    """

    card: str
    item_id: str
    coin: str
    quantity: int
    since: datetime
    until: datetime

    def to_json(self) -> dict[str, Any]:
        """Return a storable form."""
        return asdict(self) | {
            "since": self.since.isoformat(),
            "until": self.until.isoformat(),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Choice:
        """Restore the choice."""
        return cls(
            **data
            | {key: datetime.fromisoformat(data[key]) for key in ("since", "until")}
        )


# Coin and amount.
type Money = tuple[str, Decimal]


def _transaction_to_json(transaction: Transaction) -> dict[str, Any]:
    return asdict(transaction) | {
        "amount": str(transaction.amount),
        "fee": None if transaction.fee is None else str(transaction.fee),
        "timestamp": transaction.timestamp.isoformat(),
    }


def _transaction_from_json(data: dict[str, Any], coin: str) -> Transaction:
    return Transaction(
        digest=data["digest"],
        direction=Direction(data["direction"]),
        amount=Decimal(data["amount"]),
        coin=data.get("coin", coin),
        timestamp=datetime.fromisoformat(data["timestamp"]),
        counterparties=tuple(data["counterparties"]),
        fee=None if data["fee"] is None else Decimal(data["fee"]),
        is_stake=data["is_stake"],
        is_swap=data.get("is_swap", False),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Progress:
    """How far the transactions of one direction were processed."""

    # Last relevant transaction, in any of the coins. Kept because public nodes prune
    # old ones (after about 100 days on mainnet).
    last: Transaction | None = None
    # Newest transaction seen, relevant or not.
    newest: datetime | None = None
    # Newest transaction when the wallet was added. Nothing up to it is new.
    baseline: datetime | None = None
    # The same for the stablecoin, which older versions did not look at.
    token_baseline: datetime | None = None
    # Relevant transactions already handled within OVERLAP before `newest`.
    handled: dict[str, datetime] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        """Return a storable form."""
        return {
            "last": self.last and _transaction_to_json(self.last),
            "newest": self.newest and self.newest.isoformat(),
            "baseline": self.baseline and self.baseline.isoformat(),
            "token_baseline": self.token_baseline and self.token_baseline.isoformat(),
            "handled": {k: v.isoformat() for k, v in self.handled.items()},
        }

    @classmethod
    def from_json(cls, data: dict[str, Any], coin: str) -> Progress:
        """Restore the progress."""
        token_baseline = data.get("token_baseline", data["newest"])
        return cls(
            last=data["last"] and _transaction_from_json(data["last"], coin),
            newest=data["newest"] and datetime.fromisoformat(data["newest"]),
            baseline=data["baseline"] and datetime.fromisoformat(data["baseline"]),
            token_baseline=token_baseline and datetime.fromisoformat(token_baseline),
            handled={k: datetime.fromisoformat(v) for k, v in data["handled"].items()},
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Payment:
    """A newly received payment."""

    transaction: Transaction
    price: Price | None  # when it was noticed
    below_minimum: bool | None  # None if that depends on an unknown price
    item: Item | None  # None if it is not on the list
    quantity: int  # how many of the item
    paused: bool  # if nothing may happen
    noticed: datetime
    card: str | None = None  # on which the item was chosen


@dataclass(frozen=True, slots=True, kw_only=True)
class Purchase:
    """What the last payment bought. Stays as it was if the list changes."""

    name: str | None  # None if it was not on the list
    amount: Decimal
    coin: str
    timestamp: datetime
    quantity: int = 1
    paused: bool = False

    def to_json(self) -> dict[str, Any]:
        """Return a storable form."""
        return {
            "name": self.name,
            "quantity": self.quantity,
            "paused": self.paused,
            "amount": str(self.amount),
            "coin": self.coin,
            "timestamp": self.timestamp.isoformat(),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Purchase:
        """Restore the purchase."""
        return cls(
            name=data["name"],
            amount=Decimal(data["amount"]),
            coin=data["coin"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            # Not stored before 0.13.0.
            quantity=data.get("quantity", 1),
            paused=data.get("paused", False),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class WalletData:
    """Everything the entities show."""

    balance: Decimal
    token_balance: Decimal
    stakes: StakeSummary
    last_outgoing: Transaction | None
    last_incoming: Transaction | None
    incoming_until: datetime | None
    timers: Timers
    income: Income
    last_purchase: Purchase | None
    payments: tuple[Payment, ...]  # new since the previous update


class Wallet2HomeCoordinator(DataUpdateCoordinator[WalletData]):
    """Poll one wallet."""

    config_entry: Wallet2HomeConfigEntry

    def __init__(self, hass: HomeAssistant, entry: Wallet2HomeConfigEntry) -> None:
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
        self.items = items_of(entry)
        self.unlisted_starts_timer = unlisted_starts_timer(entry, self.items)
        self._tolerance = tolerance_of(entry)
        self._price_validity = timedelta(
            minutes=options.get(CONF_PRICE_VALIDITY, DEFAULT_PRICE_VALIDITY)
        )
        self._last_purchase: Purchase | None = None
        # While paused, payments count as income but start nothing.
        self.paused = False
        # For the dashboard card, which may have been away for a moment.
        self.recent_payments: tuple[Payment, ...] = ()
        # For the button that starts a timer.
        self.manual_minutes: int = DEFAULT_MANUAL_MINUTES
        self._choices: tuple[Choice, ...] = ()
        # Received money that cannot become time yet because the price is missing. Only
        # for payments that are not on the list: items have their own running time.
        self._waiting: tuple[tuple[datetime, Money], ...] = ()
        self._income: Income = {}
        # Time and money of payments not yet counted in euro and dollar, because
        # the price is missing.
        self._unvalued: tuple[tuple[datetime, Money], ...] = ()
        self.prices = price_coordinator(hass)

    @property
    def price(self) -> Price | None:
        """Return the price of the wallet's coin, or None if it is not known."""
        return self.price_of(self.network.coin)

    def price_of(self, coin: str) -> Price | None:
        """Return the price of one of the coins the wallet can be paid with."""
        return self.prices.get(self.network.coins[coin].price_id)

    def _take_choice(
        self, offers: Iterable[Offer], when: datetime, coin: str, amount: Decimal
    ) -> tuple[Choice, Item] | None:
        """Return the choice a payment was made for, and use it up."""
        found = []
        for choice in self._choices:
            if choice.coin != coin or not (
                choice.since - CHOICE_EARLY <= when <= choice.until + CHOICE_LATE
            ):
                continue
            for offer in offers:
                if offer.coin != coin or offer.item.id != choice.item_id:
                    continue
                difference = difference_to(offer, choice.quantity, amount)
                if difference > (self._tolerance if offer.item.currency else ZERO):
                    continue
                # Someone who changed their mind pays for what they chose last. Of two
                # tablets, the one that waits longer comes first.
                is_over = not choice.since <= when <= choice.until
                rank = (is_over, difference, choice.since)
                found.append((rank, choice, offer.item))
        if not found:
            return None
        _, used, item = min(found, key=lambda one: one[0])
        self._choices = tuple(
            choice
            for choice in self._choices
            if choice.card != used.card or choice.since > used.since
        )
        return used, item

    def end_choice(self, card: str) -> bool:
        """Forget what was chosen on a card, except for payments already made.

        Return whether there was something, which then has to be saved.
        """
        now = dt_util.utcnow()
        ended = tuple(
            replace(choice, until=now)
            if choice.card == card and choice.until > now
            else choice
            for choice in self._choices
        )
        changed = ended != self._choices
        self._choices = ended
        return changed

    def choose(self, card: str, item_id: str, coin: str, quantity: int) -> bool:
        """Remember what the next payment is for. Return whether that is possible.

        It has to be saved afterwards.
        """
        item = next((item for item in self.items if item.id == item_id), None)
        if (
            item is None
            or coin not in [one.symbol for one in coins_of(item, self.network)]
            or not 1 <= quantity <= item.max_quantity
        ):
            return False
        now = dt_util.utcnow()
        choice = Choice(
            card=card,
            item_id=item_id,
            coin=coin,
            quantity=quantity,
            since=now,
            until=now + CHOICE_VALIDITY,
        )
        self._choices = (*self._choices, choice)[-MAX_CHOICES:]
        return True

    def _decide(
        self, when: datetime, coin: str, amount: Decimal
    ) -> tuple[Item | None, int, str | None]:
        """Return what a payment of this time buys, and on which card it was chosen."""
        offers = offers_of(
            self.items,
            self.network,
            lambda one: self.prices.rates_at(one.price_id, when, self._price_validity),
        )
        if taken := self._take_choice(offers, when, coin, amount):
            choice, item = taken
            return item, choice.quantity, choice.card
        return *find_item(offers, coin, amount, self._tolerance), None

    def _in_time(
        self, coin: str, amount: Decimal, item: Item | None, quantity: int
    ) -> Decimal | None:
        """Return how many seconds a payment buys, or None if the price is missing."""
        if item:
            if not item.duration:
                return ZERO
            return Decimal(item.duration.total_seconds()) * quantity
        if not self.unlisted_starts_timer or not self._has_rate(coin):
            return ZERO
        options, price = self.config_entry.options, self.price_of(coin)
        if (rate := seconds_per_coin(options, price)) is None:
            return None
        return ZERO if is_below_minimum(amount, options, price) else amount * rate

    def _has_rate(self, coin: str) -> bool:
        """Return whether the settings say how long the coin runs a timer.

        A price in the wallet's coin says nothing about a stablecoin.
        """
        return coin == self.network.coin or needs_price(self.config_entry.options)

    def _split(self, coin: str, amount: Decimal) -> tuple[Decimal, Decimal]:
        """Return the amount as native coin and as stablecoin."""
        return (amount, ZERO) if coin == self.network.coin else (ZERO, amount)

    async def _async_setup(self) -> None:
        """Load progress and timers."""
        if stored := await self._store.async_load():
            self._progress = {
                direction: Progress.from_json(
                    stored["progress"][direction], self.network.coin
                )
                for direction in Direction
            }
            self._timers = tuple(
                Timer.from_json(timer) if timer else None for timer in stored["timers"]
            )
            # Before 0.8.0 only the amount was stored.
            waiting = (
                (self.network.coin, entry) if isinstance(entry, str) else entry
                for entry in stored.get("waiting", ())
            )
            # Before 0.15.0 without the time.
            self._waiting = tuple(
                (
                    datetime.fromisoformat(when[0]) if when else dt_util.utcnow(),
                    (coin, Decimal(amount)),
                )
                for coin, amount, *when in waiting
            )
            self.paused = stored.get("paused", False)
            if purchase := stored.get("last_purchase"):
                self._last_purchase = Purchase.from_json(purchase)
            self._choices = tuple(
                Choice.from_json(choice) for choice in stored.get("choices", ())
            )
            self._income = {
                Period(period): Totals.from_json(totals)
                for period, totals in stored.get("income", {}).items()
            }
            self._unvalued = tuple(
                (
                    datetime.fromisoformat(when),
                    (coin[0] if coin else self.network.coin, Decimal(amount)),
                )
                for when, amount, *coin in stored.get("unvalued", ())
            )

    @callback
    def async_follow_price(self) -> None:
        """Keep the price up to date: any payment is valued when it arrives."""
        self.config_entry.async_on_unload(
            self.prices.async_add_listener(self._price_updated)
        )

    @callback
    def _price_updated(self) -> None:
        if any(item.currency for item in self.items):
            # The dashboard card shows the new amounts.
            self.async_update_listeners()
        if (self._waiting or self._unvalued) and self.price:
            self.config_entry.async_create_task(
                self.hass, self.async_request_refresh(), "process waiting payments"
            )

    def _start_timers(self, payments: Iterable[Payment], now: datetime) -> None:
        """Turn new payments, and those that waited, into running time if possible."""
        waiting: list[tuple[datetime, Money]] = []
        for when, (coin, amount), item, quantity in (
            *((*waited, None, 1) for waited in self._waiting),
            *(
                (
                    payment.transaction.timestamp,
                    (payment.transaction.coin, payment.transaction.amount),
                    payment.item,
                    payment.quantity,
                )
                for payment in payments
            ),
        ):
            seconds = self._in_time(coin, amount, item, quantity)
            if seconds is None:
                waiting.append((when, (coin, amount)))
            elif seconds:
                native, token = self._split(coin, amount)
                self._timers = add_payment(
                    self._timers,
                    seconds,
                    self.config_entry.options,
                    now,
                    amount=native,
                    token=token,
                )
        self._waiting = tuple(waiting)

    def _value_income(self) -> None:
        """Count waiting payments in euro and dollar if possible."""
        waiting: list[tuple[datetime, Money]] = []
        for when, (coin, amount) in self._unvalued:
            if price := self.price_of(coin):
                self._income = add_income(
                    self._income, when, eur=amount * price.eur, usd=amount * price.usd
                )
            else:
                waiting.append((when, (coin, amount)))
        self._unvalued = tuple(waiting)

    async def _scan(self, direction: Direction) -> tuple[Progress, list[Transaction]]:
        """Return the new progress and unhandled transactions, oldest first."""
        old = self._progress[direction] if self._progress else Progress()
        newest = old.newest
        native = self.network.coin
        found: dict[str, tuple[Transaction, ...]] = {}
        cursor: str | None = None
        finished = False
        catching_up = self._progress is not None
        floor = old.newest - OVERLAP if old.newest else None
        # Limited when looking for the last transaction of a new wallet, and when catching
        # up from a known point, where nothing should be skipped.
        for _ in range(
            self._client.max_pages_catch_up
            if catching_up
            else self._client.max_pages_new
        ):
            page = await self._client.get_transactions(self.address, direction, cursor)
            for timestamp, transactions in page.items:
                newest = max(newest or timestamp, timestamp)
                if catching_up:
                    finished = floor is not None and timestamp < floor
                else:
                    finished = bool(found) and timestamp < newest - OVERLAP
                if finished:
                    break
                if transactions:
                    found[transactions[0].digest] = transactions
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
                for digest, transactions in found.items()
                if digest not in old.handled
                for t in transactions
                if not (old.baseline and t.timestamp <= old.baseline)
                and not (
                    t.coin != native
                    and old.token_baseline
                    and t.timestamp <= old.token_baseline
                )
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
                token_baseline=old.token_baseline if catching_up else newest,
                handled={
                    digest: timestamp
                    for digest, timestamp in handled.items()
                    if newest and timestamp >= newest - OVERLAP
                },
            ),
            new,
        )

    def _describe(
        self, transaction: Transaction, paused: bool, now: datetime
    ) -> Payment:
        price = self.price_of(transaction.coin)
        # Decided once. Everything that follows from the payment relies on it.
        item, quantity, card = self._decide(
            transaction.timestamp, transaction.coin, transaction.amount
        )
        return Payment(
            transaction=transaction,
            price=price,
            # The minimum is meant for other payments than those of the list.
            below_minimum=item is None
            and self._has_rate(transaction.coin)
            and is_below_minimum(transaction.amount, self.config_entry.options, price),
            item=item,
            quantity=quantity,
            paused=paused,
            noticed=now,
            card=card,
        )

    async def async_save(self) -> None:
        """Store what must survive a restart."""
        assert self._progress is not None
        await self._store.async_save(
            {
                "progress": {k: v.to_json() for k, v in self._progress.items()},
                "timers": [timer and timer.to_json() for timer in self._timers],
                "paused": self.paused,
                "waiting": [
                    (coin, str(amount), when.isoformat())
                    for when, (coin, amount) in self._waiting
                ],
                "income": {k: v.to_json() for k, v in self._income.items()},
                "unvalued": [
                    (when.isoformat(), str(amount), coin)
                    for when, (coin, amount) in self._unvalued
                ],
                "last_purchase": self._last_purchase and self._last_purchase.to_json(),
                "choices": [choice.to_json() for choice in self._choices],
            }
        )

    async def _async_set_timers(self, timers: Timers) -> None:
        """Take over timers that were changed by hand."""
        self._timers = timers
        # The rest stays: this is no news about the wallet or the node.
        self.data = replace(self.data, timers=timers)
        self.async_update_listeners()
        await self.async_save()

    async def async_start_timer(
        self, duration: timedelta, index: int | None = None
    ) -> None:
        """Start or extend a timer by hand, without `index` the same as a payment."""
        await self._async_set_timers(
            add_payment(
                self._timers,
                Decimal(str(duration.total_seconds())),
                self.config_entry.options,
                dt_util.utcnow(),
                index=index,
            )
        )

    async def async_stop_timer(self, index: int) -> None:
        """Stop a timer."""
        await self._async_set_timers(
            (*self._timers[:index], None, *self._timers[index + 1 :])
        )

    async def async_stop_all_timers(self) -> None:
        """Stop all timers."""
        await self._async_set_timers(NO_TIMERS)

    async def async_set_paused(self, paused: bool) -> None:
        """Pause the wallet or let it go on."""
        self.paused = paused
        self.async_update_listeners()
        await self.async_save()

    async def _async_update_data(self) -> WalletData:
        """Fetch the wallet."""
        if self._progress is None:
            self._client.start_over(self.address)
        try:
            (
                balances,
                stakes,
                (outgoing, _),
                (incoming, payments),
            ) = await asyncio.gather(
                self._client.get_balances(self.address),
                self._client.get_stakes(self.address),
                self._scan(Direction.OUTGOING),
                self._scan(Direction.INCOMING),
            )
        except NodeError as err:
            raise UpdateFailed(f"{self.network.name} node error: {err}") from err

        # From here on nothing can fail halfway: payments, timers, income and progress
        # are stored together, so that each payment counts exactly once.
        now = dt_util.utcnow()
        paused = self.paused
        incoming_until = self.data.incoming_until if self.data else None
        if self._progress is None:
            payments = []
        described = tuple(self._describe(payment, paused, now) for payment in payments)
        before = (self._waiting, self._unvalued)
        if payments:
            incoming_until = now + self._hold
            self._unvalued += tuple((p.timestamp, (p.coin, p.amount)) for p in payments)
            for payment in payments:
                native, token = self._split(payment.coin, payment.amount)
                self._income = add_income(
                    self._income, payment.timestamp, coins=native, token=token
                )
            item = described[-1].item
            self._last_purchase = Purchase(
                name=item.name if item else None,
                amount=payments[-1].amount,
                coin=payments[-1].coin,
                timestamp=payments[-1].timestamp,
                quantity=described[-1].quantity,
                paused=paused,
            )
        elif self.data is None and incoming.last:
            # First update after a start: only a recent payment counts.
            incoming_until = incoming.last.timestamp + self._hold

        self._value_income()
        # What was paid before the pause waits for its end as well.
        if not paused:
            self._start_timers(described, now)
            if payments and self._waiting:
                _LOGGER.warning(
                    "Payment received, but the %s price is unknown. "
                    "The timer starts once it is available",
                    self._waiting[-1][1][0],
                )

        # What was paid for these would have been seen by now.
        self._choices = tuple(
            choice
            for choice in self._choices
            if choice.until + CHOICE_LATE > now - OVERLAP
        )
        progress = {Direction.OUTGOING: outgoing, Direction.INCOMING: incoming}
        if progress != self._progress or before != (self._waiting, self._unvalued):
            self._progress = progress
            await self.async_save()

        self._client.all_handled(self.address)
        self.recent_payments = (*self.recent_payments, *described)[-RECENT_PAYMENTS:]

        return WalletData(
            balance=balances[self.network.coin],
            token_balance=balances[self.network.token.symbol]
            if self.network.token
            else ZERO,
            stakes=stakes,
            last_outgoing=outgoing.last,
            last_incoming=incoming.last,
            incoming_until=incoming_until,
            timers=self._timers,
            income=self._income,
            last_purchase=self._last_purchase,
            payments=described,
        )
