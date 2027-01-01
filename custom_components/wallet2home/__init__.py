"""The Wallet2Home integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .card import async_setup_card
from .const import DOMAIN
from .coordinator import (
    Wallet2HomeConfigEntry,
    Wallet2HomeCoordinator,
    wallet_store,
)
from .price import price_coordinator
from .services import async_setup_services

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.EVENT,
    Platform.IMAGE,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the actions and the dashboard card."""
    async_setup_services(hass)
    await async_setup_card(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: Wallet2HomeConfigEntry) -> bool:
    """Set up a wallet."""
    # Also called when an item is added to the list, changed or removed. First of all,
    # because reading a wallet can take a while and nothing may be missed meanwhile.
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    coordinator = Wallet2HomeCoordinator(hass, entry)
    await coordinator.prices.async_ensure()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    coordinator.async_follow_price()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_reload(hass: HomeAssistant, entry: Wallet2HomeConfigEntry) -> None:
    hass.config_entries.async_schedule_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: Wallet2HomeConfigEntry
) -> bool:
    """Unload a wallet."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(
    hass: HomeAssistant, entry: Wallet2HomeConfigEntry
) -> None:
    """Delete the stored data of a removed wallet."""
    await wallet_store(hass, entry.entry_id).async_remove()
    if not any(e is not entry for e in hass.config_entries.async_entries(DOMAIN)):
        await price_coordinator(hass).async_forget()
