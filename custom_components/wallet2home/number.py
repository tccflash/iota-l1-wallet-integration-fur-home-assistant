"""Numbers for the Wallet2Home integration."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberMode,
    RestoreNumber,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import MAX_MANUAL_MINUTES
from .coordinator import Wallet2HomeConfigEntry, Wallet2HomeCoordinator
from .entity import ControlEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Wallet2HomeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the numbers."""
    async_add_entities([ManualDuration(entry.runtime_data)])


class ManualDuration(ControlEntity, RestoreNumber):
    """How long the button starts a timer for."""

    _attr_device_class = NumberDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_native_min_value = 1
    _attr_native_max_value = MAX_MANUAL_MINUTES
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: Wallet2HomeCoordinator) -> None:
        """Initialize the number."""
        super().__init__(coordinator, "manual_duration")

    async def async_added_to_hass(self) -> None:
        """Restore the last value."""
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last and last.native_value is not None:
            self.coordinator.manual_minutes = int(last.native_value)

    @property
    def native_value(self) -> int:
        """Return the minutes."""
        return self.coordinator.manual_minutes

    async def async_set_native_value(self, value: float) -> None:
        """Change the minutes."""
        self.coordinator.manual_minutes = int(value)
        self.async_write_ha_state()
