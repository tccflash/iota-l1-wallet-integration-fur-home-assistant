"""Payment and purchase events for the Wallet2Home integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.start import async_at_started

from .const import EVENT_PAUSED, EVENT_PAYMENT, EVENT_UNLISTED, KIND_FIXED, KIND_TIMER
from .coordinator import (
    Wallet2HomeConfigEntry,
    Wallet2HomeCoordinator,
    Payment,
)
from .entity import Wallet2HomeEntity
from .price import ATTRIBUTION

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Wallet2HomeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the events."""
    async_add_entities(
        [PaymentEvent(entry.runtime_data), PurchaseEvent(entry.runtime_data)]
    )


class WalletEvent(Wallet2HomeEntity, EventEntity):
    """Fires once for each received payment."""

    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: Wallet2HomeCoordinator, key: str) -> None:
        """Initialize the event."""
        super().__init__(coordinator, key)
        # A failed update or a timer changed by hand notify as well, with the payments
        # of the last good update.
        self._fired: tuple[Payment, ...] = ()

    def _describe(self, payment: Payment) -> tuple[str, dict[str, Any]]:
        """Return the type of the event and what is special about it."""
        raise NotImplementedError

    @property
    def available(self) -> bool:
        """Stay available, or coming back would look like a new payment."""
        return True

    async def async_added_to_hass(self) -> None:
        """Fire for payments received while Home Assistant was off."""
        await super().async_added_to_hass()

        @callback
        def fire(_: HomeAssistant) -> None:
            self._fire()

        # Before that, automations are not listening yet.
        self.async_on_remove(async_at_started(self.hass, fire))

    @callback
    def _handle_coordinator_update(self) -> None:
        self._fire()

    @callback
    def _fire(self) -> None:
        payments = self.coordinator.data.payments
        if payments is self._fired:
            return
        self._fired = payments
        for payment in payments:
            amount, price = payment.transaction.amount, payment.price
            event_type, details = self._describe(payment)
            self._trigger_event(
                event_type,
                {
                    "amount": float(amount),
                    "coin": payment.transaction.coin,
                    "value_eur": float(amount * price.eur) if price else None,
                    "value_usd": float(amount * price.usd) if price else None,
                    **details,
                    "sender": payment.transaction.counterparties[0],
                    "timestamp": payment.transaction.timestamp.isoformat(),
                    "digest": payment.transaction.digest,
                    "explorer_url": self.coordinator.network.explorer_url(
                        payment.transaction.digest
                    ),
                },
            )
            self.async_write_ha_state()


class PaymentEvent(WalletEvent):
    """Tells that something was paid."""

    _attr_event_types = [EVENT_PAYMENT]

    def __init__(self, coordinator: Wallet2HomeCoordinator) -> None:
        """Initialize the event."""
        super().__init__(coordinator, "payment")

    def _describe(self, payment: Payment) -> tuple[str, dict[str, Any]]:
        return EVENT_PAYMENT, {
            "below_minimum": payment.below_minimum,
            "paused": payment.paused,
        }


class PurchaseEvent(WalletEvent):
    """Tells what was bought: the type of the event is the name of the item."""

    def __init__(self, coordinator: Wallet2HomeCoordinator) -> None:
        """Initialize the event."""
        super().__init__(coordinator, "purchase")
        # Several items can share a name, for example the same coffee in two coins.
        names = dict.fromkeys(item.name for item in coordinator.items)
        self._attr_event_types = [*names, EVENT_UNLISTED, EVENT_PAUSED]

    def _describe(self, payment: Payment) -> tuple[str, dict[str, Any]]:
        if item := payment.item:
            event_type = item.name
            details = {
                "item": item.name,
                "quantity": payment.quantity,
                "kind": KIND_TIMER if item.duration else KIND_FIXED,
                "selected": payment.card is not None,
            }
        else:
            event_type = EVENT_UNLISTED
            details = {"item": None, "quantity": None, "kind": None, "selected": False}
        # Then no automation for the item may run.
        return EVENT_PAUSED if payment.paused else event_type, details
