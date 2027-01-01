"""QR codes for the Wallet2Home integration."""

from __future__ import annotations

from collections import Counter
from functools import cached_property
from typing import Any

from homeassistant.components.image import ImageEntity
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_QR_NAME, SUBENTRY_ITEM
from .coordinator import Wallet2HomeConfigEntry, Wallet2HomeCoordinator
from .entity import Wallet2HomeEntity
from .items import SYMBOLS, Item, coins_of
from .qr import draw, drawable

PARALLEL_UPDATES = 0
ITEM_KEY = "item_qr_code"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: Wallet2HomeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the QR codes of the wallet and of its items."""
    coordinator = entry.runtime_data
    items = {
        subentry_id: Item.from_data(subentry.data)
        for subentry_id, subentry in entry.subentries.items()
        if subentry.subentry_type == SUBENTRY_ITEM
    }
    names = Counter(item.name for item in items.values())
    codes = [
        ItemQrCode(hass, coordinator, subentry_id, item, names[item.name] > 1)
        for subentry_id, item in items.items()
    ]
    _remove_old_codes(hass, entry, {code.unique_id for code in codes})
    async_add_entities([AddressQrCode(hass, coordinator), *codes])


@callback
def _remove_old_codes(
    hass: HomeAssistant, entry: Wallet2HomeConfigEntry, current: set[str | None]
) -> None:
    """Remove the QR codes of deleted items."""
    registry = er.async_get(hass)
    prefix = f"{entry.runtime_data.wallet_id}_{ITEM_KEY}_"
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (
            entity.domain == Platform.IMAGE
            and entity.unique_id.startswith(prefix)
            and entity.unique_id not in current
        ):
            registry.async_remove(entity.entity_id)


class AddressQrCode(Wallet2HomeEntity, ImageEntity):
    """The address as a QR code to pay to.

    The code holds only the address, exactly as the official IOTA wallet shows it:
    there is no common format that includes an amount. Addresses look the same on
    several networks, so the network is written below.
    """

    _attr_content_type = "image/png"

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: Wallet2HomeCoordinator,
        key: str = "qr_code",
    ) -> None:
        """Initialize the image."""
        Wallet2HomeEntity.__init__(self, coordinator, key)
        ImageEntity.__init__(self, hass)
        # Only new settings change the picture. A restart does not, so the state must
        # stay the same then.
        self._attr_image_last_updated = coordinator.config_entry.modified_at
        self._name: str = coordinator.config_entry.options.get(CONF_QR_NAME, "")
        self._german = german = hass.config.language.startswith("de")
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


class ItemQrCode(AddressQrCode):
    """The same code with the name, description and price of an item.

    The price is only written next to the code, so that every wallet can scan it.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: Wallet2HomeCoordinator,
        subentry_id: str,
        item: Item,
        name_is_shared: bool,
    ) -> None:
        """Initialize the image."""
        super().__init__(hass, coordinator, ITEM_KEY)
        self._item = item
        amount = f"{item.amount.normalize():f}"
        if self._german:
            amount = amount.replace(".", ",")
        coins = [coin.symbol for coin in coins_of(item, coordinator.network)]
        # The amount in coins changes with the market price, the picture does not.
        self._price = (
            f"{amount} {SYMBOLS[item.currency]} ({'/'.join(coins)})"
            if item.currency
            else f"{amount} {item.coin}"
        )
        self._coins = ", ".join(coins)
        self._attr_unique_id = f"{coordinator.wallet_id}_{ITEM_KEY}_{subentry_id}"
        self._attr_translation_placeholders = {
            "item": f"{item.name} ({self._price})" if name_is_shared else item.name
        }

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return what the picture shows, to compare it."""
        return {
            "address": self.coordinator.address,
            "network": self.coordinator.network.name,
            "item": self._item.name,
            "description": self._item.description or None,
            "amount": float(self._item.amount),
            "coin": self._coins,
            **(
                {"currency": self._item.currency.upper()} if self._item.currency else {}
            ),
        }

    @cached_property
    def _png(self) -> bytes:
        return draw(
            self.coordinator.address,
            # Names may have emojis, which the font does not have.
            " ".join(drawable(self._item.name).split()),
            self._network_label,
            description=self._item.description,
            price=f"{'Preis' if self._german else 'Price'}: {self._price}",
        )
