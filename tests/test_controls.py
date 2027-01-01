"""Timers by hand, the pause switch and several items with one payment."""

from datetime import timedelta
from decimal import Decimal

from homeassistant.exceptions import ServiceValidationError
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_capture_events
import voluptuous as vol

from custom_components.wallet2home.items import Item, Offer, find_item

from .test_blueprint import PURCHASES, automate
from .test_init import poll, setup
from .test_items import LAST, PURCHASE, fill, item
from .test_timers import options, pay, running, timer

QUANTITY = "sensor.wallet_last_purchase_quantity"
START = "button.wallet_start_timer"
STOP = "button.wallet_stop_all_timers"
MINUTES = "number.wallet_running_time_for_start_timer"
PAUSE = "switch.wallet_pause"
PAYMENT = "event.wallet_payment"
INCOME = "sensor.wallet_income_today_in_iota"


async def call(hass, domain, service, entity_id, **data):
    await hass.services.async_call(
        domain, service, {"entity_id": entity_id, **data}, blocking=True
    )
    await hass.async_block_till_done()


def press(hass, button):
    return call(hass, "button", "press", button)


async def reload(hass, entry):
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()


async def test_buttons(hass, node, entry, freezer):
    await setup(hass, entry)
    assert hass.states.get(MINUTES).state == "10"
    await press(hass, START)
    assert running(hass) == [1]
    assert timer(hass).attributes["duration"] == 600
    assert timer(hass).attributes["amount"] == 0
    await call(hass, "number", "set_value", MINUTES, value=5)
    await press(hass, START)
    assert timer(hass).attributes["duration"] == 900
    # A payment extends it as usual, and nothing of this is a payment or income.
    pay(node, "P1", 100)
    await poll(hass, freezer)
    assert timer(hass).attributes["duration"] == 1000
    assert timer(hass).attributes["amount"] == 100
    assert float(hass.states.get(INCOME).state) == 100

    await reload(hass, entry)
    assert hass.states.get(MINUTES).state == "5"
    assert timer(hass).attributes["duration"] == 1000
    await press(hass, STOP)
    assert running(hass) == []
    assert hass.states.get("sensor.wallet_timer_1_end").state == "unknown"
    await reload(hass, entry)
    assert running(hass) == []


async def test_start_button_follows_the_mode(hass, node, entry):
    options(hass, entry, timer_mode="parallel")
    await setup(hass, entry)
    await press(hass, START)
    await press(hass, START)
    assert running(hass) == [1, 2]
    await press(hass, STOP)
    assert running(hass) == []


async def test_actions(hass, node, entry, freezer):
    await setup(hass, entry)
    third = timer(hass, 3).entity_id
    await call(hass, "wallet2home", "start_timer", third, duration={"minutes": 2})
    await call(hass, "wallet2home", "start_timer", third, duration="00:01:00")
    assert running(hass) == [3]
    assert timer(hass, 3).attributes["duration"] == 180
    await call(hass, "wallet2home", "start_timer", timer(hass).entity_id, duration=60)
    await call(hass, "wallet2home", "stop_timer", third)
    assert running(hass) == [1]
    freezer.tick(timedelta(seconds=61))
    await poll(hass, freezer)
    assert running(hass) == []


async def test_wrong_actions(hass, node, entry):
    await setup(hass, entry)
    other = "binary_sensor.wallet_incoming_transaction"
    with pytest.raises(ServiceValidationError):
        await call(hass, "wallet2home", "start_timer", other, duration=60)
    with pytest.raises(ServiceValidationError):
        await call(hass, "wallet2home", "stop_timer", other)
    for duration in (0, -5, None):
        with pytest.raises(vol.Invalid):
            await call(
                hass,
                "wallet2home",
                "start_timer",
                timer(hass).entity_id,
                duration=duration,
            )
    assert running(hass) == []


async def test_control_without_node_repeats_no_event(hass, node, entry, freezer):
    await setup(hass, entry)
    pay(node, "P1", 100)
    await poll(hass, freezer)
    events = async_capture_events(hass, "state_changed")
    node.failing = {"iotax_getBalance"}
    await poll(hass, freezer)
    await press(hass, STOP)
    await press(hass, START)
    assert running(hass) == [1]
    assert hass.states.get(PAUSE).state == "off"
    assert not [e for e in events if e.data["entity_id"] in (PAYMENT, PURCHASE)]


async def test_pause(hass, node, entry, freezer):
    options(hass, entry, unlisted_payments="timer")
    await setup(hass, entry)
    await fill(hass, entry, item("Wallbox", 5, minutes=15))
    pay(node, "P0", 5)
    await poll(hass, freezer)
    before = timer(hass).attributes["ends"]
    await call(hass, "switch", "turn_on", PAUSE)

    pay(node, "P1", 7, ago=6)
    pay(node, "P2", 5)
    await poll(hass, freezer)
    # What runs goes on, but nothing is added.
    assert timer(hass).attributes["ends"] == before
    assert float(hass.states.get(INCOME).state) == 17
    purchase = hass.states.get(PURCHASE).attributes
    assert purchase["event_type"] == "paused"
    assert (purchase["item"], purchase["quantity"]) == ("Wallbox", 1)
    assert hass.states.get(PAYMENT).attributes["paused"] is True
    assert hass.states.get(LAST).state == "paused"
    assert hass.states.get(LAST).attributes["item"] == "Wallbox"
    assert hass.states.get(QUANTITY).state == "unknown"

    await reload(hass, entry)
    assert hass.states.get(PAUSE).state == "on"
    assert hass.states.get(LAST).state == "paused"
    # By hand it still works.
    await press(hass, START)
    assert timer(hass).attributes["duration"] == 1500

    await call(hass, "switch", "turn_off", PAUSE)
    await poll(hass, freezer)
    assert timer(hass).attributes["duration"] == 1500
    pay(node, "P3", 5)
    await poll(hass, freezer)
    assert timer(hass).attributes["duration"] == 2400
    assert hass.states.get(PURCHASE).attributes["event_type"] == "Wallbox"


async def test_several_items(hass, node, entry, freezer):
    await setup(hass, entry)
    assert hass.states.get(QUANTITY).state == "unknown"
    await fill(
        hass,
        entry,
        item("Kaffee", 0.1) | {"max_quantity": 3},
        item("Wallbox", 5, minutes=15) | {"max_quantity": 2},
    )
    pay(node, "P1", 0.3)
    await poll(hass, freezer)
    purchase = hass.states.get(PURCHASE).attributes
    assert (purchase["event_type"], purchase["quantity"]) == ("Kaffee", 3)
    assert hass.states.get(LAST).attributes["quantity"] == 3
    assert hass.states.get(QUANTITY).state == "3"
    pay(node, "P2", 0.4)
    await poll(hass, freezer)
    purchase = hass.states.get(PURCHASE).attributes
    assert (purchase["event_type"], purchase["quantity"]) == ("unlisted", None)
    assert hass.states.get(QUANTITY).state == "unknown"
    pay(node, "P3", 10)
    await poll(hass, freezer)
    assert timer(hass).attributes["duration"] == 1800
    await reload(hass, entry)
    assert hass.states.get(LAST).attributes["quantity"] == 2
    assert hass.states.get(QUANTITY).state == "2"


def test_find_item():
    def make(name, amount, coin="SUI", most=1):
        return Item(
            name=name,
            description="",
            amount=Decimal(amount),
            coin=coin,
            duration=None,
            max_quantity=most,
        )

    entries = [
        make("one", "1", most=100),
        make("two", "2", most=5),
        make("three", "3"),
        make("token", "0.7", "USDC", 2),
    ]
    offers = [Offer(item=i, coin=i.coin, amount=i.amount) for i in entries]
    for coin, amount, name, quantity in (
        ("SUI", "3", "three", 1),  # exact before three times one
        ("SUI", "4", "two", 2),  # the fewest
        ("SUI", "12", "one", 12),  # six of two are too many
        ("SUI", "101", None, 1),
        ("SUI", "0.5", None, 1),
        ("SUI", "1.5", None, 1),
        ("SUI", "0", None, 1),
        ("USDC", "1.4", "token", 2),
        ("USDC", "2", None, 1),
    ):
        found, number = find_item(offers, coin, Decimal(amount))
        assert (found and found.name, number) == (name, quantity), amount


@pytest.mark.parametrize("file", PURCHASES)
@pytest.mark.parametrize(("repeat", "times"), [(True, 3), (False, 1)])
async def test_blueprint(hass, node, entry, freezer, file, repeat, times):
    await setup(hass, entry)
    await fill(hass, entry, item("Kaffee", 2) | {"max_quantity": 3})
    made = async_capture_events(hass, "made")
    await automate(
        hass,
        file,
        purchase=[PURCHASE],
        items=["Kaffee"],
        actions=[{"event": "made", "event_data": {"n": "{{ quantity }}"}}],
        repeat_action=repeat,
    )
    pay(node, "P1", 6)
    await poll(hass, freezer)
    await hass.async_block_till_done()
    assert [e.data["n"] for e in made] == [3] * times
    # During a pause no coffee is made.
    await call(hass, "switch", "turn_on", PAUSE)
    pay(node, "P2", 2)
    await poll(hass, freezer)
    await hass.async_block_till_done()
    assert len(made) == times


async def test_payment_waiting_for_the_price(hass, node, entry, freezer, price):
    """What was paid before the pause gets its time after it."""
    price.status = 500
    options(hass, entry, rate_currency="eur", time_unit="min")
    await setup(hass, entry)
    pay(node, "P1", 100)
    await poll(hass, freezer)
    await call(hass, "switch", "turn_on", PAUSE)
    price.status = 200
    freezer.tick(timedelta(minutes=6))
    await poll(hass, freezer)
    await poll(hass, freezer)
    assert running(hass) == []
    await call(hass, "switch", "turn_off", PAUSE)
    await poll(hass, freezer)
    assert running(hass) == [1]
    assert timer(hass).attributes["ends"] > dt_util.utcnow()


async def test_decided_when_it_arrives(hass, node, entry, freezer, price):
    """A payment waiting for the price stays what was reported about it."""
    price.status = 500
    rate = {"rate_currency": "eur", "rate_amount": 0.1, "time_unit": "min"}
    options(hass, entry, unlisted_payments="timer", **rate)
    await setup(hass, entry)
    pay(node, "P1", 50)
    await poll(hass, freezer)
    assert hass.states.get(LAST).state == "unlisted"
    await fill(hass, entry, item("Wallbox", 50, minutes=90))
    price.status = 200
    await poll(hass, freezer, 301)
    await poll(hass, freezer)
    # 50 IOTA are 1 euro.
    assert timer(hass).attributes["duration"] == 600
    assert hass.states.get(LAST).state == "unlisted"
