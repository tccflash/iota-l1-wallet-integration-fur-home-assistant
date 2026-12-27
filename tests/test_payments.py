"""Payment event, minimum amount and income."""

from datetime import timedelta

from homeassistant.core import CoreState
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_fire_time_changed,
)

from .conftest import OTHER
from .test_init import poll, setup
from .test_price import EURO_RATE
from .test_timers import options, pay, running, timer

EVENT = "event.wallet_payment"


def income(hass, period, currency):
    return float(hass.states.get(f"sensor.wallet_income_{period}_in_{currency}").state)


async def listen(hass):
    """Automation as shown in the README."""
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "triggers": {
                    "trigger": "event.received",
                    "target": {"entity_id": EVENT},
                    "options": {"event_type": ["payment"]},
                },
                "actions": {
                    "event": "seen",
                    "event_data": {
                        "amount": "{{ trigger.to_state.attributes.amount }}",
                        "eur": "{{ trigger.to_state.attributes.value_eur }}",
                    },
                },
                "mode": "queued",
            }
        },
    )
    await hass.async_block_till_done()
    return async_capture_events(hass, "seen")


async def test_event(hass, node, entry, freezer):
    pay(node, "OLD", 7, ago=60)
    await setup(hass, entry)
    assert hass.states.get(EVENT).state == "unknown"
    pay(node, "P1", 5)
    await poll(hass, freezer)
    attributes = hass.states.get(EVENT).attributes
    assert attributes["event_type"] == "payment"
    assert attributes["amount"] == 5
    assert attributes["value_eur"] == 0.1
    assert attributes["value_usd"] == 0.125
    assert attributes["sender"] == OTHER
    assert attributes["digest"] == "P1"
    assert attributes["below_minimum"] is False


async def test_automation_sees_each_payment_once(hass, node, entry, freezer):
    """Equal amounts, several in one poll, failed polls and a reload."""
    seen = await listen(hass)
    await setup(hass, entry)
    pay(node, "P1", 5, ago=9)
    pay(node, "P2", 5, ago=8)
    pay(node, "P3", 5, ago=7)
    await poll(hass, freezer)
    assert [e.data["amount"] for e in seen] == [5, 5, 5]
    node.failing = {"iotax_getBalance"}
    await poll(hass, freezer)
    await poll(hass, freezer)
    node.failing = set()
    await poll(hass, freezer)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await poll(hass, freezer)
    assert len(seen) == 3
    pay(node, "P4", 5)
    await poll(hass, freezer)
    assert len(seen) == 4


async def test_payment_while_down_reaches_automation(hass, node, entry, freezer):
    await setup(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    pay(node, "P1", 5)
    # Home Assistant starts: the wallet is ready before the automations are.
    hass.set_state(CoreState.not_running)
    await setup(hass, entry)
    seen = await listen(hass)
    assert seen == []
    await hass.async_start()
    await hass.async_block_till_done()
    assert len(seen) == 1
    await poll(hass, freezer)
    assert len(seen) == 1


async def test_event_without_price(hass, node, entry, price, freezer):
    options(hass, entry, **EURO_RATE, minimum_amount=0.05)
    price.status = 500
    await setup(hass, entry)
    pay(node, "P1", 5)
    await poll(hass, freezer)
    attributes = hass.states.get(EVENT).attributes
    assert attributes["amount"] == 5
    assert attributes["value_eur"] is None
    assert attributes["below_minimum"] is None


@pytest.mark.parametrize(
    ("rate", "minimum", "amount", "starts"),
    [
        ({}, 0, 0.001, True),
        ({}, 2, 1.999, False),
        ({}, 2, 2, True),
        (EURO_RATE, 0, 0.001, True),
        (EURO_RATE, 0.1, 4.9, False),
        (EURO_RATE, 0.1, 5, True),
        (EURO_RATE | {"rate_currency": "usd"}, 0.1, 3.9, False),
        (EURO_RATE | {"rate_currency": "usd"}, 0.1, 4, True),
    ],
)
async def test_minimum(hass, node, entry, freezer, rate, minimum, amount, starts):
    options(hass, entry, **rate, minimum_amount=minimum)
    await setup(hass, entry)
    events = async_capture_events(hass, "state_changed")
    pay(node, "P1", amount)
    freezer.tick(timedelta(seconds=61))
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert bool([e for e in events if "timer_1" in e.data["entity_id"]]) is starts
    assert hass.states.get(EVENT).attributes["below_minimum"] is not starts
    # Everything received is income.
    assert income(hass, "today", "iota") == amount


async def test_small_payment_does_not_extend(hass, node, entry, freezer):
    options(hass, entry, time_per_iota=100, minimum_amount=2)
    await setup(hass, entry)
    pay(node, "P1", 5)
    await poll(hass, freezer)
    pay(node, "P2", 1)
    await poll(hass, freezer)
    assert timer(hass).attributes["duration"] == 500


async def test_income_uses_price_of_each_payment(hass, node, entry, price, freezer):
    freezer.move_to("2026-12-10 12:00:00+00:00")
    pay(node, "OLD", 100, ago=60)
    await setup(hass, entry)
    assert income(hass, "today", "iota") == 0
    pay(node, "P1", 10)  # at 0.02 €
    await poll(hass, freezer)
    price.eur = 0.05
    await poll(hass, freezer, 301)
    assert income(hass, "today", "euro") == 0.2
    pay(node, "P2", 10)
    await poll(hass, freezer)
    for period in ("today", "this_month", "this_year"):
        assert income(hass, period, "iota") == 20
        assert income(hass, period, "euro") == pytest.approx(0.7)
        assert income(hass, period, "dollar") == pytest.approx(0.5)
    before = hass.states.get("sensor.wallet_income_today_in_euro")
    assert before.attributes["last_reset"] == "2026-12-10T00:00:00+00:00"
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.wallet_income_today_in_euro").state == before.state


async def test_income_periods_end_in_local_time(hass, node, entry, freezer):
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-12-30 12:00:00+00:00")
    await setup(hass, entry)
    pay(node, "P1", 10)
    await poll(hass, freezer)
    node.failing = {"iotax_getBalance"}  # also without a new update

    async def at(when):
        freezer.move_to(when)
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done(wait_background_tasks=True)
        return [
            income(hass, period, "iota")
            for period in ("today", "this_month", "this_year")
        ]

    assert await at("2026-12-30 22:59:59+00:00") == [10, 10, 10]
    assert await at("2026-12-30 23:00:00.6+00:00") == [0, 10, 10]
    assert await at("2026-12-31 23:00:00.6+00:00") == [0, 0, 0]


async def test_payment_counts_for_the_day_it_was_made(hass, node, entry, freezer):
    freezer.move_to("2026-12-10 23:50:00+00:00")
    await setup(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    freezer.move_to("2026-12-11 08:00:00+00:00")
    pay(node, "P1", 10, ago=9 * 3600)
    pay(node, "P2", 1, ago=3600)
    await setup(hass, entry)
    assert income(hass, "today", "iota") == 1
    assert income(hass, "this_month", "iota") == 11
    assert income(hass, "today", "euro") == 0.02


async def test_income_is_valued_later_if_price_is_missing(
    hass, node, entry, price, freezer
):
    freezer.move_to("2026-12-10 12:00:00+00:00")
    options(hass, entry, scan_interval=3600)
    price.status = 500
    await setup(hass, entry)
    pay(node, "P1", 1000)
    await poll(hass, freezer, 3601)
    assert running(hass) == [1]  # needs no price
    assert income(hass, "today", "iota") == 1000
    assert income(hass, "today", "euro") == 0
    assert await hass.config_entries.async_reload(entry.entry_id)
    price.status = 200
    await poll(hass, freezer, 301)
    await poll(hass, freezer, 11)
    assert income(hass, "today", "euro") == 20
    await poll(hass, freezer, 3601)
    assert income(hass, "today", "euro") == 20
    assert income(hass, "today", "iota") == 1000
