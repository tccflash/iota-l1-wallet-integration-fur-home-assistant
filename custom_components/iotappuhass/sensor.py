"""Sensors for the IOTAppuHASS integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import IotappuhassConfigEntry, IotappuhassCoordinator, WalletData
from .const import TIMER_COUNT
from .entity import IotappuhassEntity, TimerEntity, transaction_attributes

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class IotaSensorDescription(SensorEntityDescription):
    """Describes a wallet sensor."""

    value_fn: Callable[[WalletData], Decimal | None]
    attributes_fn: Callable[[WalletData], dict[str, Any] | None] = lambda _: None


SENSORS = (
    IotaSensorDescription(
        key="balance",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: data.balance,
    ),
    IotaSensorDescription(
        key="staked_balance",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: data.stakes.total,
        attributes_fn=lambda data: {
            "active": float(data.stakes.active),
            "pending": float(data.stakes.pending),
            "timelocked": float(data.stakes.timelocked),
            "estimated_reward": float(data.stakes.estimated_reward),
        },
    ),
    IotaSensorDescription(
        key="last_outgoing",
        suggested_display_precision=2,
        value_fn=lambda data: data.last_outgoing and data.last_outgoing.amount,
        attributes_fn=lambda data: transaction_attributes(data.last_outgoing),
    ),
    IotaSensorDescription(
        key="last_incoming",
        suggested_display_precision=2,
        value_fn=lambda data: data.last_incoming and data.last_incoming.amount,
        attributes_fn=lambda data: transaction_attributes(data.last_incoming),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IotappuhassConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            *(IotappuhassSensor(coordinator, description) for description in SENSORS),
            *(TimerEndSensor(coordinator, index) for index in range(TIMER_COUNT)),
        ]
    )


class IotappuhassSensor(IotappuhassEntity, SensorEntity):
    """An IOTA amount."""

    entity_description: IotaSensorDescription
    _attr_native_unit_of_measurement = "IOTA"

    def __init__(
        self, coordinator: IotappuhassCoordinator, description: IotaSensorDescription
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Decimal | None:
        """Return the amount."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return details."""
        return self.entity_description.attributes_fn(self.coordinator.data)


class TimerEndSensor(TimerEntity, SensorEntity):
    """End of a running timer."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: IotappuhassCoordinator, index: int) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, index, "timer_end")

    @property
    def native_value(self) -> datetime | None:
        """Return when the timer ends, or None if it is not running."""
        return self._until if self._is_active else None
