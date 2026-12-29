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
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from .client import StakeSummary
from .const import TIMER_COUNT
from .coordinator import IotappuhassConfigEntry, IotappuhassCoordinator, WalletData
from .entity import IotappuhassEntity, TimerEntity, transaction_attributes
from .income import Period, Totals, current_totals
from .networks import Network
from .price import ATTRIBUTION, Price

PARALLEL_UPDATES = 0

# Small payments must not look like zero. The state itself is always exact.
COIN_PRECISION = 4


@dataclass(frozen=True, kw_only=True)
class WalletSensorDescription(SensorEntityDescription):
    """Describes a wallet sensor."""

    value_fn: Callable[[WalletData], Decimal | None]
    attributes_fn: Callable[[WalletData, Network], dict[str, Any] | None] = (
        lambda data, network: None
    )


def _stake_attributes(stakes: StakeSummary) -> dict[str, Any]:
    values = {
        "active": stakes.active,
        "pending": stakes.pending,
        "timelocked": stakes.timelocked,
        "estimated_reward": stakes.estimated_reward,
    }
    return {key: float(value) for key, value in values.items() if value is not None}


SENSORS = (
    WalletSensorDescription(
        key="balance",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=COIN_PRECISION,
        value_fn=lambda data: data.balance,
    ),
    WalletSensorDescription(
        key="staked_balance",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=COIN_PRECISION,
        value_fn=lambda data: data.stakes.total,
        attributes_fn=lambda data, _: _stake_attributes(data.stakes),
    ),
    WalletSensorDescription(
        key="last_outgoing",
        suggested_display_precision=COIN_PRECISION,
        value_fn=lambda data: data.last_outgoing and data.last_outgoing.amount,
        attributes_fn=lambda data, network: transaction_attributes(
            data.last_outgoing, network
        ),
    ),
    WalletSensorDescription(
        key="last_incoming",
        suggested_display_precision=COIN_PRECISION,
        value_fn=lambda data: data.last_incoming and data.last_incoming.amount,
        attributes_fn=lambda data, network: transaction_attributes(
            data.last_incoming, network
        ),
    ),
)


@dataclass(frozen=True, kw_only=True)
class PriceSensorDescription(SensorEntityDescription):
    """Describes a sensor that depends on the market price."""

    value_fn: Callable[[Price, WalletData], Decimal | None]
    uses_wallet: bool = False
    currency_per_coin: str | None = None


def _holdings(data: WalletData) -> Decimal:
    return data.balance + data.stakes.total


PRICE_SENSORS = (
    PriceSensorDescription(
        key="price_eur",
        currency_per_coin="EUR",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=5,
        value_fn=lambda price, _: price.eur,
    ),
    PriceSensorDescription(
        key="price_usd",
        currency_per_coin="USD",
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


@dataclass(frozen=True, kw_only=True)
class IncomeSensorDescription(SensorEntityDescription):
    """Describes the income of one period in one currency."""

    period: Period
    value_fn: Callable[[Totals], Decimal]


INCOME_SENSORS = tuple(
    description
    for period in Period
    for description in (
        IncomeSensorDescription(
            key=f"income_{period}_iota",
            state_class=SensorStateClass.TOTAL,
            suggested_display_precision=COIN_PRECISION,
            period=period,
            value_fn=lambda totals: totals.coins,
        ),
        IncomeSensorDescription(
            key=f"income_{period}_eur",
            device_class=SensorDeviceClass.MONETARY,
            native_unit_of_measurement="EUR",
            state_class=SensorStateClass.TOTAL,
            suggested_display_precision=2,
            period=period,
            value_fn=lambda totals: totals.eur,
        ),
        IncomeSensorDescription(
            key=f"income_{period}_usd",
            device_class=SensorDeviceClass.MONETARY,
            native_unit_of_measurement="USD",
            state_class=SensorStateClass.TOTAL,
            suggested_display_precision=2,
            period=period,
            value_fn=lambda totals: totals.usd,
        ),
    )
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
            *(IncomeSensor(coordinator, description) for description in INCOME_SENSORS),
            *(TimerEndSensor(coordinator, index) for index in range(TIMER_COUNT)),
        ]
    )


class IotappuhassSensor(IotappuhassEntity, SensorEntity):
    """An amount of coins."""

    entity_description: WalletSensorDescription

    def __init__(
        self, coordinator: IotappuhassCoordinator, description: WalletSensorDescription
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._attr_native_unit_of_measurement = coordinator.network.coin

    @property
    def native_value(self) -> Decimal | None:
        """Return the amount."""
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return details."""
        return self.entity_description.attributes_fn(
            self.coordinator.data, self.coordinator.network
        )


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
        if currency := description.currency_per_coin:
            self._attr_native_unit_of_measurement = (
                f"{currency}/{coordinator.network.coin}"
            )

    async def async_added_to_hass(self) -> None:
        """Follow the price as well as the wallet."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self.coordinator.prices.async_add_listener(self.async_write_ha_state)
        )

    @property
    def available(self) -> bool:
        """Return whether everything needed is known."""
        return self.coordinator.price is not None and (
            super().available or not self.entity_description.uses_wallet
        )

    @property
    def native_value(self) -> Decimal | None:
        """Return the price or value."""
        if (price := self.coordinator.price) is None:
            return None
        return self.entity_description.value_fn(price, self.coordinator.data)


class IncomeSensor(IotappuhassEntity, SensorEntity):
    """What was received today, this month or this year."""

    entity_description: IncomeSensorDescription

    def __init__(
        self, coordinator: IotappuhassCoordinator, description: IncomeSensorDescription
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description
        if description.device_class is SensorDeviceClass.MONETARY:
            self._attr_attribution = ATTRIBUTION
        else:
            self._attr_native_unit_of_measurement = coordinator.network.coin

    async def async_added_to_hass(self) -> None:
        """Start again from zero when a new day begins."""
        await super().async_added_to_hass()

        @callback
        def midnight(_: datetime) -> None:
            self.async_write_ha_state()

        self.async_on_remove(
            async_track_time_change(self.hass, midnight, hour=0, minute=0, second=0)
        )

    @property
    def available(self) -> bool:
        """Stay available: the income is known even while the node cannot be reached."""
        return True

    @property
    def _totals(self) -> Totals:
        return current_totals(
            self.coordinator.data.income,
            self.entity_description.period,
            dt_util.utcnow(),
        )

    @property
    def native_value(self) -> Decimal:
        """Return the sum."""
        return self.entity_description.value_fn(self._totals)

    @property
    def last_reset(self) -> datetime:
        """Return when the period began."""
        return self._totals.start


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
