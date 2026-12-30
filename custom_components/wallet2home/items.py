"""The list of items: what a payment of exactly this amount buys."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_DESCRIPTION, CONF_NAME

from .const import (
    CONF_AMOUNT,
    CONF_COIN,
    CONF_DURATION,
    CONF_KIND,
    CONF_UNLISTED,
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
    amount: Decimal
    coin: str
    duration: timedelta | None  # None if it starts no timer

    @classmethod
    def from_data(cls, data: Mapping[str, Any]) -> Item:
        """Read a subentry."""
        return cls(
            name=data[CONF_NAME],
            description=data.get(CONF_DESCRIPTION, ""),
            amount=exact(data[CONF_AMOUNT]),
            coin=data[CONF_COIN],
            duration=timedelta(**data[CONF_DURATION])
            if data[CONF_KIND] == KIND_TIMER
            else None,
        )


def exact(amount: float) -> Decimal:
    """Return the amount as it was entered, without the error of a float."""
    return Decimal(str(amount))


type Items = Mapping[tuple[str, Decimal], Item]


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
