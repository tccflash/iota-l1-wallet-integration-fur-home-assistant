"""Config flow for the Wallet2Home integration."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from types import MappingProxyType
from typing import Any

import voluptuous as vol
from yarl import URL

from homeassistant.config_entries import (
    SOURCE_USER,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentry,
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
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.util.ulid import ulid_now

from .client import (
    InvalidAddressError,
    NodeError,
    normalize_name,
)
from .const import (
    CONF_ADDRESS,
    CONF_AMOUNT,
    CONF_COIN,
    CONF_CURRENCY,
    CONF_DURATION,
    CONF_GROUP,
    CONF_INCOMING_HOLD,
    CONF_KIND,
    CONF_MAX_QUANTITY,
    CONF_MINIMUM,
    CONF_NETWORK,
    CONF_NODE_URL,
    CONF_PRICE_VALIDITY,
    CONF_QR_NAME,
    CONF_RATE_AMOUNT,
    CONF_RATE_CURRENCY,
    CONF_SCAN_INTERVAL,
    CONF_TIME_PER_IOTA,
    CONF_TIME_UNIT,
    CONF_TIMER_MODE,
    CONF_TIMER_NAMES,
    CONF_TOLERANCE,
    CONF_UNLISTED,
    CONF_WALLETS,
    CURRENCY_COIN,
    CURRENCY_EUR,
    CURRENCY_USD,
    DEFAULT_INCOMING_HOLD,
    DEFAULT_MINIMUM,
    DEFAULT_PRICE_VALIDITY,
    DEFAULT_RATE_AMOUNT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TIME_PER_IOTA,
    DEFAULT_TIME_UNIT,
    DEFAULT_TIMER_MODE,
    DEFAULT_TIMER_NAMES,
    DEFAULT_TOLERANCE,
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
    NEW_WALLET_OPTIONS,
    PAY_BOTH,
    SUBENTRY_ITEM,
    UNIT_MILLISECONDS,
    UNIT_MINUTES,
    UNIT_SECONDS,
    UNLISTED_NOTHING,
    UNLISTED_TIMER,
)
from .coordinator import Wallet2HomeConfigEntry
from .items import (
    SYMBOLS,
    Item,
    Offer,
    are_similar,
    coins_of,
    default_unlisted,
    exact,
    items_of,
    offers_of,
    tolerance_of,
)
from .networks import IOTA, NETWORKS, Network, network_of
from .price import PriceCoordinator, price_coordinator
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
            vol.Required(CONF_TOLERANCE, default=DEFAULT_TOLERANCE): NumberSelector(
                NumberSelectorConfig(
                    min=0,
                    max=10,
                    step=0.1,
                    mode=NumberSelectorMode.BOX,
                    unit_of_measurement="%",
                )
            ),
            vol.Required(
                CONF_PRICE_VALIDITY, default=DEFAULT_PRICE_VALIDITY
            ): NumberSelector(
                NumberSelectorConfig(
                    min=10,
                    max=120,
                    step=1,
                    mode=NumberSelectorMode.BOX,
                    unit_of_measurement="min",
                )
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


def _item_schema(network: Network, others: list[ConfigEntry]) -> vol.Schema:
    coins = list(network.coins)
    if network.token or any(network_of(other.data).token for other in others):
        coins.append(PAY_BOTH)
    wallets = [
        SelectOptionDict(
            value=other.entry_id,
            label=f"{other.title} ({network_of(other.data).name})",
        )
        for other in others
    ]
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
            vol.Required(CONF_CURRENCY, default=CURRENCY_COIN): _choice(
                CONF_CURRENCY,
                [CURRENCY_COIN, CURRENCY_EUR, CURRENCY_USD],
                SelectSelectorMode.LIST,
            ),
            vol.Required(CONF_COIN, default=network.coin): _choice(
                CONF_COIN, coins, SelectSelectorMode.LIST
            ),
            **(
                {
                    vol.Optional(CONF_WALLETS): SelectSelector(
                        SelectSelectorConfig(
                            options=wallets, multiple=True, mode=SelectSelectorMode.LIST
                        )
                    )
                }
                if wallets
                else {}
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
                        options=NEW_WALLET_OPTIONS,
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
                title=self._title, data=self._data, options=NEW_WALLET_OPTIONS
            )
        return self.async_show_form(
            step_id="confirm",
            description_placeholders={
                "wallet_name": self._wallet_name,
                "network": NETWORKS[self._data[CONF_NETWORK]].name,
                "address": self._data[CONF_ADDRESS],
            },
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class _Change:
    """An item that is added to a wallet, or changed there."""

    entry: ConfigEntry
    current: ConfigSubentry | None
    data: dict[str, Any]
    title: str
    unique_id: str


class ItemFlow(ConfigSubentryFlow):
    """Add an item to the list of a wallet, or change it."""

    _changes: list[_Change]
    _similar: str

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
        others = {
            other.entry_id: other
            for other in self.hass.config_entries.async_entries(
                DOMAIN, include_ignore=False, include_disabled=False
            )
            if other is not entry
        }
        linked = _find_linked(others, current)
        errors: dict[str, str] = {}
        wallet = ""
        if user_input is not None:
            name = " ".join(user_input[CONF_NAME].split())
            description = " ".join(user_input.get(CONF_DESCRIPTION, "").split())
            amount = exact(user_input[CONF_AMOUNT])
            currency = user_input[CONF_CURRENCY]
            coin = user_input[CONF_COIN]
            # What the amount is rounded to at most.
            decimals = (
                2
                if currency != CURRENCY_COIN
                else network.coins[coin].decimals
                if coin in network.coins
                else 0
            )
            duration = user_input.get(CONF_DURATION) or {}
            if not name or name.casefold() in (EVENT_UNLISTED, EVENT_PAUSED):
                errors[CONF_NAME] = "invalid_item_name"
            elif len(name) > MAX_ITEM_NAME_LENGTH:
                errors[CONF_NAME] = "item_name_too_long"
            elif len(description) > MAX_ITEM_DESCRIPTION_LENGTH:
                errors[CONF_DESCRIPTION] = "description_too_long"
            elif not await self.hass.async_add_executor_job(can_draw, description):
                errors[CONF_DESCRIPTION] = "invalid_description"
            elif coin == PAY_BOTH and currency == CURRENCY_COIN:
                errors[CONF_COIN] = "both_needs_currency"
            elif amount <= 0 or amount != round(amount, decimals):
                errors[CONF_AMOUNT] = "invalid_amount"
            elif user_input[CONF_KIND] == KIND_TIMER and not timedelta(**duration):
                errors[CONF_DURATION] = "duration_missing"
            else:
                chosen = [others[i] for i in user_input.get(CONF_WALLETS, ())]
                data = {
                    **user_input,
                    CONF_NAME: name,
                    CONF_DESCRIPTION: description,
                    CONF_MAX_QUANTITY: int(user_input[CONF_MAX_QUANTITY]),
                }
                data.pop(CONF_WALLETS, None)
                if chosen:
                    # A new one each time: a wallet that is no longer chosen keeps its
                    # item, which then goes its own way.
                    data[CONF_GROUP] = ulid_now()
                try:
                    self._changes = [
                        _plan(entry, current, network, data),
                        *(
                            _plan(other, linked.get(other.entry_id), network, data)
                            for other in chosen
                        ),
                    ]
                except _NotPossible as err:
                    wallet = err.entry.title
                    if err.entry is entry:
                        errors[CONF_AMOUNT] = err.reason
                    else:
                        errors[CONF_WALLETS] = f"wallet_{err.reason}"
                else:
                    prices = price_coordinator(self.hass)
                    similar = [
                        text
                        for change in self._changes
                        for text in _find_similar(prices, change)
                    ]
                    if similar:
                        self._similar = "\n".join(f"- {text}" for text in similar)
                        return await self.async_step_similar()
                    return self._save()
        suggested = user_input or (
            current and {**current.data, CONF_WALLETS: list(linked)}
        )
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                _item_schema(network, list(others.values())), suggested
            ),
            errors=errors,
            description_placeholders={"wallet": wallet},
        )

    async def async_step_similar(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Warn that payments for two items can hardly be told apart."""
        if user_input is not None:
            return self._save()
        return self.async_show_form(
            step_id="similar",
            description_placeholders={
                "item": self._changes[0].title,
                "similar": self._similar,
            },
        )

    def _save(self) -> SubentryFlowResult:
        """Save the item in all wallets, which their update listeners load again."""
        own, *others = self._changes
        for change in others:
            if change.current:
                self.hass.config_entries.async_update_subentry(
                    change.entry,
                    change.current,
                    data=change.data,
                    title=change.title,
                    unique_id=change.unique_id,
                )
            else:
                self.hass.config_entries.async_add_subentry(
                    change.entry,
                    ConfigSubentry(
                        data=MappingProxyType(change.data),
                        subentry_type=SUBENTRY_ITEM,
                        title=change.title,
                        unique_id=change.unique_id,
                    ),
                )
        if own.current is None:
            return self.async_create_entry(
                title=own.title, data=own.data, unique_id=own.unique_id
            )
        return self.async_update_and_abort(
            own.entry,
            own.current,
            title=own.title,
            data=own.data,
            unique_id=own.unique_id,
        )


class _NotPossible(Exception):
    """A wallet cannot have the item."""

    def __init__(self, entry: ConfigEntry, reason: str) -> None:
        """Initialize the error."""
        super().__init__(reason)
        self.entry = entry
        self.reason = reason


def _items(entry: ConfigEntry) -> list[ConfigSubentry]:
    return [s for s in entry.subentries.values() if s.subentry_type == SUBENTRY_ITEM]


def _find_linked(
    others: Mapping[str, ConfigEntry], current: ConfigSubentry | None
) -> dict[str, ConfigSubentry]:
    """Return the same item in other wallets, by wallet."""
    if current is None or not (group := current.data.get(CONF_GROUP)):
        return {}
    return {
        entry_id: subentry
        for entry_id, other in others.items()
        for subentry in _items(other)
        if subentry.data.get(CONF_GROUP) == group
    }


def _plan(
    entry: ConfigEntry,
    current: ConfigSubentry | None,
    source: Network,
    data: dict[str, Any],
) -> _Change:
    """Return the item as this wallet gets it. It was entered for another network."""
    network, coin = network_of(entry.data), data[CONF_COIN]
    if data[CONF_CURRENCY] != CURRENCY_COIN and coin != PAY_BOTH:
        # The coin of the network or its stablecoin, whatever they are called here.
        target = network.native if coin == source.coin else network.token
        coin = target and target.symbol
    if coin != PAY_BOTH and coin not in network.coins:
        raise _NotPossible(entry, "without_coin")
    data = {**data, CONF_COIN: coin}
    item = Item.from_data(data)
    coins = set(coins_of(item, network))
    for subentry in _items(entry):
        if subentry is current:
            continue
        other = Item.from_data(subentry.data)
        if (other.currency, other.amount) == (
            item.currency,
            item.amount,
        ) and not coins.isdisjoint(coins_of(other, network)):
            raise _NotPossible(entry, "already_listed")
    amount = f"{item.amount.normalize():f}"
    return _Change(
        entry=entry,
        current=current,
        data=data,
        title=f"{item.name}: {amount} {SYMBOLS[item.currency] if item.currency else coin}",
        unique_id=f"{coin}_{amount}" + (f"_{item.currency}" if item.currency else ""),
    )


def _find_similar(prices: PriceCoordinator, change: _Change) -> list[str]:
    """Return the items of the wallet that cost almost the same at the moment."""
    network = network_of(change.entry.data)

    def offers(data: Mapping[str, Any]) -> list[Offer]:
        return offers_of(
            [Item.from_data(data)],
            network,
            lambda coin: filter(None, [prices.rate(coin.price_id)]),
        )

    tolerance = tolerance_of(change.entry)
    return [
        f"{change.entry.title}: {subentry.title}"
        for subentry in _items(change.entry)
        if subentry is not change.current
        and any(
            are_similar(one, other, tolerance)
            for one in offers(change.data)
            for other in offers(subentry.data)
        )
    ]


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
