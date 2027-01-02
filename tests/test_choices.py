"""Items that were chosen on a dashboard card, also at the same price."""

from datetime import timedelta
from decimal import Decimal

from homeassistant.data_entry_flow import FlowResultType
import pytest

from custom_components.wallet2home.coordinator import Choice, wallet_store
from custom_components.wallet2home.items import Item, Offer, find_item

from .test_card import device_of
from .test_controls import QUANTITY, reload
from .test_init import poll, setup
from .test_items import LAST, PURCHASE, fill, item, pay_usdc, submit
from .test_prices_of_items import LAST_SUI, priced
from .test_sui import pay_sui
from .test_timers import options, pay, running, timer

KINDS = ("Espresso", "Cappuccino", "Latte")


class Tablet:
    """A card that people choose on."""

    def __init__(self, hass, client, name):
        self.hass, self.client, self.name = hass, client, name

    async def send(self, **message):
        await self.client.send_json_auto_id(
            {"type": "wallet2home/choose", "card": self.name, **message}
        )
        return (await self.client.receive_json())["success"]

    async def choose(self, entry, name, coin="IOTA", quantity=1):
        item_id = next(
            (i for i, s in entry.subentries.items() if s.data["name"] == name), name
        )
        device = device_of(self.hass, entry)
        chosen = {"device": device, "id": item_id, "coin": coin, "quantity": quantity}
        return await self.send(item=chosen)

    async def back(self):
        return await self.send()


@pytest.fixture
async def tablets(hass, node, entry, hass_ws_client, hass_read_only_access_token):
    """Two tablets and a wallet with coffees at the same price."""
    await setup(hass, entry)
    for name in KINDS:
        result = await submit(hass, entry, item(name, 2) | {"max_quantity": 3})
        if name != KINDS[0]:
            # Only a hint.
            assert (result["type"], result["step_id"]) == (
                FlowResultType.FORM,
                "similar",
            )
            await hass.config_entries.subentries.async_configure(result["flow_id"], {})
            await hass.async_block_till_done()
    assert len(entry.subentries) == 3
    client = await hass_ws_client(hass, hass_read_only_access_token)
    return Tablet(hass, client, "one"), Tablet(hass, client, "two")


def last(hass):
    return hass.states.get(LAST).state


async def test_choice_decides(hass, node, entry, freezer, tablets):
    tablet, _ = tablets
    for number, name in enumerate(reversed(KINDS)):
        assert await tablet.choose(entry, name)
        freezer.tick(20)
        pay(node, f"P{number}", 2)
        await poll(hass, freezer)
        assert last(hass) == name
        assert hass.states.get(PURCHASE).attributes["selected"] is True
    # It counted for one payment only.
    pay(node, "P9", 2)
    await poll(hass, freezer)
    assert last(hass) == "unlisted"
    assert hass.states.get(PURCHASE).attributes["selected"] is False


async def test_quantity(hass, node, entry, freezer, tablets):
    tablet, _ = tablets
    await tablet.choose(entry, "Latte")
    await tablet.choose(entry, "Latte", quantity=3)
    freezer.tick(20)
    pay(node, "P1", 4)
    await poll(hass, freezer)
    assert last(hass) == "unlisted"
    # A wrong amount leaves the choice as it is.
    pay(node, "P2", 6)
    await poll(hass, freezer)
    assert (last(hass), hass.states.get(QUANTITY).state) == ("Latte", "3")


async def test_changed_mind(hass, node, entry, freezer, tablets):
    tablet, _ = tablets
    await tablet.choose(entry, "Espresso")
    freezer.tick(10)
    await tablet.back()
    await tablet.choose(entry, "Latte")
    freezer.tick(15)
    pay(node, "P1", 2)
    await poll(hass, freezer)
    assert last(hass) == "Latte"
    # Neither of the two is left.
    pay(node, "P2", 2, ago=55)
    await poll(hass, freezer)
    assert last(hass) == "unlisted"


async def test_next_one_chooses_before_the_payment_is_seen(
    hass, node, entry, freezer, tablets
):
    tablet, _ = tablets
    await tablet.choose(entry, "Espresso")
    freezer.tick(20)
    pay(node, "P1", 2, ago=1)
    await tablet.back()
    freezer.tick(5)
    await tablet.choose(entry, "Latte")
    freezer.tick(20)
    pay(node, "P2", 2, ago=1)
    names = []
    hass.bus.async_listen(
        "state_changed",
        lambda e: (
            e.data["entity_id"] == PURCHASE
            and names.append(e.data["new_state"].attributes.get("item"))
        ),
    )
    await poll(hass, freezer)
    assert names == ["Espresso", "Latte"]


@pytest.mark.parametrize(
    ("seconds", "name"), [(290, "Latte"), (350, "Latte"), (370, "unlisted")]
)
async def test_ends_after_five_minutes(
    hass, node, entry, freezer, tablets, seconds, name
):
    await tablets[0].choose(entry, "Latte")
    freezer.tick(seconds)
    pay(node, "P1", 2, ago=0)
    await poll(hass, freezer)
    assert last(hass) == name


async def test_new_choice_replaces_the_old_one(hass, node, entry, freezer, tablets):
    await tablets[0].choose(entry, "Espresso")
    freezer.tick(20)
    await tablets[0].choose(entry, "Latte")
    # The node tells about the payment much later.
    pay(node, "P1", 2, ago=-15)
    late = node.incoming.pop(0)
    freezer.tick(15)
    for _ in range(4):
        await poll(hass, freezer, 100)
    node.incoming.insert(0, late)
    await poll(hass, freezer)
    assert last(hass) == "Latte"


async def test_clock_of_the_network_is_behind(hass, node, entry, freezer, tablets):
    await tablets[0].choose(entry, "Latte")
    pay(node, "P1", 2, ago=8)
    await poll(hass, freezer)
    assert last(hass) == "Latte"


async def test_coins_must_match_exactly(hass, node, entry, freezer, tablets):
    await tablets[0].choose(entry, "Latte")
    freezer.tick(20)
    pay(node, "P1", 2.01)
    await poll(hass, freezer)
    assert last(hass) == "unlisted"


async def test_earlier_payment(hass, node, entry, freezer, tablets):
    await tablets[0].choose(entry, "Latte")
    pay(node, "P1", 2, ago=30)
    await poll(hass, freezer)
    assert last(hass) == "unlisted"


async def test_two_tablets(hass, node, entry, freezer, tablets):
    one, two = tablets
    await one.choose(entry, "Espresso")
    freezer.tick(5)
    await two.choose(entry, "Latte")
    freezer.tick(20)
    for digest, name in (("P1", "Espresso"), ("P2", "Latte"), ("P3", "unlisted")):
        pay(node, digest, 2, ago=1)
        await poll(hass, freezer, 30)
        await poll(hass, freezer, 31)
        assert last(hass) == name
        freezer.tick(1)


async def test_survives_a_restart_and_an_outage(hass, node, entry, freezer, tablets):
    await tablets[0].choose(entry, "Latte")
    freezer.tick(30)
    pay(node, "P1", 2, ago=1)
    node.failing.add("iotax_getBalance")
    for _ in range(5):
        await poll(hass, freezer, 600)
    node.failing.clear()
    await reload(hass, entry)
    await poll(hass, freezer)
    assert last(hass) == "Latte"
    assert (await wallet_store(hass, entry.entry_id).async_load())["choices"] == []


async def test_not_possible(hass, node, entry, freezer, tablets):
    tablet, _ = tablets
    assert not await tablet.choose(entry, "Tea")
    assert not await tablet.choose(entry, "Latte", coin="USDC")
    assert not await tablet.choose(entry, "Latte", quantity=4)
    assert not await tablet.choose(entry, "Latte", quantity=0)
    assert not await tablet.send(
        item={"device": "x", "id": "x", "coin": "IOTA", "quantity": 1}
    )
    assert await tablet.back()
    # Chosen, but then removed from the list.
    assert await tablet.choose(entry, "Latte")
    latte = next(i for i, s in entry.subentries.items() if s.data["name"] == "Latte")
    hass.config_entries.async_remove_subentry(entry, latte)
    await hass.async_block_till_done()
    freezer.tick(20)
    pay(node, "P1", 2)
    await poll(hass, freezer)
    assert last(hass) == "unlisted"
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not await tablet.choose(entry, "Espresso")


async def test_other_wallet_and_rates(
    hass, node, entry, sui, sui_entry, price, freezer, tablets
):
    """Choosing another wallet takes the first choice back, and prices may differ."""
    if sui_entry.state.name != "LOADED":
        await setup(hass, sui_entry)
    options(hass, sui_entry, timer_mode="parallel")
    await hass.async_block_till_done()
    await fill(hass, sui_entry, priced("Wash", 1.99, minutes=90))
    result = await submit(hass, sui_entry, priced("Dry", 1.99, minutes=30))
    await hass.config_entries.subentries.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    tablet, _ = tablets
    await tablet.choose(entry, "Latte")
    freezer.tick(90)
    assert await tablet.choose(sui_entry, "Dry", "SUI")
    assert await tablet.choose(sui_entry, "Dry", "SUI")
    freezer.tick(70)
    pay(node, "P1", 2)
    # 1.99 dollar are 3.32 SUI.
    pay_sui(sui, "P2", 3.3)
    await poll(hass, freezer)
    assert last(hass) == "unlisted"
    assert hass.states.get(LAST_SUI).state == "Dry"
    state = hass.states.get("binary_sensor.sui_wallet_timer_1")
    assert state.attributes["duration"] == 1800
    await tablet.choose(sui_entry, "Wash", "USDC")
    freezer.tick(20)
    pay_sui(sui, "P3", 3.32)
    await poll(hass, freezer)
    assert hass.states.get(LAST_SUI).state == "unlisted"
    pay_usdc(sui, "P4", 1.99)
    await poll(hass, freezer)
    assert hass.states.get(LAST_SUI).state == "Wash"


async def test_closer_price_before_older_choice(
    hass, sui, sui_entry, freezer, hass_ws_client
):
    await setup(hass, sui_entry)
    await fill(hass, sui_entry, priced("A", 1.99, coin="USDC"))
    result = await submit(hass, sui_entry, priced("B", 2.01, coin="USDC"))
    await hass.config_entries.subentries.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await Tablet(hass, client, "one").choose(sui_entry, "A", "USDC")
    await Tablet(hass, client, "two").choose(sui_entry, "B", "USDC")
    freezer.tick(20)
    pay_usdc(sui, "P1", 2.01)
    await poll(hass, freezer)
    assert hass.states.get(LAST_SUI).state == "B"


async def test_unclear_payment_can_still_run_a_timer(
    hass, node, entry, freezer, tablets
):
    options(hass, entry, unlisted_payments="timer", time_unit="min")
    await hass.async_block_till_done()
    pay(node, "P1", 2)
    await poll(hass, freezer)
    assert running(hass) == [1]
    assert timer(hass).attributes["duration"] == 120


def test_same_prices():
    def make(name, age=0, amount=2, most=1, currency=None):
        one = Item(
            name=name,
            description="",
            amount=Decimal(amount),
            coin="SUI",
            currency=currency,
            duration=None,
            max_quantity=most,
        )
        return Offer(item=one, coin="SUI", amount=Decimal(amount), age=age)

    def name(offers, amount, tolerance="0.02"):
        found, quantity = find_item(offers, "SUI", Decimal(amount), Decimal(tolerance))
        return found and (found.name, quantity)

    assert name([make("A"), make("B")], 2) is None
    assert name([make("A"), make("A")], 2) == ("A", 1)
    # Only one of them can be bought three times.
    assert name([make("A", most=3), make("B")], 6) == ("A", 3)
    assert name([make("A", most=3), make("B", most=3)], 6) is None
    # The amount of the latest rate comes first.
    assert name([make("A", age=1), make("B")], 2) == ("B", 1)
    dollars = [make("A", currency="usd"), make("B", currency="usd")]
    assert name(dollars, "2.01") is None
    assert name([*dollars, make("C", amount="2.02", currency="usd")], "2.02") == (
        "C",
        1,
    )


async def test_many_choices(hass, node, entry, freezer, tablets):
    tablet, _ = tablets
    for _ in range(110):
        await tablet.choose(entry, "Latte")
    choices = entry.runtime_data._choices
    assert len(choices) == 100
    assert Choice.from_json(choices[-1].to_json()) == choices[-1]
    freezer.tick(timedelta(minutes=17))
    await poll(hass, freezer)
    assert entry.runtime_data._choices == ()


async def test_quick_taps_with_several_wallets(
    hass, node, entry, sui, sui_entry, freezer, tablets
):
    """What is chosen last counts, also if Home Assistant is still busy with "Back"."""
    if sui_entry.state.name != "LOADED":
        await setup(hass, sui_entry)
    for name in ("Tea", "Milk"):
        await submit(hass, sui_entry, item(name, 2 if name == "Tea" else 3, "SUI"))
    tablet, _ = tablets
    await tablet.choose(entry, "Latte")
    tea = next(i for i, s in sui_entry.subentries.items() if s.data["name"] == "Tea")
    chosen = {
        "device": device_of(hass, sui_entry),
        "id": tea,
        "coin": "SUI",
        "quantity": 1,
    }
    message = {"type": "wallet2home/choose", "card": tablet.name}
    await tablet.client.send_json_auto_id(message)
    await tablet.client.send_json_auto_id(message | {"item": chosen})
    for _ in range(2):
        assert (await tablet.client.receive_json())["success"]
    (choice,) = sui_entry.runtime_data._choices
    assert choice.until - choice.since == timedelta(minutes=5)
    # An item that is gone also ends the choice before.
    assert not await tablet.choose(sui_entry, "Coffee", "SUI")
    (choice,) = sui_entry.runtime_data._choices
    assert choice.until <= choice.since + timedelta(seconds=1)
