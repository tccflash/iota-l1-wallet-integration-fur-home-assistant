"""Config flow for the IOTAppuHASS integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from yarl import URL

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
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
    normalize_address,
    normalize_name,
)
from .const import (
    CONF_ADDRESS,
    CONF_INCOMING_HOLD,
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
    MAX_QR_NAME_LENGTH,
    MIN_SCAN_INTERVAL,
    MODE_ADD,
    MODE_PARALLEL,
    UNIT_MILLISECONDS,
    UNIT_MINUTES,
    UNIT_SECONDS,
)
from .coordinator import IotappuhassConfigEntry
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


def _options_schema(network: Network) -> vol.Schema:
    return vol.Schema(
        {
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


async def _can_read(
    hass: HomeAssistant, network: Network, url: str, address: str
) -> bool:
    client = network.client(async_get_clientsession(hass), url)
    try:
        await client.get_balance(address)
    except NodeError:
        return False
    return True


def _find_other_network(value: str, network: Network) -> Network | None:
    """Return the network a full name like `name.sui` belongs to if not `network`."""
    for other in NETWORKS.values():
        if other is not network and value.strip().lower().endswith(f".{other.key}"):
            return other
    return None


def _is_http_url(value: str) -> bool:
    try:
        url = URL(value)
    except ValueError:
        return False
    return url.scheme in ("http", "https") and bool(url.host)


class IotappuhassConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a wallet by network and address or name."""

    VERSION = 1

    _data: dict[str, Any]
    _wallet_name: str
    _title: str

    @staticmethod
    @callback
    def async_get_options_flow(entry: IotappuhassConfigEntry) -> IotappuhassOptionsFlow:
        """Return the options flow."""
        return IotappuhassOptionsFlow()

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
                if wallet_name := normalize_name(entered, network.key):
                    address = await client.resolve_name(wallet_name)
                else:
                    address = normalize_address(entered)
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
                    prefix = "IOTAppuHASS" if network is IOTA else network.name
                    return self.async_create_entry(
                        title=title or f"{prefix} {address[:6]}…{address[-4:]}",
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


class IotappuhassOptionsFlow(OptionsFlowWithReload):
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
                _options_schema(network), user_input or self.config_entry.options
            ),
            errors=errors,
        )
