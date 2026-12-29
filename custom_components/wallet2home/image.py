"""QR code for the Wallet2Home integration."""

from __future__ import annotations

from functools import cached_property
from typing import Any

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_QR_NAME
from .coordinator import Wallet2HomeConfigEntry, Wallet2HomeCoordinator
from .entity import Wallet2HomeEntity
from .qr import draw

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Wallet2HomeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the QR code."""
    async_add_entities([AddressQrCode(hass, entry.runtime_data)])


class AddressQrCode(Wallet2HomeEntity, ImageEntity):
    """The address as a QR code to pay to.

    The code holds only the address, exactly as the official IOTA wallet shows it:
    there is no common format that includes an amount. Addresses look the same on all
    networks, so the network is written below.
    """

    _attr_content_type = "image/png"

    def __init__(
        self, hass: HomeAssistant, coordinator: Wallet2HomeCoordinator
    ) -> None:
        """Initialize the image."""
        Wallet2HomeEntity.__init__(self, coordinator, "qr_code")
        ImageEntity.__init__(self, hass)
        # Only new settings change the picture. A restart does not, so the state must
        # stay the same then.
        self._attr_image_last_updated = coordinator.config_entry.modified_at
        self._name: str = coordinator.config_entry.options.get(CONF_QR_NAME, "")
        german = hass.config.language.startswith("de")
        self._network_label = (
            f"{'Netzwerk' if german else 'Network'}: {coordinator.network.name}"
        )

    @property
    def available(self) -> bool:
        """Stay available: the address is known without the node."""
        return True

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return what the picture shows, to compare it."""
        return {
            "address": self.coordinator.address,
            "network": self.coordinator.network.name,
            "qr_name": self._name or None,
        }

    @cached_property
    def _png(self) -> bytes:
        return draw(self.coordinator.address, self._name, self._network_label)

    def image(self) -> bytes:
        """Return the picture."""
        return self._png
