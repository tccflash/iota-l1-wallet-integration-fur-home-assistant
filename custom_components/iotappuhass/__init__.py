"""The IOTAppuHASS integration."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import (
    IotappuhassConfigEntry,
    IotappuhassCoordinator,
    wallet_store,
)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.EVENT,
    Platform.IMAGE,
    Platform.SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: IotappuhassConfigEntry) -> bool:
    """Set up a wallet."""
    coordinator = IotappuhassCoordinator(hass, entry)
    await coordinator.prices.async_ensure()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    coordinator.async_follow_price()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Also called when an item is added to the list, changed or removed.
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: IotappuhassConfigEntry) -> None:
    hass.config_entries.async_schedule_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: IotappuhassConfigEntry
) -> bool:
    """Unload a wallet."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(
    hass: HomeAssistant, entry: IotappuhassConfigEntry
) -> None:
    """Delete the stored data of a removed wallet."""
    await wallet_store(hass, entry.entry_id).async_remove()
