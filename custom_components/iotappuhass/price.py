"""Market price of IOTA, shared by all wallets."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
import logging
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from homeassistant.util.hass_dict import HassKey

from .const import CURRENCY_EUR, CURRENCY_USD, DOMAIN

_LOGGER = logging.getLogger(__name__)

PRICE_URL = "https://api.coingecko.com/api/v3/simple/price"
PRICE_PARAMS = {
    "ids": "iota",
    "vs_currencies": "eur,usd",
    "include_24hr_change": "true",
    "include_last_updated_at": "true",
}
ATTRIBUTION = "Data provided by CoinGecko"
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=10)

# Without a key about 5 requests per minute are allowed.
UPDATE_INTERVAL = timedelta(minutes=5)
# An older price is not used any more.
MAX_AGE = timedelta(hours=6)


@dataclass(frozen=True, slots=True, kw_only=True)
class Price:
    """What one IOTA costs."""

    eur: Decimal
    usd: Decimal
    change_24h: Decimal | None  # percent, based on the euro price
    updated: datetime

    def in_currency(self, currency: str) -> Decimal:
        """Return the price in one of the supported currencies."""
        return {CURRENCY_EUR: self.eur, CURRENCY_USD: self.usd}[currency]


def parse_price(raw: Any) -> Price:
    """Convert the answer. Raises ValueError if it is not usable."""
    try:
        data = raw["iota"]
        change = data.get("eur_24h_change")
        price = Price(
            eur=Decimal(str(data["eur"])),
            usd=Decimal(str(data["usd"])),
            change_24h=None if change is None else Decimal(str(change)),
            updated=datetime.fromtimestamp(data["last_updated_at"], UTC),
        )
    except (AttributeError, KeyError, TypeError, InvalidOperation) as err:
        raise ValueError("unexpected answer") from err
    if not all(value.is_finite() and value > 0 for value in (price.eur, price.usd)):
        raise ValueError("price is not positive")
    return price


class PriceCoordinator(DataUpdateCoordinator[Price]):
    """Poll the price while at least one entity or timer needs it."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=None,
            name="IOTA price",
            update_interval=UPDATE_INTERVAL,
        )
        self._lock = asyncio.Lock()
        self._attempted: datetime | None = None

    @property
    def price(self) -> Price | None:
        """Return the last known price unless it is too old."""
        if self.data and dt_util.utcnow() - self.data.updated < MAX_AGE:
            return self.data
        return None

    async def async_ensure(self) -> None:
        """Fetch the price unless that was tried recently. Never fails."""
        async with self._lock:
            if (
                self._attempted is None
                or dt_util.utcnow() - self._attempted >= UPDATE_INTERVAL
            ):
                await self.async_refresh()

    async def _async_update_data(self) -> Price:
        self._attempted = dt_util.utcnow()
        try:
            async with async_get_clientsession(self.hass).get(
                PRICE_URL, params=PRICE_PARAMS, timeout=REQUEST_TIMEOUT
            ) as response:
                response.raise_for_status()
                return parse_price(await response.json())
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            if self.data and self.price is None:
                # Repeated failures do not notify, but the price just got too old.
                self.async_update_listeners()
            raise UpdateFailed(f"No price from CoinGecko: {err!r}") from err


DATA_PRICE: HassKey[PriceCoordinator] = HassKey(f"{DOMAIN}_price")


@callback
def price_coordinator(hass: HomeAssistant) -> PriceCoordinator:
    """Return the one price coordinator."""
    if DATA_PRICE not in hass.data:
        hass.data[DATA_PRICE] = PriceCoordinator(hass)
    return hass.data[DATA_PRICE]
