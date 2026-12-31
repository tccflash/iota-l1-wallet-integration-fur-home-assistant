"""Base entity for the Wallet2Home integration."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .client import Transaction
from .const import CONF_TIMER_NAMES, DEFAULT_TIMER_NAMES, DOMAIN
from .coordinator import Wallet2HomeCoordinator
from .networks import Network
from .timers import Timer


def transaction_attributes(
    transaction: Transaction | None, network: Network
) -> dict[str, Any] | None:
    """Describe a transaction."""
    if transaction is None:
        return None
    attributes: dict[str, Any] = {
        "timestamp": transaction.timestamp,
        "counterparties": list(transaction.counterparties),
        "digest": transaction.digest,
        "explorer_url": network.explorer_url(transaction.digest),
    }
    if transaction.fee is not None:
        attributes["fee"] = float(transaction.fee)
        if network.has_staking:
            attributes["is_stake"] = transaction.is_stake
        attributes["is_swap"] = transaction.is_swap
    return attributes


class Wallet2HomeEntity(CoordinatorEntity[Wallet2HomeCoordinator]):
    """An entity of a wallet."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: Wallet2HomeCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_translation_placeholders = {
            "coin": coordinator.network.coin,
            "token": coordinator.network.token.symbol
            if coordinator.network.token
            else "",
        }
        self._attr_unique_id = f"{coordinator.wallet_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.wallet_id)},
            name=coordinator.config_entry.title,
            manufacturer=coordinator.network.name,
            model="L1 Wallet",
            entry_type=DeviceEntryType.SERVICE,
            # Shown as a button on the device page: all transactions of the wallet.
            configuration_url=coordinator.network.address_url.format(
                address=coordinator.address
            ),
        )


class ControlEntity(Wallet2HomeEntity):
    """An entity to operate the timers with."""

    @property
    def available(self) -> bool:
        """Stay usable while the node cannot be reached."""
        return True


class ExpiringEntity(Wallet2HomeEntity):
    """An entity that is active until a point in time and updates itself then."""

    _cancel_expiry: CALLBACK_TYPE | None = None

    @property
    def _until(self) -> datetime | None:
        raise NotImplementedError

    @property
    def _is_active(self) -> bool:
        until = self._until
        return until is not None and dt_util.utcnow() < until

    async def async_added_to_hass(self) -> None:
        """Wait for the end if active."""
        await super().async_added_to_hass()
        self.async_on_remove(self._stop_waiting)
        self._wait_for_end()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._wait_for_end()
        super()._handle_coordinator_update()

    @callback
    def _stop_waiting(self) -> None:
        if self._cancel_expiry:
            self._cancel_expiry()
            self._cancel_expiry = None

    @callback
    def _wait_for_end(self) -> None:
        self._stop_waiting()
        until = self._until
        if until and self._is_active:
            self._cancel_expiry = async_track_point_in_utc_time(
                self.hass, self._expired, until
            )

    @callback
    def _expired(self, _now: datetime) -> None:
        self._cancel_expiry = None
        self.async_write_ha_state()


class TimerEntity(ExpiringEntity):
    """An entity of one of the timers."""

    def __init__(
        self, coordinator: Wallet2HomeCoordinator, index: int, translation_key: str
    ) -> None:
        """Initialize the entity."""
        key = f"timer_{index + 1}"
        super().__init__(coordinator, translation_key)
        self._index = index
        self._attr_unique_id = f"{coordinator.wallet_id}_{translation_key}_{index + 1}"
        names = coordinator.config_entry.options.get(CONF_TIMER_NAMES, {})
        self._attr_translation_placeholders = {
            "timer": names.get(key) or DEFAULT_TIMER_NAMES[key]
        }

    @property
    def available(self) -> bool:
        """Keep running, and switch off, while the node cannot be reached."""
        return True

    @property
    def _timer(self) -> Timer | None:
        return self.coordinator.data.timers[self._index]

    @property
    def _until(self) -> datetime | None:
        return self._timer.ends if self._timer else None
