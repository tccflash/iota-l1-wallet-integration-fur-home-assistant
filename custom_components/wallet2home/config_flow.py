"""Config flow for the Wallet2Home integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import voluptuous as vol
from yarl import URL

from homeassistant.config_entries import (
    SOURCE_USER,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.const import CONF_DESCRIPTION, CONF_ICON, CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    DurationSelector,
    IconSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .client import (
    InvalidAddressError,
    NodeError,
    normalize_name,
)
from .const import (
    CONF_ADDRESS,
    CONF_AMOUNT,
    CONF_COIN,
    CONF_DURATION,
    CONF_INCOMING_HOLD,
    CONF_KIND,
    CONF_MAX_QUANTITY,
    CONF_MINIMUM,
    CONF_NETWORK,
    CONF_NODE_URL,
    CONF_QR_NAME,
    CONF_RATE_AMOUNT,
    CONF_RATE_CURRENCY,
    CONF_SCAN_INTERVAL,
    CONF_TIME_PER_IOTA,
    CONF_TIME_UNIT,
    CONF_TIMER_MODE,
    CONF_TIMER_NAMES,
    CONF_UNLISTED,
    CURRENCY_EUR,
    CURRENCY_USD,
    DEFAULT_INCOMING_HOLD,
    DEFAULT_MINIMUM,
    DEFAULT_RATE_AMOUNT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TIME_PER_IOTA,
    DEFAULT_TIME_UNIT,
    DEFAULT_TIMER_MODE,
    DEFAULT_TIMER_NAMES,
    DOMAIN,
    DEFAULT_MAX_QUANTITY,
    EVENT_PAUSED,
    EVENT_UNLISTED,
    HIGHEST_QUANTITY,
    KIND_FIXED,
    KIND_TIMER,
    MAX_ITEM_DESCRIPTION_LENGTH,
    MAX_ITEM_NAME_LENGTH,
    MAX_QR_NAME_LENGTH,
    MIN_SCAN_INTERVAL,
    MODE_ADD,
    MODE_PARALLEL,
    SUBENTRY_ITEM,
    UNIT_MILLISECONDS,
    UNIT_MINUTES,
    UNIT_SECONDS,
    UNLISTED_NOTHING,
    UNLISTED_TIMER,
)
from .coordinator import Wallet2HomeConfigEntry
from .items import default_unlisted, exact, items_of
from .networks import IOTA, NETWORKS, Network, network_of
from .qr import can_draw


def _seconds(minimum: int, maximum: int) -> vol.All:
    return vol.All(
        NumberSelector(
            NumberSelectorConfig(
                min=minimum,
                max=maximum,
                step=1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement="s",
            )
        ),
        vol.Coerce(int),
    )


def _choice(key: str, options: list[str], mode: SelectSelectorMode) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(options=options, translation_key=key, mode=mode)
    )


USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NETWORK, default=IOTA.key): _choice(
            CONF_NETWORK, list(NETWORKS), SelectSelectorMode.LIST
        ),
        vol.Required(CONF_ADDRESS): TextSelector(),
        vol.Optional(CONF_NAME): TextSelector(),
    }
)


def _options_schema(network: Network, unlisted: str) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_UNLISTED, default=unlisted): _choice(
                CONF_UNLISTED,
                [UNLISTED_TIMER, UNLISTED_NOTHING],
                SelectSelectorMode.LIST,
            ),
            vol.Required(CONF_RATE_CURRENCY, default=network.key): _choice(
                CONF_RATE_CURRENCY,
                [network.key, CURRENCY_EUR, CURRENCY_USD],
                SelectSelectorMode.LIST,
            ),
            vol.Required(CONF_RATE_AMOUNT, default=DEFAULT_RATE_AMOUNT): NumberSelector(
                NumberSelectorConfig(
                    min=0.0001, max=1_000_000, step="any", mode=NumberSelectorMode.BOX
                )
            ),
            vol.Required(
                CONF_TIME_PER_IOTA, default=DEFAULT_TIME_PER_IOTA
            ): NumberSelector(
                NumberSelectorConfig(
                    min=0.001, max=86_400_000, step="any", mode=NumberSelectorMode.BOX
                )
            ),
            vol.Required(CONF_TIME_UNIT, default=DEFAULT_TIME_UNIT): _choice(
                CONF_TIME_UNIT,
                [UNIT_MILLISECONDS, UNIT_SECONDS, UNIT_MINUTES],
                SelectSelectorMode.DROPDOWN,
            ),
            vol.Required(CONF_MINIMUM, default=DEFAULT_MINIMUM): NumberSelector(
                NumberSelectorConfig(
                    min=0, max=1_000_000, step="any", mode=NumberSelectorMode.BOX
                )
            ),
            vol.Required(CONF_TIMER_MODE, default=DEFAULT_TIMER_MODE): _choice(
                CONF_TIMER_MODE, [MODE_ADD, MODE_PARALLEL], SelectSelectorMode.LIST
            ),
            vol.Required(CONF_TIMER_NAMES): section(
                vol.Schema(
                    {
                        vol.Required(key, default=name): TextSelector()
                        for key, name in DEFAULT_TIMER_NAMES.items()
                    }
                ),
                {"collapsed": True},
            ),
            vol.Optional(CONF_QR_NAME): TextSelector(),
            vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): _seconds(
                MIN_SCAN_INTERVAL, 3600
            ),
            vol.Required(CONF_INCOMING_HOLD, default=DEFAULT_INCOMING_HOLD): _seconds(
                10, 86400
            ),
            vol.Required(CONF_NODE_URL, default=network.node_url): TextSelector(
                TextSelectorConfig(type=TextSelectorType.URL)
            ),
        }
    )


def _item_schema(network: Network) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_NAME): TextSelector(),
            vol.Optional(CONF_DESCRIPTION): TextSelector(),
            vol.Optional(CONF_ICON): IconSelector(),
            vol.Required(CONF_AMOUNT): NumberSelector(
                NumberSelectorConfig(
                    min=0, max=1_000_000_000, step="any", mode=NumberSelectorMode.BOX
                )
            ),
            vol.Required(CONF_COIN, default=network.coin): SelectSelector(
                SelectSelectorConfig(
                    options=list(network.coins), mode=SelectSelectorMode.LIST
                )
            ),
            vol.Required(CONF_KIND, default=KIND_FIXED): _choice(
                CONF_KIND, [KIND_FIXED, KIND_TIMER], SelectSelectorMode.LIST
            ),
            vol.Optional(CONF_DURATION): DurationSelector(),
            vol.Required(
                CONF_MAX_QUANTITY, default=DEFAULT_MAX_QUANTITY
            ): NumberSelector(
                NumberSelectorConfig(
                    min=1, max=HIGHEST_QUANTITY, step=1, mode=NumberSelectorMode.BOX
                )
            ),
        }
    )


async def _can_read(
    hass: HomeAssistant, network: Network, url: str, address: str
) -> bool:
    client = network.client(async_get_clientsession(hass), url)
    try:
        await client.get_balances(address)
        await client.get_stakes(address)
    except NodeError:
        return False
    return True


def _find_other_network(value: str, network: Network) -> Network | None:
    """Return the network a full name like `name.sui` belongs to if not `network`."""
    for other in NETWORKS.values():
        if (
            other is not network
            and other.has_names
            and value.strip().lower().endswith(f".{other.key}")
        ):
            return other
    return None


def _normalize_address(value: str, network: Network) -> str:
    """Return the canonical form of an address of the network."""
    try:
        return network.normalize_address(value)
    except InvalidAddressError:
        for other in NETWORKS.values():
            try:
                other.normalize_address(value)
            except InvalidAddressError:
                continue
            raise InvalidAddressError("other_network") from None
        raise


def _is_http_url(value: str) -> bool:
    try:
        url = URL(value)
    except ValueError:
        return False
    return url.scheme in ("http", "https") and bool(url.host)


class Wallet2HomeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a wallet by network and address or name."""

    VERSION = 1

    _data: dict[str, Any]
    _wallet_name: str
    _title: str

    @staticmethod
    @callback
    def async_get_options_flow(entry: Wallet2HomeConfigEntry) -> Wallet2HomeOptionsFlow:
        """Return the options flow."""
        return Wallet2HomeOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: Wallet2HomeConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Return what can be added to a wallet."""
        return {SUBENTRY_ITEM: ItemFlow}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the network and the address or name."""
        errors: dict[str, str] = {}
        if user_input is not None:
            network = NETWORKS[user_input[CONF_NETWORK]]
            client = network.client(
                async_get_clientsession(self.hass), network.node_url
            )
            entered = user_input[CONF_ADDRESS]
            try:
                if _find_other_network(entered, network):
                    raise InvalidAddressError("other_network")
                wallet_name = (
                    normalize_name(entered, network.key) if network.has_names else None
                )
                if wallet_name:
                    address = await client.resolve_name(wallet_name)
                else:
                    address = _normalize_address(entered, network)
            except InvalidAddressError as err:
                errors[CONF_ADDRESS] = err.reason
            except NodeError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(network.wallet_id(address))
                self._abort_if_unique_id_configured()
                if await _can_read(self.hass, network, network.node_url, address):
                    title = user_input.get(CONF_NAME, "").strip()
                    data = {CONF_NETWORK: network.key, CONF_ADDRESS: address}
                    if wallet_name:
                        self._data = data
                        self._wallet_name = wallet_name
                        self._title = title or wallet_name
                        return await self.async_step_confirm()
                    return self.async_create_entry(
                        title=title or f"{network.name} {address[:6]}…{address[-4:]}",
                        data=data,
                    )
                errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the address behind the name.

        Only the address is stored: a name can expire and later belong to someone
        else, whose payments must not start timers here.
        """
        if user_input is not None:
            return self.async_create_entry(title=self._title, data=self._data)
        return self.async_show_form(
            step_id="confirm",
            description_placeholders={
                "wallet_name": self._wallet_name,
                "network": NETWORKS[self._data[CONF_NETWORK]].name,
                "address": self._data[CONF_ADDRESS],
            },
        )


class ItemFlow(ConfigSubentryFlow):
    """Add an item to the list of a wallet, or change it."""

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Add an item."""
        return await self._show_or_save("user", user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Change an item."""
        return await self._show_or_save("reconfigure", user_input)

    async def _show_or_save(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> SubentryFlowResult:
        entry = self._get_entry()
        network = network_of(entry.data)
        current = (
            None if self.source == SOURCE_USER else self._get_reconfigure_subentry()
        )
        errors: dict[str, str] = {}
        if user_input is not None:
            name = " ".join(user_input[CONF_NAME].split())
            description = " ".join(user_input.get(CONF_DESCRIPTION, "").split())
            amount = exact(user_input[CONF_AMOUNT])
            coin = network.coins[user_input[CONF_COIN]]
            unique_id = f"{coin.symbol}_{amount.normalize():f}"
            duration = user_input.get(CONF_DURATION) or {}
            if not name or name.casefold() in (EVENT_UNLISTED, EVENT_PAUSED):
                errors[CONF_NAME] = "invalid_item_name"
            elif len(name) > MAX_ITEM_NAME_LENGTH:
                errors[CONF_NAME] = "item_name_too_long"
            elif len(description) > MAX_ITEM_DESCRIPTION_LENGTH:
                errors[CONF_DESCRIPTION] = "description_too_long"
            elif not await self.hass.async_add_executor_job(can_draw, description):
                errors[CONF_DESCRIPTION] = "invalid_description"
            elif amount <= 0 or amount != round(amount, coin.decimals):
                errors[CONF_AMOUNT] = "invalid_amount"
            elif any(
                subentry.unique_id == unique_id and subentry is not current
                for subentry in entry.subentries.values()
            ):
                errors[CONF_AMOUNT] = "already_listed"
            elif user_input[CONF_KIND] == KIND_TIMER and not timedelta(**duration):
                errors[CONF_DURATION] = "duration_missing"
            else:
                data = {
                    **user_input,
                    CONF_NAME: name,
                    CONF_DESCRIPTION: description,
                    CONF_MAX_QUANTITY: int(user_input[CONF_MAX_QUANTITY]),
                }
                title = f"{name}: {amount.normalize():f} {coin.symbol}"
                # The wallet is loaded again by its update listener.
                if current is None:
                    return self.async_create_entry(
                        title=title, data=data, unique_id=unique_id
                    )
                return self.async_update_and_abort(
                    entry, current, title=title, data=data, unique_id=unique_id
                )
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                _item_schema(network), user_input or (current and current.data)
            ),
            errors=errors,
        )


class Wallet2HomeOptionsFlow(OptionsFlow):
    """Change timers, polling and node."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options."""
        errors: dict[str, str] = {}
        network = network_of(self.config_entry.data)
        if user_input is not None:
            qr_name = " ".join(user_input.get(CONF_QR_NAME, "").split())
            url = user_input[CONF_NODE_URL].strip()
            names = {k: v.strip() for k, v in user_input[CONF_TIMER_NAMES].items()}
            if not all(names.values()) or len(
                {name.casefold() for name in names.values()}
            ) < len(names):
                errors["base"] = "invalid_timer_names"
            elif not _is_http_url(url):
                errors[CONF_NODE_URL] = "invalid_url"
            elif len(qr_name) > MAX_QR_NAME_LENGTH:
                errors[CONF_QR_NAME] = "qr_name_too_long"
            elif not await self.hass.async_add_executor_job(can_draw, qr_name):
                errors[CONF_QR_NAME] = "invalid_qr_name"
            elif await _can_read(
                self.hass, network, url, self.config_entry.data[CONF_ADDRESS]
            ):
                return self.async_create_entry(
                    data={
                        **user_input,
                        CONF_TIMER_NAMES: names,
                        CONF_NODE_URL: url,
                        CONF_QR_NAME: qr_name,
                    }
                )
            else:
                errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                _options_schema(network, default_unlisted(items_of(self.config_entry))),
                user_input or self.config_entry.options,
            ),
            errors=errors,
        )
