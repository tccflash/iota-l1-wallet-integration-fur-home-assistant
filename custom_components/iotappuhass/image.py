"""QR code for the IOTAppuHASS integration."""

from __future__ import annotations

from functools import cached_property
from io import BytesIO
from typing import Any

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
import segno

from .coordinator import IotappuhassConfigEntry, IotappuhassCoordinator
from .entity import IotappuhassEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IotappuhassConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the QR code."""
    async_add_entities([AddressQrCode(hass, entry.runtime_data)])


class AddressQrCode(IotappuhassEntity, ImageEntity):
    """The address as a QR code to pay to.

    Only the address, exactly as the official IOTA wallet shows it: there is no
    common format that includes an amount.
    """

    _attr_content_type = "image/png"

    def __init__(
        self, hass: HomeAssistant, coordinator: IotappuhassCoordinator
    ) -> None:
        """Initialize the image."""
        IotappuhassEntity.__init__(self, coordinator, "qr_code")
        ImageEntity.__init__(self, hass)
        # The picture never changes, so neither should the state after a restart.
        self._attr_image_last_updated = coordinator.config_entry.created_at

    @property
    def available(self) -> bool:
        """Stay available: the address is known without the node."""
        return True

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the address, to compare or show it."""
        return {"address": self.coordinator.address}

    @cached_property
    def _png(self) -> bytes:
        png = BytesIO()
        segno.make(self.coordinator.address, error="m", micro=False).save(
            png, kind="png", scale=20, border=4
        )
        return png.getvalue()

    def image(self) -> bytes:
        """Return the picture."""
        return self._png
