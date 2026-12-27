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
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import IotappuhassConfigEntry, IotappuhassCoordinator, WalletData
from .const import TIMER_COUNT
from .entity import IotappuhassEntity, TimerEntity, transaction_attributes
from .price import ATTRIBUTION, Price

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


@dataclass(frozen=True, kw_only=True)
class PriceSensorDescription(SensorEntityDescription):
    """Describes a sensor that depends on the market price."""

    value_fn: Callable[[Price, WalletData], Decimal | None]
    uses_wallet: bool = False


def _holdings(data: WalletData) -> Decimal:
    return data.balance + data.stakes.total


PRICE_SENSORS = (
    PriceSensorDescription(
        key="price_eur",
        native_unit_of_measurement="EUR/IOTA",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=5,
        value_fn=lambda price, _: price.eur,
    ),
    PriceSensorDescription(
        key="price_usd",
        native_unit_of_measurement="USD/IOTA",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=5,
        value_fn=lambda price, _: price.usd,
    ),
    PriceSensorDescription(
        key="price_change_24h",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda price, _: price.change_24h,
    ),
    PriceSensorDescription(
        key="value_eur",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="EUR",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda price, data: price.eur * _holdings(data),
        uses_wallet=True,
    ),
    PriceSensorDescription(
        key="value_usd",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="USD",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda price, data: price.usd * _holdings(data),
        uses_wallet=True,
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
            *(PriceSensor(coordinator, description) for description in PRICE_SENSORS),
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


class PriceSensor(IotappuhassEntity, SensorEntity):
    """The market price, or what the wallet is worth."""

    entity_description: PriceSensorDescription
    _attr_attribution = ATTRIBUTION

    def __init__(
        self, coordinator: IotappuhassCoordinator, description: PriceSensorDescription
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    async def async_added_to_hass(self) -> None:
        """Follow the price as well as the wallet."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.coordinator.price.async_add_listener(self.async_write_ha_state)
        )

    @property
    def available(self) -> bool:
        """Return whether everything needed is known."""
        return self.coordinator.price.price is not None and (
            super().available or not self.entity_description.uses_wallet
        )

    @property
    def native_value(self) -> Decimal | None:
        """Return the price or value."""
        if (price := self.coordinator.price.price) is None:
            return None
        return self.entity_description.value_fn(price, self.coordinator.data)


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
