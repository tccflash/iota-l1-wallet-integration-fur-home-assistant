"""Binary sensors for the Wallet2Home integration."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import TIMER_COUNT
from .coordinator import Wallet2HomeConfigEntry, Wallet2HomeCoordinator
from .entity import ExpiringEntity, TimerEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Wallet2HomeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            IncomingTransactionSensor(coordinator),
            *(TimerRunningSensor(coordinator, index) for index in range(TIMER_COUNT)),
        ]
    )


class IncomingTransactionSensor(ExpiringEntity, BinarySensorEntity):
    """On for a while after coins were received."""

    def __init__(self, coordinator: Wallet2HomeCoordinator) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, "incoming_transaction")

    @property
    def _until(self) -> datetime | None:
        return self.coordinator.data.incoming_until

    @property
    def is_on(self) -> bool:
        """Return whether coins were received recently."""
        return self._is_active


class TimerRunningSensor(TimerEntity, BinarySensorEntity):
    """On while a timer is running."""

    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator: Wallet2HomeCoordinator, index: int) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, index, "timer")

    @property
    def is_on(self) -> bool:
        """Return whether the timer is running."""
        return self._is_active

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Describe the running timer."""
        timer = self._timer
        if timer is None or not self._is_active:
            return None
        attributes = {
            "ends": timer.ends,
            "duration": timer.duration.total_seconds(),
            "amount": float(timer.amount),
        }
        if timer.token:
            attributes["token_amount"] = float(timer.token)
        return attributes
