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

from .api import (
    InvalidAddressError,
    IotaApiError,
    IotaClient,
    normalize_address,
    normalize_name,
)
from .const import (
    CONF_ADDRESS,
    CONF_INCOMING_HOLD,
    CONF_MINIMUM,
    CONF_NODE_URL,
    CONF_RATE_AMOUNT,
    CONF_RATE_CURRENCY,
    CONF_SCAN_INTERVAL,
    CONF_TIME_PER_IOTA,
    CONF_TIME_UNIT,
    CONF_TIMER_MODE,
    CONF_TIMER_NAMES,
    CURRENCY_EUR,
    CURRENCY_IOTA,
    CURRENCY_USD,
    DEFAULT_INCOMING_HOLD,
    DEFAULT_MINIMUM,
    DEFAULT_NODE_URL,
    DEFAULT_RATE_AMOUNT,
    DEFAULT_RATE_CURRENCY,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TIME_PER_IOTA,
    DEFAULT_TIME_UNIT,
    DEFAULT_TIMER_MODE,
    DEFAULT_TIMER_NAMES,
    DOMAIN,
    MIN_SCAN_INTERVAL,
    MODE_ADD,
    MODE_PARALLEL,
    UNIT_MILLISECONDS,
    UNIT_MINUTES,
    UNIT_SECONDS,
)
from .coordinator import IotappuhassConfigEntry

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ADDRESS): TextSelector(),
        vol.Optional(CONF_NAME): TextSelector(),
    }
)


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


OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_RATE_CURRENCY, default=DEFAULT_RATE_CURRENCY): _choice(
            CONF_RATE_CURRENCY,
            [CURRENCY_IOTA, CURRENCY_EUR, CURRENCY_USD],
            SelectSelectorMode.LIST,
        ),
        vol.Required(CONF_RATE_AMOUNT, default=DEFAULT_RATE_AMOUNT): NumberSelector(
            NumberSelectorConfig(
                min=0.0001, max=1_000_000, step="any", mode=NumberSelectorMode.BOX
            )
        ),
        vol.Required(CONF_TIME_PER_IOTA, default=DEFAULT_TIME_PER_IOTA): NumberSelector(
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
        vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): _seconds(
            MIN_SCAN_INTERVAL, 3600
        ),
        vol.Required(CONF_INCOMING_HOLD, default=DEFAULT_INCOMING_HOLD): _seconds(
            10, 86400
        ),
        vol.Required(CONF_NODE_URL, default=DEFAULT_NODE_URL): TextSelector(
            TextSelectorConfig(type=TextSelectorType.URL)
        ),
    }
)


async def _can_read(hass: HomeAssistant, url: str, address: str) -> bool:
    try:
        await IotaClient(async_get_clientsession(hass), url).get_balance(address)
    except IotaApiError:
        return False
    return True


def _is_http_url(value: str) -> bool:
    try:
        url = URL(value)
    except ValueError:
        return False
    return url.scheme in ("http", "https") and bool(url.host)


class IotappuhassConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add a wallet by address or IOTA name."""

    VERSION = 1

    _address: str
    _iota_name: str
    _title: str

    @staticmethod
    @callback
    def async_get_options_flow(entry: IotappuhassConfigEntry) -> IotappuhassOptionsFlow:
        """Return the options flow."""
        return IotappuhassOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the address or IOTA name."""
        errors: dict[str, str] = {}
        if user_input is not None:
            client = IotaClient(async_get_clientsession(self.hass), DEFAULT_NODE_URL)
            try:
                if iota_name := normalize_name(user_input[CONF_ADDRESS]):
                    address = await client.resolve_name(iota_name)
                else:
                    address = normalize_address(user_input[CONF_ADDRESS])
            except InvalidAddressError as err:
                errors[CONF_ADDRESS] = err.reason
            except IotaApiError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(address)
                self._abort_if_unique_id_configured()
                if await _can_read(self.hass, DEFAULT_NODE_URL, address):
                    name = user_input.get(CONF_NAME, "").strip()
                    if iota_name:
                        self._address = address
                        self._iota_name = iota_name
                        self._title = name or iota_name
                        return await self.async_step_confirm()
                    return self.async_create_entry(
                        title=name or f"IOTAppuHASS {address[:6]}…{address[-4:]}",
                        data={CONF_ADDRESS: address},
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
            return self.async_create_entry(
                title=self._title, data={CONF_ADDRESS: self._address}
            )
        return self.async_show_form(
            step_id="confirm",
            description_placeholders={
                "iota_name": self._iota_name,
                "address": self._address,
            },
        )


class IotappuhassOptionsFlow(OptionsFlowWithReload):
    """Change timers, polling and node."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options."""
        errors: dict[str, str] = {}
        if user_input is not None:
            url = user_input[CONF_NODE_URL].strip()
            names = {k: v.strip() for k, v in user_input[CONF_TIMER_NAMES].items()}
            if not all(names.values()) or len(
                {name.casefold() for name in names.values()}
            ) < len(names):
                errors["base"] = "invalid_timer_names"
            elif not _is_http_url(url):
                errors[CONF_NODE_URL] = "invalid_url"
            elif await _can_read(self.hass, url, self.config_entry.data[CONF_ADDRESS]):
                return self.async_create_entry(
                    data={**user_input, CONF_TIMER_NAMES: names, CONF_NODE_URL: url}
                )
            else:
                errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, user_input or self.config_entry.options
            ),
            errors=errors,
        )
