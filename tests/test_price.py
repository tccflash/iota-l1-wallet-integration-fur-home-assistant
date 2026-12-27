"""Price sensors, wallet value and timers paid in euro or dollar."""

from datetime import timedelta

from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.iotappuhass.const import DOMAIN

from .conftest import OTHER
from .test_init import BALANCE, poll, setup
from .test_timers import options, pay, running, timer

EUR = "sensor.wallet_iota_price_in_euro"
USD = "sensor.wallet_iota_price_in_dollar"
CHANGE = "sensor.wallet_iota_price_change_24_h"
VALUE_EUR = "sensor.wallet_value_in_euro"
VALUE_USD = "sensor.wallet_value_in_dollar"

# 0.10 € buys 10 minutes. At 0.02 € per IOTA that is 5 IOTA.
EURO_RATE = {
    "rate_amount": 0.1,
    "rate_currency": "eur",
    "time_per_iota": 10,
    "time_unit": "min",
}


def value(hass, entity_id):
    return float(hass.states.get(entity_id).state)


async def test_sensors(hass, node, entry, price):
    node.balance = "100000000000"
    node.stakes = [{"stakes": [{"principal": "50000000000", "status": "Active"}]}]
    await setup(hass, entry)
    assert value(hass, EUR) == 0.02
    assert value(hass, USD) == 0.025
    assert value(hass, CHANGE) == -1.45
    assert value(hass, VALUE_EUR) == 3
    assert value(hass, VALUE_USD) == 3.75
    state = hass.states.get(VALUE_EUR)
    assert state.attributes["unit_of_measurement"] == "EUR"
    assert state.attributes["attribution"] == "Data provided by CoinGecko"


async def test_price_changes_are_followed(hass, node, entry, price, freezer):
    await setup(hass, entry)
    price.eur = 0.04
    await poll(hass, freezer, 301)
    assert value(hass, EUR) == 0.04


async def test_one_request_for_all_wallets(hass, node, entry, price, freezer):
    second = MockConfigEntry(
        domain=DOMAIN, title="Second", unique_id=OTHER, data={"address": OTHER}
    )
    second.add_to_hass(hass)
    # Sets up both entries.
    await setup(hass, entry)
    assert value(hass, "sensor.second_iota_price_in_euro") == 0.02
    assert price.requests == 1
    await poll(hass, freezer, 301)
    assert price.requests == 2
    # Nobody needs the price any more.
    for wallet in (entry, second):
        assert await hass.config_entries.async_unload(wallet.entry_id)
    await poll(hass, freezer, 301)
    assert price.requests == 2


async def test_wallet_works_without_price(hass, node, entry, price, freezer):
    price.status = 429
    await setup(hass, entry)
    assert hass.states.get(EUR).state == "unavailable"
    assert hass.states.get(VALUE_EUR).state == "unavailable"
    assert hass.states.get(BALANCE).state == "1234.567890123"
    pay(node, "P1", 100)
    await poll(hass, freezer)
    assert timer(hass).attributes["duration"] == 100
    price.status = 200
    await poll(hass, freezer, 301)
    assert value(hass, EUR) == 0.02


@pytest.mark.parametrize(
    "body",
    [
        [],
        {"status": "busy"},
        {"iota": {}},
        {"iota": {"eur": 0, "usd": 0, "last_updated_at": 1}},
        {"iota": {"eur": None, "usd": 1, "last_updated_at": 1}},
        {"iota": {"eur": "x", "usd": 1, "last_updated_at": 1}},
    ],
)
async def test_unusable_answers(hass, node, entry, price, body, caplog):
    price.body = body or [1]
    await setup(hass, entry)
    assert hass.states.get(EUR).state == "unavailable"
    assert "Unexpected error" not in caplog.text


async def test_price_stays_while_node_is_down(hass, node, entry, freezer):
    await setup(hass, entry)
    node.failing = {"iotax_getBalance"}
    await poll(hass, freezer)
    assert value(hass, EUR) == 0.02
    assert hass.states.get(VALUE_EUR).state == "unavailable"


async def test_everything_offline_makes_price_unavailable(
    hass, node, entry, price, freezer
):
    """Also without any successful update in between."""
    await setup(hass, entry)
    price.status = 500
    node.failing = {"iotax_getBalance"}
    await poll(hass, freezer, 301)
    assert value(hass, EUR) == 0.02
    await poll(hass, freezer, 5 * 3600)
    assert value(hass, EUR) == 0.02
    await poll(hass, freezer, 3600)
    assert hass.states.get(EUR).state == "unavailable"


@pytest.mark.parametrize(
    ("rate", "seconds"),
    [
        (EURO_RATE, 600),
        (EURO_RATE | {"rate_currency": "usd"}, 750),
        (EURO_RATE | {"rate_currency": "iota", "rate_amount": 5}, 600),
        ({"rate_currency": "eur", "time_per_iota": 500, "time_unit": "ms"}, 0.05),
    ],
)
async def test_rate(hass, node, entry, freezer, rate, seconds):
    options(hass, entry, **rate)
    await setup(hass, entry)
    pay(node, "P1", 5)
    freezer.tick(timedelta(seconds=61))
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert timer(hass).attributes["duration"] == pytest.approx(seconds)
    assert timer(hass).attributes["amount"] == 5


async def test_higher_price_buys_more_time(hass, node, entry, price, freezer):
    options(hass, entry, **EURO_RATE)
    await setup(hass, entry)
    price.eur = 0.04
    await poll(hass, freezer, 301)
    pay(node, "P1", 5)
    await poll(hass, freezer)
    assert timer(hass).attributes["duration"] == 1200


async def test_payment_waits_for_price(hass, node, entry, price, freezer, caplog):
    options(hass, entry, **EURO_RATE, scan_interval=3600)
    price.status = 500
    await setup(hass, entry)
    pay(node, "P1", 5)
    await poll(hass, freezer, 3601)
    assert running(hass) == []
    assert "IOTA price is unknown" in caplog.text
    # Survives a restart, and later payments join.
    assert await hass.config_entries.async_unload(entry.entry_id)
    pay(node, "P2", 5)
    await setup(hass, entry)
    assert running(hass) == []
    # Starts when the price is back, long before the next poll of the wallet.
    price.status = 200
    await poll(hass, freezer, 301)
    await poll(hass, freezer, 11)
    assert timer(hass).attributes["amount"] == 10
    assert timer(hass).attributes["duration"] == 1200
    # And counts only once.
    before = timer(hass).attributes
    assert await hass.config_entries.async_reload(entry.entry_id)
    await poll(hass, freezer, 301)
    assert timer(hass).attributes == before


async def test_old_price_is_not_used_for_timers(hass, node, entry, price, freezer):
    options(hass, entry, **EURO_RATE)
    price.age = 7 * 3600
    await setup(hass, entry)
    pay(node, "P1", 5)
    await poll(hass, freezer)
    assert running(hass) == []


async def test_price_is_polled_for_timers_with_disabled_sensors(
    hass, node, entry, price, freezer
):
    options(hass, entry, **EURO_RATE)
    entry_pref = entry.options
    await setup(hass, entry)
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    for entity_id in (EUR, USD, CHANGE, VALUE_EUR, VALUE_USD):
        registry.async_update_entity(
            entity_id, disabled_by=er.RegistryEntryDisabler.USER
        )
    assert await hass.config_entries.async_reload(entry.entry_id)
    before = price.requests
    await poll(hass, freezer, 301)
    assert price.requests == before + 1
    # Without need for it nothing is sent.
    hass.config_entries.async_update_entry(
        entry, options={**entry_pref, "rate_currency": "iota"}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    before = price.requests
    await poll(hass, freezer, 301)
    assert price.requests == before


async def test_storage_of_previous_version(hass, node, entry, hass_storage):
    """Version 0.2 stored no waiting payments and has no rate options."""
    options(hass, entry, time_per_iota=600, time_unit="s", timer_mode="add")
    ends = dt_util.utcnow() + timedelta(seconds=500)
    empty = {"last": None, "newest": None, "baseline": None, "handled": {}}
    hass_storage[f"{DOMAIN}.{entry.entry_id}"] = {
        "version": 1,
        "minor_version": 1,
        "key": f"{DOMAIN}.{entry.entry_id}",
        "data": {
            "progress": {"outgoing": empty, "incoming": empty},
            "timers": [
                {"ends": ends.isoformat(), "duration": 780.0, "amount": "1.3"},
                *[None] * 9,
            ],
        },
    }
    await setup(hass, entry)
    assert timer(hass).attributes["duration"] == 780
    pay(node, "P1", 1)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert timer(hass).attributes["duration"] == 1380
