"""Payment event for the IOTAppuHASS integration."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.start import async_at_started

from .const import EVENT_PAYMENT
from .coordinator import IotappuhassConfigEntry, IotappuhassCoordinator, WalletData
from .entity import IotappuhassEntity
from .price import ATTRIBUTION

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IotappuhassConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the payment event."""
    async_add_entities([PaymentEvent(entry.runtime_data)])


class PaymentEvent(IotappuhassEntity, EventEntity):
    """Fires once for each received payment."""

    _attr_attribution = ATTRIBUTION
    _attr_event_types = [EVENT_PAYMENT]

    def __init__(self, coordinator: IotappuhassCoordinator) -> None:
        """Initialize the event."""
        super().__init__(coordinator, "payment")
        # A failed update notifies as well, with the data of the last good one.
        self._fired: WalletData | None = None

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
        data = self.coordinator.data
        if data is self._fired:
            return
        self._fired = data
        for payment in data.payments:
            amount, price = payment.transaction.amount, payment.price
            self._trigger_event(
                EVENT_PAYMENT,
                {
                    "amount": float(amount),
                    "coin": self.coordinator.network.coin,
                    "value_eur": float(amount * price.eur) if price else None,
                    "value_usd": float(amount * price.usd) if price else None,
                    "below_minimum": payment.below_minimum,
                    "sender": payment.transaction.counterparties[0],
                    "timestamp": payment.transaction.timestamp.isoformat(),
                    "digest": payment.transaction.digest,
                    "explorer_url": self.coordinator.network.explorer_url(
                        payment.transaction.digest
                    ),
                },
            )
            self.async_write_ha_state()
