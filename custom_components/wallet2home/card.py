"""The dashboard card: its file, and what it shows.

The card does not read the entities, so it keeps working if they are renamed or
disabled. It needs no more than what a visitor may see: no balance and no income.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

from homeassistant.components import frontend, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    ConfigEntry,
    ConfigEntryChange,
    ConfigEntryState,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util
import segno
import voluptuous as vol

from .client import Coin
from .const import (
    CONF_MINIMUM,
    CONF_QR_NAME,
    CONF_RATE_AMOUNT,
    CONF_RATE_CURRENCY,
    CONF_TIME_PER_IOTA,
    CONF_TIME_UNIT,
    CONF_TIMER_NAMES,
    CURRENCY_EUR,
    CURRENCY_USD,
    DEFAULT_MINIMUM,
    DEFAULT_RATE_AMOUNT,
    DEFAULT_TIME_PER_IOTA,
    DEFAULT_TIME_UNIT,
    DEFAULT_TIMER_NAMES,
    DOMAIN,
)
from .coordinator import Payment, Wallet2HomeCoordinator
from .items import Item, amount_in, coins_of

FILE = "wallet2home-card.js"
URL = f"/{DOMAIN}/{FILE}"


async def async_setup_card(hass: HomeAssistant) -> None:
    """Offer the card on all dashboards."""
    websocket_api.async_register_command(hass, _choose)
    websocket_api.async_register_command(hass, _item_names)
    websocket_api.async_register_command(hass, _subscribe)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(URL, str(Path(__file__).parent / "frontend" / FILE), True)]
    )
    # Browsers keep the file, a new version therefore needs a new address.
    integration = await async_get_integration(hass, DOMAIN)
    frontend.add_extra_js_url(hass, f"{URL}?v={integration.version}")


@lru_cache(maxsize=32)
def _qr_code(address: str) -> str:
    """Return the same code as the image entity, but sharp in any size."""
    return segno.make(address, error="m", micro=False).svg_data_uri(
        border=4, light="#fff"
    )


def _describe_item(
    item: Item, coin: Coin, coordinator: Wallet2HomeCoordinator
) -> dict[str, Any]:
    amount = amount_in(item, coin, coordinator.prices.rate(coin.price_id))
    return {
        # Stays the same when the amount changes with the price.
        "id": item.id,
        "name": item.name,
        "description": item.description,
        "icon": item.icon,
        "amount": None if amount is None else float(amount),
        "coin": coin.symbol,
        "price": float(item.amount) if item.currency else None,
        "currency": item.currency and item.currency.upper(),
        "seconds": item.duration and item.duration.total_seconds(),
        "max_quantity": item.max_quantity,
    }


def _describe_payment(payment: Payment) -> dict[str, Any]:
    transaction = payment.transaction
    return {
        "id": f"{transaction.digest} {transaction.coin}",
        "name": payment.item.name if payment.item else None,
        "quantity": payment.quantity,
        "amount": float(transaction.amount),
        "coin": transaction.coin,
        "paused": payment.paused,
        "noticed": payment.noticed.timestamp(),
        "fixed": bool(payment.item and not payment.item.duration),
        "card": payment.card,
    }


def _describe_rate(coordinator: Wallet2HomeCoordinator) -> dict[str, Any] | None:
    """Return how long payments run a timer that are not on the list."""
    if not coordinator.unlisted_starts_timer:
        return None
    options = coordinator.config_entry.options
    currency = options.get(CONF_RATE_CURRENCY)
    return {
        "amount": options.get(CONF_RATE_AMOUNT, DEFAULT_RATE_AMOUNT),
        "currency": currency.upper()
        if currency in (CURRENCY_EUR, CURRENCY_USD)
        else coordinator.network.coin,
        "time": options.get(CONF_TIME_PER_IOTA, DEFAULT_TIME_PER_IOTA),
        "unit": options.get(CONF_TIME_UNIT, DEFAULT_TIME_UNIT),
        "minimum": options.get(CONF_MINIMUM, DEFAULT_MINIMUM),
    }


def _describe_wallet(entry: ConfigEntry) -> dict[str, Any]:
    if entry.state is not ConfigEntryState.LOADED:
        return {"name": entry.title, "loaded": False}
    coordinator: Wallet2HomeCoordinator = entry.runtime_data
    now = dt_util.utcnow()
    names = entry.options.get(CONF_TIMER_NAMES, {})
    return {
        "name": entry.options.get(CONF_QR_NAME) or entry.title,
        "loaded": True,
        "online": coordinator.last_update_success,
        "paused": coordinator.paused,
        "network": coordinator.network.name,
        "coin": coordinator.network.coin,
        "address": coordinator.address,
        "qr_code": _qr_code(coordinator.address),
        "items": [
            _describe_item(item, coin, coordinator)
            for item in coordinator.items
            for coin in coins_of(item, coordinator.network)
        ],
        "rate": _describe_rate(coordinator),
        "timers": [
            {
                "index": index,
                "name": names.get(key) or DEFAULT_TIMER_NAMES[key],
                "ends": timer.ends.timestamp(),
                "seconds": timer.duration.total_seconds(),
            }
            for index, (key, timer) in enumerate(
                zip(DEFAULT_TIMER_NAMES, coordinator.data.timers, strict=True)
            )
            if timer and timer.ends > now
        ],
        "payments": [_describe_payment(p) for p in coordinator.recent_payments],
    }


def _find_entry(hass: HomeAssistant, device_id: str) -> ConfigEntry | None:
    """Return the wallet of a device."""
    device = dr.async_get(hass).async_get(device_id)
    entry = device and hass.config_entries.async_get_entry(device.config_entry_id)
    return entry if entry and entry.domain == DOMAIN else None


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/item_names"})
@callback
def _item_names(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the names of all items, to choose from in the editor of the card."""
    names = {
        item.name
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        for item in entry.runtime_data.items
    }
    connection.send_result(msg["id"], sorted(names, key=str.casefold))


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/choose",
        vol.Required("card"): vol.All(str, vol.Length(min=1, max=64)),
        # Without it, the card only takes back what was chosen before.
        vol.Optional("item"): {
            vol.Required("device"): str,
            vol.Required("id"): str,
            vol.Required("coin"): str,
            vol.Required("quantity"): vol.All(int, vol.Range(min=1)),
        },
    }
)
@websocket_api.async_response
async def _choose(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Remember what the next payment is for."""
    item = msg.get("item")
    # All of this without waiting in between. Otherwise, the next message of the card
    # could come first, and its choice would be ended here.
    changed = [
        entry.runtime_data
        for entry in hass.config_entries.async_loaded_entries(DOMAIN)
        if entry.runtime_data.end_choice(msg["card"])
    ]
    possible = True
    if item:
        entry = _find_entry(hass, item["device"])
        possible = (
            entry is not None
            and entry.state is ConfigEntryState.LOADED
            and entry.runtime_data.choose(
                msg["card"], item["id"], item["coin"], item["quantity"]
            )
        )
        if possible and entry.runtime_data not in changed:
            changed.append(entry.runtime_data)
    for coordinator in changed:
        await coordinator.async_save()
    if not possible:
        connection.send_error(
            msg["id"], websocket_api.ERR_NOT_FOUND, "This item cannot be chosen"
        )
        return
    connection.send_result(msg["id"])


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/subscribe",
        vol.Required("devices"): vol.All(cv.ensure_list, [str]),
    }
)
@callback
def _subscribe(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send the wallets now and after every change."""
    devices: list[str] = msg["devices"]
    followed: list[Callable[[], None]] = []
    sent: list[dict[str, Any] | None] | None = None

    @callback
    def send() -> None:
        nonlocal sent
        wallets = [
            entry and _describe_wallet(entry)
            for entry in (_find_entry(hass, device_id) for device_id in devices)
        ]
        # Most updates bring nothing new.
        if wallets != sent:
            sent = wallets
            connection.send_event(
                msg["id"], {"now": dt_util.utcnow().timestamp(), "wallets": wallets}
            )

    @callback
    def stop_following() -> None:
        while followed:
            followed.pop()()

    @callback
    def follow() -> None:
        # A wallet that was loaded again has a new coordinator.
        stop_following()
        for device_id in devices:
            entry = _find_entry(hass, device_id)
            if entry and entry.state is ConfigEntryState.LOADED:
                followed.append(entry.runtime_data.async_add_listener(send))
        send()

    @callback
    def entry_changed(_change: ConfigEntryChange, entry: ConfigEntry) -> None:
        if entry.domain == DOMAIN:
            follow()

    stop_entries = async_dispatcher_connect(
        hass, SIGNAL_CONFIG_ENTRY_CHANGED, entry_changed
    )

    @callback
    def unsubscribe() -> None:
        stop_entries()
        stop_following()

    connection.subscriptions[msg["id"]] = unsubscribe
    connection.send_result(msg["id"])
    follow()
