"""Sensors for the Wallet2Home integration."""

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

from .client import StakeSummary, Transaction
from .const import EVENT_PAUSED, EVENT_UNLISTED, TIMER_COUNT
from .coordinator import Wallet2HomeConfigEntry, Wallet2HomeCoordinator, WalletData
from .entity import Wallet2HomeEntity, TimerEntity, transaction_attributes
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
    in_token: bool = False
    # The unit is the coin of this transaction, if there is one.
    transaction_fn: Callable[[WalletData], Transaction | None] = lambda data: None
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
        transaction_fn=lambda data: data.last_outgoing,
        attributes_fn=lambda data, network: transaction_attributes(
            data.last_outgoing, network
        ),
    ),
    WalletSensorDescription(
        key="last_incoming",
        suggested_display_precision=COIN_PRECISION,
        value_fn=lambda data: data.last_incoming and data.last_incoming.amount,
        transaction_fn=lambda data: data.last_incoming,
        attributes_fn=lambda data, network: transaction_attributes(
            data.last_incoming, network
        ),
    ),
)

# Only on networks with a stablecoin.
TOKEN_SENSORS = (
    WalletSensorDescription(
        key="token_balance",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        value_fn=lambda data: data.token_balance,
        in_token=True,
    ),
)


@dataclass(frozen=True, kw_only=True)
class PriceSensorDescription(SensorEntityDescription):
    """Describes a sensor that depends on the market price."""

    value_fn: Callable[[Price], Decimal | None]
    currency_per_coin: str | None = None


PRICE_SENSORS = (
    PriceSensorDescription(
        key="price_eur",
        currency_per_coin="EUR",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=5,
        value_fn=lambda price: price.eur,
    ),
    PriceSensorDescription(
        key="price_usd",
        currency_per_coin="USD",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=5,
        value_fn=lambda price: price.usd,
    ),
    PriceSensorDescription(
        key="price_change_24h",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda price: price.change_24h,
    ),
)

VALUE_SENSORS = (
    PriceSensorDescription(
        key="value_eur",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="EUR",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda price: price.eur,
    ),
    PriceSensorDescription(
        key="value_usd",
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement="USD",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        value_fn=lambda price: price.usd,
    ),
)


@dataclass(frozen=True, kw_only=True)
class IncomeSensorDescription(SensorEntityDescription):
    """Describes the income of one period in one currency."""

    period: Period
    value_fn: Callable[[Totals], Decimal]
    in_token: bool = False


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

TOKEN_INCOME_SENSORS = tuple(
    IncomeSensorDescription(
        key=f"income_{period}_token",
        state_class=SensorStateClass.TOTAL,
        suggested_display_precision=2,
        period=period,
        value_fn=lambda totals: totals.token,
        in_token=True,
    )
    for period in Period
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Wallet2HomeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    sensors, income_sensors = SENSORS, INCOME_SENSORS
    if not coordinator.network.has_staking:
        sensors = tuple(s for s in sensors if s.key != "staked_balance")
    if coordinator.network.token:
        sensors += TOKEN_SENSORS
        income_sensors += TOKEN_INCOME_SENSORS
    async_add_entities(
        [
            *(Wallet2HomeSensor(coordinator, description) for description in sensors),
            *(PriceSensor(coordinator, description) for description in PRICE_SENSORS),
            *(ValueSensor(coordinator, description) for description in VALUE_SENSORS),
            *(IncomeSensor(coordinator, description) for description in income_sensors),
            LastPurchaseSensor(coordinator),
            LastQuantitySensor(coordinator),
            *(TimerEndSensor(coordinator, index) for index in range(TIMER_COUNT)),
        ]
    )


def _unit(
    coordinator: Wallet2HomeCoordinator,
    description: WalletSensorDescription | IncomeSensorDescription,
) -> str:
    network = coordinator.network
    if description.in_token and network.token:
        return network.token.symbol
    return network.coin


class Wallet2HomeSensor(Wallet2HomeEntity, SensorEntity):
    """An amount of coins."""

    entity_description: WalletSensorDescription

    def __init__(
        self, coordinator: Wallet2HomeCoordinator, description: WalletSensorDescription
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_unit_of_measurement(self) -> str:
        """Return the coin."""
        transaction = self.entity_description.transaction_fn(self.coordinator.data)
        if transaction:
            return transaction.coin
        return _unit(self.coordinator, self.entity_description)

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


class PriceSensor(Wallet2HomeEntity, SensorEntity):
    """The market price."""

    entity_description: PriceSensorDescription
    _attr_attribution = ATTRIBUTION

    def __init__(
        self, coordinator: Wallet2HomeCoordinator, description: PriceSensorDescription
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
        """Return whether the price is known."""
        return self.coordinator.price is not None

    @property
    def native_value(self) -> Decimal | None:
        """Return the price."""
        if (price := self.coordinator.price) is None:
            return None
        return self.entity_description.value_fn(price)


class ValueSensor(PriceSensor):
    """What the wallet is worth, all coins together."""

    @property
    def available(self) -> bool:
        """Return whether the wallet and all prices needed are known."""
        return self.coordinator.last_update_success and self.native_value is not None

    @property
    def native_value(self) -> Decimal | None:
        """Return the value."""
        network, data = self.coordinator.network, self.coordinator.data
        holdings = {network.coin: data.balance + data.stakes.total}
        if network.token and data.token_balance:
            holdings[network.token.symbol] = data.token_balance
        value = Decimal(0)
        for coin, amount in holdings.items():
            if (price := self.coordinator.price_of(coin)) is None:
                return None
            value += amount * self.entity_description.value_fn(price)
        return value


class LastPurchaseSensor(Wallet2HomeEntity, SensorEntity):
    """The name of what was bought last, to show it on a dashboard."""

    def __init__(self, coordinator: Wallet2HomeCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, "last_purchase")

    @property
    def available(self) -> bool:
        """Stay available: what was bought does not depend on the node."""
        return True

    @property
    def native_value(self) -> str | None:
        """Return the name from the list."""
        if (purchase := self.coordinator.data.last_purchase) is None:
            return None
        # An automation for the item must not run during a pause.
        return EVENT_PAUSED if purchase.paused else purchase.name or EVENT_UNLISTED

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return what was paid."""
        if (purchase := self.coordinator.data.last_purchase) is None:
            return None
        return {
            "item": purchase.name,
            "quantity": purchase.quantity if purchase.name else None,
            "amount": float(purchase.amount),
            "coin": purchase.coin,
            "timestamp": purchase.timestamp,
        }


class LastQuantitySensor(Wallet2HomeEntity, SensorEntity):
    """How many of the item the last payment bought."""

    def __init__(self, coordinator: Wallet2HomeCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, "last_purchase_quantity")

    @property
    def available(self) -> bool:
        """Stay available: what was bought does not depend on the node."""
        return True

    @property
    def native_value(self) -> int | None:
        """Return the quantity, None if nothing from the list may be handed out."""
        purchase = self.coordinator.data.last_purchase
        if purchase is None or purchase.paused or not purchase.name:
            return None
        return purchase.quantity


class IncomeSensor(Wallet2HomeEntity, SensorEntity):
    """What was received today, this month or this year."""

    entity_description: IncomeSensorDescription

    def __init__(
        self, coordinator: Wallet2HomeCoordinator, description: IncomeSensorDescription
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description
        if description.device_class is SensorDeviceClass.MONETARY:
            self._attr_attribution = ATTRIBUTION
        else:
            self._attr_native_unit_of_measurement = _unit(coordinator, description)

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

    def __init__(self, coordinator: Wallet2HomeCoordinator, index: int) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, index, "timer_end")

    @property
    def native_value(self) -> datetime | None:
        """Return when the timer ends, or None if it is not running."""
        return self._until if self._is_active else None
