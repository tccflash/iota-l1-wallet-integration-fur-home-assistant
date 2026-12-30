"""Switches for the Wallet2Home integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import Wallet2HomeConfigEntry, Wallet2HomeCoordinator
from .entity import ControlEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Wallet2HomeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches."""
    async_add_entities([PauseSwitch(entry.runtime_data)])


class PauseSwitch(ControlEntity, SwitchEntity):
    """While on, payments still count as income but start nothing."""

    def __init__(self, coordinator: Wallet2HomeCoordinator) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, "pause")

    @property
    def is_on(self) -> bool:
        """Return whether the wallet is paused."""
        return self.coordinator.paused

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Pause the wallet."""
        await self.coordinator.async_set_paused(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Let payments start something again."""
        await self.coordinator.async_set_paused(False)
