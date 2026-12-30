"""Buttons for the Wallet2Home integration."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.components.button import ButtonEntity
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
    """Set up the buttons."""
    async_add_entities(
        [StartTimerButton(entry.runtime_data), StopTimersButton(entry.runtime_data)]
    )


class StartTimerButton(ControlEntity, ButtonEntity):
    """Starts a timer as if somebody had paid. Also works during a pause."""

    def __init__(self, coordinator: Wallet2HomeCoordinator) -> None:
        """Initialize the button."""
        super().__init__(coordinator, "start_timer")

    async def async_press(self) -> None:
        """Start or extend a timer."""
        await self.coordinator.async_start_timer(
            timedelta(minutes=self.coordinator.manual_minutes)
        )


class StopTimersButton(ControlEntity, ButtonEntity):
    """Stops all timers of the wallet."""

    def __init__(self, coordinator: Wallet2HomeCoordinator) -> None:
        """Initialize the button."""
        super().__init__(coordinator, "stop_timers")

    async def async_press(self) -> None:
        """Stop all timers."""
        await self.coordinator.async_stop_all_timers()
