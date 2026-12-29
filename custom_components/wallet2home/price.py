"""Market prices of the coins, shared by all wallets."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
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
from .networks import PRICE_IDS

_LOGGER = logging.getLogger(__name__)

PRICE_URL = "https://api.coingecko.com/api/v3/simple/price"
PRICE_PARAMS = {
    "ids": ",".join(PRICE_IDS),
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
    """What one coin costs."""

    eur: Decimal
    usd: Decimal
    change_24h: Decimal | None  # percent, based on the euro price
    updated: datetime

    def in_currency(self, currency: str) -> Decimal:
        """Return the price in one of the supported currencies."""
        return {CURRENCY_EUR: self.eur, CURRENCY_USD: self.usd}[currency]


def parse_price(raw: Any, coin: str) -> Price:
    """Convert the answer for one coin. Raises ValueError if it is not usable."""
    try:
        data = raw[coin]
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


class PriceCoordinator(DataUpdateCoordinator[Mapping[str, Price]]):
    """Poll all prices with one request while at least one wallet is set up."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=None,
            name="Coin prices",
            update_interval=UPDATE_INTERVAL,
        )
        self._lock = asyncio.Lock()
        self._attempted: datetime | None = None

    def get(self, coin: str) -> Price | None:
        """Return the last known price of a coin unless it is too old."""
        price = self.data.get(coin) if self.data else None
        if price and dt_util.utcnow() - price.updated < MAX_AGE:
            return price
        return None

    async def async_ensure(self) -> None:
        """Fetch the price unless that was tried recently. Never fails."""
        async with self._lock:
            if (
                self._attempted is None
                or dt_util.utcnow() - self._attempted >= UPDATE_INTERVAL
            ):
                await self.async_refresh()

    async def _async_update_data(self) -> Mapping[str, Price]:
        self._attempted = dt_util.utcnow()
        try:
            async with async_get_clientsession(self.hass).get(
                PRICE_URL, params=PRICE_PARAMS, timeout=REQUEST_TIMEOUT
            ) as response:
                response.raise_for_status()
                return self._merge(await response.json())
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            if any(self.get(coin) is None for coin in self.data or ()):
                # Repeated failures do not notify, but the price just got too old.
                self.async_update_listeners()
            raise UpdateFailed(f"No price from CoinGecko: {err!r}") from err

    def _merge(self, raw: Any) -> Mapping[str, Price]:
        """Return the new prices. One missing coin must not affect the others."""
        prices = dict(self.data or {})
        errors: list[ValueError] = []
        for coin in PRICE_IDS:
            try:
                prices[coin] = parse_price(raw, coin)
            except ValueError as err:
                errors.append(err)
        if len(errors) == len(PRICE_IDS):
            raise errors[0]
        if errors:
            _LOGGER.debug(
                "Price missing for %s of %s coins", len(errors), len(PRICE_IDS)
            )
        return prices


DATA_PRICE: HassKey[PriceCoordinator] = HassKey(f"{DOMAIN}_price")


@callback
def price_coordinator(hass: HomeAssistant) -> PriceCoordinator:
    """Return the one price coordinator."""
    if DATA_PRICE not in hass.data:
        hass.data[DATA_PRICE] = PriceCoordinator(hass)
    return hass.data[DATA_PRICE]
