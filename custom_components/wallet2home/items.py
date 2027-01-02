"""The list of items: what a payment of a certain amount buys."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Final

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_DESCRIPTION, CONF_ICON, CONF_NAME

from .client import Coin
from .const import (
    CONF_AMOUNT,
    CONF_COIN,
    CONF_CURRENCY,
    CONF_DURATION,
    CONF_KIND,
    CONF_MAX_QUANTITY,
    CONF_TOLERANCE,
    CONF_UNLISTED,
    CURRENCY_COIN,
    CURRENCY_EUR,
    CURRENCY_USD,
    DEFAULT_MAX_QUANTITY,
    DEFAULT_TOLERANCE,
    KIND_TIMER,
    PAY_BOTH,
    SUBENTRY_ITEM,
    UNLISTED_NOTHING,
    UNLISTED_TIMER,
)
from .networks import Network
from .price import Rate


SYMBOLS: Final = {CURRENCY_EUR: "€", CURRENCY_USD: "$"}


@dataclass(frozen=True, slots=True, kw_only=True)
class Item:
    """An item of the list."""

    name: str
    description: str  # only shown on the QR code
    icon: str = ""  # only shown on the dashboard card, empty for the usual one
    amount: Decimal
    coin: str  # or PAY_BOTH
    currency: str | None = None  # of the amount, None if that is the coin
    duration: timedelta | None  # None if it starts no timer
    max_quantity: int = DEFAULT_MAX_QUANTITY  # that one payment can buy
    id: str = ""  # of the subentry

    @classmethod
    def from_data(cls, data: Mapping[str, Any], item_id: str = "") -> Item:
        """Read a subentry."""
        currency = data.get(CONF_CURRENCY, CURRENCY_COIN)
        return cls(
            name=data[CONF_NAME],
            description=data.get(CONF_DESCRIPTION, ""),
            icon=data.get(CONF_ICON, ""),
            amount=exact(data[CONF_AMOUNT]),
            coin=data[CONF_COIN],
            currency=None if currency == CURRENCY_COIN else currency,
            duration=timedelta(**data[CONF_DURATION])
            if data[CONF_KIND] == KIND_TIMER
            else None,
            max_quantity=int(data.get(CONF_MAX_QUANTITY, DEFAULT_MAX_QUANTITY)),
            id=item_id,
        )


def exact(amount: float) -> Decimal:
    """Return the amount as it was entered, without the error of a float."""
    return Decimal(str(amount))


type Items = tuple[Item, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Offer:
    """What an item costs in one of the coins."""

    item: Item
    coin: str
    amount: Decimal
    age: int = 0  # of the rate, 0 for the latest


def coins_of(item: Item, network: Network) -> tuple[Coin, ...]:
    """Return the coins an item can be paid with."""
    if item.coin == PAY_BOTH:
        return tuple(network.coins.values())
    return (network.coins[item.coin],)


def amount_in(item: Item, coin: Coin, rate: Rate | None) -> Decimal | None:
    """Return what an item costs in a coin, or None if that needs an unknown price."""
    if item.currency is None or (coin.is_dollar and item.currency == CURRENCY_USD):
        return item.amount
    if rate is None:
        return None
    exact_amount = item.amount / rate.in_currency(item.currency)
    # Someone types this in. Three digits are precise enough, with cents for a stablecoin.
    digits = max(2 - exact_amount.adjusted(), 2 if coin.is_dollar else 0)
    step = Decimal(1).scaleb(-min(digits, coin.decimals))
    return exact_amount.quantize(step, ROUND_HALF_UP) or None


def offers_of(
    items: Iterable[Item],
    network: Network,
    rates_of: Callable[[Coin], Iterable[Rate]],
) -> list[Offer]:
    """Return what the items cost, at each of the rates."""
    return [
        Offer(item=item, coin=coin.symbol, amount=amount, age=age)
        for item in items
        for coin in coins_of(item, network)
        # Without a repetition if the rate does not matter.
        for age, amount in enumerate(
            dict.fromkeys(
                amount_in(item, coin, rate) for rate in (*rates_of(coin), None)
            )
        )
        if amount is not None
    ]


def find_item(
    offers: Iterable[Offer], coin: str, amount: Decimal, tolerance: Decimal = Decimal(0)
) -> tuple[Item | None, int]:
    """Return what a payment buys and how many of it, None if that is not clear.

    An item of exactly this amount comes first. Otherwise it can be several of one item,
    and if that fits more than one, the fewest: 4 are two of 2 rather than four of 1.
    Only after that, items in euro and dollar may differ a little. The closest one counts,
    and of the same amounts the one of the latest rate. Different items that fit equally
    well cannot be told apart.
    """
    fits: list[tuple[tuple[int, Decimal, int], Item, int]] = []
    for offer in offers:
        if offer.coin != coin:
            continue
        item = offer.item
        quantity = int((amount / offer.amount).to_integral_value(ROUND_HALF_UP))
        quantity = min(max(quantity, 1), item.max_quantity)
        difference = difference_to(offer, quantity, amount)
        if not difference:
            fits.append(((0, Decimal(quantity), offer.age), item, quantity))
        elif item.currency and difference <= tolerance:
            fits.append(((1, difference, offer.age), item, quantity))
    if not fits:
        return None, 1
    best = min(rank for rank, _, _ in fits)
    found = [(item, quantity) for rank, item, quantity in fits if rank == best]
    return found[0] if len({item.name for item, _ in found}) == 1 else (None, 1)


def difference_to(offer: Offer, quantity: int, amount: Decimal) -> Decimal:
    """Return how far a payment is from the price, as a fraction."""
    return abs(amount / (offer.amount * quantity) - 1)


def are_similar(one: Offer, other: Offer, tolerance: Decimal) -> bool:
    """Return whether a payment could be meant for either of the two."""
    return one.coin == other.coin and abs(one.amount - other.amount) <= sum(
        offer.amount * tolerance for offer in (one, other) if offer.item.currency
    )


def tolerance_of(entry: ConfigEntry) -> Decimal:
    """Return how much payments may differ, as a fraction."""
    return exact(entry.options.get(CONF_TOLERANCE, DEFAULT_TOLERANCE)) / 100


def items_of(entry: ConfigEntry) -> Items:
    """Return the list of a wallet."""
    return tuple(
        Item.from_data(subentry.data, subentry.subentry_id)
        for subentry in entry.subentries.values()
        if subentry.subentry_type == SUBENTRY_ITEM
    )


def default_unlisted(items: Items) -> str:
    """Return what payments do that are not on the list, unless that was chosen."""
    return UNLISTED_NOTHING if items else UNLISTED_TIMER


def unlisted_starts_timer(entry: ConfigEntry, items: Items) -> bool:
    """Return whether payments that are not on the list start a timer."""
    choice = entry.options.get(CONF_UNLISTED, default_unlisted(items))
    return choice == UNLISTED_TIMER
