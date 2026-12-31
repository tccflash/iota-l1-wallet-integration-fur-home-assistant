"""The list of items: what a payment of exactly this amount buys."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_DESCRIPTION, CONF_ICON, CONF_NAME

from .const import (
    CONF_AMOUNT,
    CONF_COIN,
    CONF_DURATION,
    CONF_KIND,
    CONF_MAX_QUANTITY,
    CONF_UNLISTED,
    DEFAULT_MAX_QUANTITY,
    KIND_TIMER,
    SUBENTRY_ITEM,
    UNLISTED_NOTHING,
    UNLISTED_TIMER,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Item:
    """An item of the list."""

    name: str
    description: str  # only shown on the QR code
    icon: str = ""  # only shown on the dashboard card, empty for the usual one
    amount: Decimal
    coin: str
    duration: timedelta | None  # None if it starts no timer
    max_quantity: int = DEFAULT_MAX_QUANTITY  # that one payment can buy

    @classmethod
    def from_data(cls, data: Mapping[str, Any]) -> Item:
        """Read a subentry."""
        return cls(
            name=data[CONF_NAME],
            description=data.get(CONF_DESCRIPTION, ""),
            icon=data.get(CONF_ICON, ""),
            amount=exact(data[CONF_AMOUNT]),
            coin=data[CONF_COIN],
            duration=timedelta(**data[CONF_DURATION])
            if data[CONF_KIND] == KIND_TIMER
            else None,
            max_quantity=int(data.get(CONF_MAX_QUANTITY, DEFAULT_MAX_QUANTITY)),
        )


def exact(amount: float) -> Decimal:
    """Return the amount as it was entered, without the error of a float."""
    return Decimal(str(amount))


type Items = Mapping[tuple[str, Decimal], Item]


def find_item(items: Items, coin: str, amount: Decimal) -> tuple[Item | None, int]:
    """Return what a payment buys and how many of it, None if it is not on the list.

    An item of exactly this amount comes first. Otherwise it can be several of one item,
    and if that fits more than one, the fewest: 4 are two of 2 rather than four of 1.
    """
    if item := items.get((coin, amount)):
        return item, 1
    found: tuple[Item | None, int] = (None, 1)
    for item in items.values():
        if item.coin != coin or amount % item.amount:
            continue
        quantity = int(amount // item.amount)
        if not 1 <= quantity <= item.max_quantity:
            continue
        if found[0] is None or quantity < found[1]:
            found = (item, quantity)
    return found


def items_of(entry: ConfigEntry) -> Items:
    """Return the list of a wallet by coin and amount."""
    items = (
        Item.from_data(subentry.data)
        for subentry in entry.subentries.values()
        if subentry.subentry_type == SUBENTRY_ITEM
    )
    return {(item.coin, item.amount): item for item in items}


def default_unlisted(items: Items) -> str:
    """Return what payments do that are not on the list, unless that was chosen."""
    return UNLISTED_NOTHING if items else UNLISTED_TIMER


def unlisted_starts_timer(entry: ConfigEntry, items: Items) -> bool:
    """Return whether payments that are not on the list start a timer."""
    choice = entry.options.get(CONF_UNLISTED, default_unlisted(items))
    return choice == UNLISTED_TIMER
