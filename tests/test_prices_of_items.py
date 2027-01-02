"""Items with a price in euro or dollar, and the same item in several wallets."""

from datetime import timedelta
from decimal import Decimal

from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
import pytest

from custom_components.wallet2home.iota import IOTA_COIN
from custom_components.wallet2home.items import Item, Offer, amount_in, find_item
from custom_components.wallet2home.price import Rate, price_coordinator
from custom_components.wallet2home.sui import SUI_COIN, USDC_COIN

from .conftest import ME
from .test_card import look, view
from .test_init import poll, setup
from .test_items import (
    LAST,
    SUI_PURCHASE,
    fill,
    item,
    pay_usdc,
    submit,
)
from .test_sui import pay_sui
from .test_timers import options, pay

LAST_SUI = "sensor.sui_wallet_last_purchase"


def priced(name, price, currency="usd", coin="both", minutes=None, **kwargs):
    return item(name, price, coin, minutes) | {"currency": currency} | kwargs


def make(name, amount, currency="usd", coin="both", most=1):
    return Item(
        name=name,
        description="",
        amount=Decimal(amount),
        coin=coin,
        currency=currency,
        duration=None,
        max_quantity=most,
    )


@pytest.mark.parametrize(
    ("price", "currency", "coin", "rate", "amount"),
    [
        ("1.99", "usd", SUI_COIN, "0.546", "3.64"),
        ("1.99", "eur", SUI_COIN, "0.546", "3.64"),
        ("1.99", "usd", IOTA_COIN, "0.025", "79.6"),
        ("40", "usd", IOTA_COIN, "0.0251", "1594"),
        ("0.01", "usd", SUI_COIN, "0.6", "0.0167"),
        ("1", "usd", SUI_COIN, "150", "0.00667"),
        # Rounded up to one digit more.
        ("9.996", "usd", SUI_COIN, "1", "10.00"),
        # A dollar is a dollar, whatever the market says.
        ("1.99", "usd", USDC_COIN, "0.97", "1.99"),
        ("1.99", "usd", USDC_COIN, None, "1.99"),
        ("1.99", "eur", USDC_COIN, "0.9", "2.21"),
        ("150.5", "eur", USDC_COIN, "0.9", "167.22"),
        ("0.01", "eur", USDC_COIN, "0.9", "0.0111"),
        ("1.99", "usd", SUI_COIN, None, None),
        ("0.01", "usd", USDC_COIN, None, "0.01"),
    ],
)
def test_conversion(price, currency, coin, rate, amount):
    rate = rate and Rate(eur=Decimal(rate), usd=Decimal(rate), since=dt_util.utcnow())
    result = amount_in(make("x", price, currency), coin, rate)
    assert result == (amount and Decimal(amount))


def test_closest_item():
    offers = [
        Offer(item=one, coin="SUI", amount=Decimal(amount))
        for one, amount in (
            (make("coffee", "1", most=3), "3.64"),
            (make("tea", "1.1"), "3.75"),
            (make("fixed", "3.7", None, "SUI"), "3.7"),
            (make("fixed", "20", None, "SUI"), "20"),
        )
    ]
    for amount, name, quantity in (
        ("3.64", "coffee", 1),
        ("3.69", "coffee", 1),
        ("3.70", "fixed", 1),
        ("3.71", "tea", 1),
        ("3.82", "tea", 1),
        ("3.83", None, 1),
        ("3.5", None, 1),
        ("7.2", "coffee", 2),
        ("10.9", "coffee", 3),
        ("14.56", None, 1),
        ("20.01", None, 1),
        ("0", None, 1),
    ):
        found, number = find_item(offers, "SUI", Decimal(amount), Decimal("0.02"))
        assert (found and found.name, number) == (name, quantity), amount
    assert find_item(offers, "SUI", Decimal("3.65"))[0] is None


async def test_purchase_in_both_coins(hass, sui, sui_entry, freezer):
    await setup(hass, sui_entry)
    # 1.99 dollar are 3.32 SUI at 0.60 dollar.
    await fill(hass, sui_entry, priced("Kaffee", 1.99, max_quantity=3))
    await fill(hass, sui_entry, priced("Wallbox", 5, "eur", "SUI", 15))
    assert [s.title for s in sui_entry.subentries.values()] == [
        "Kaffee: 1.99 $",
        "Wallbox: 5 €",
    ]
    for number, (send, amount, name, quantity) in enumerate(
        (
            (pay_sui, 3.32, "Kaffee", 1),
            (pay_sui, 3.3, "Kaffee", 1),
            (pay_sui, 6.64, "Kaffee", 2),
            (pay_sui, 3.2, "unlisted", None),
            (pay_usdc, 1.99, "Kaffee", 1),
            (pay_usdc, 2, "Kaffee", 1),
            (pay_usdc, 2.1, "unlisted", None),
            (pay_usdc, 5.55, "unlisted", None),  # only for SUI
            (pay_sui, 10, "Wallbox", 1),
        )
    ):
        send(sui, f"P{number}", amount)
        await poll(hass, freezer)
        attributes = hass.states.get(SUI_PURCHASE).attributes
        assert attributes["event_type"] == name, amount
        assert attributes["quantity"] == quantity
        assert hass.states.get(LAST_SUI).state == name
    timer = hass.states.get("binary_sensor.sui_wallet_timer_1")
    assert timer.attributes["duration"] == 900


async def change_price(hass, price, freezer, sui):
    price.sui = sui
    freezer.tick(timedelta(seconds=301))
    await price_coordinator(hass).async_refresh()
    await hass.async_block_till_done()


@pytest.mark.parametrize("restart", [False, True])
@pytest.mark.parametrize(
    ("validity", "ago", "name"),
    [(None, 20, "Kaffee"), (None, 14 * 60, "Kaffee"), (10, 20, "unlisted")],
)
async def test_shown_amount_stays_valid(
    hass, sui, sui_entry, freezer, price, restart, validity, ago, name
):
    """Counts when it was paid, not when that is noticed."""
    options(hass, sui_entry, **({"price_validity": validity} if validity else {}))
    await setup(hass, sui_entry)
    await fill(hass, sui_entry, priced("Kaffee", 1, "eur", "SUI"))
    await change_price(hass, price, freezer, 0.8)
    freezer.tick(timedelta(minutes=14))
    if restart:
        assert await hass.config_entries.async_unload(sui_entry.entry_id)
        prices = price_coordinator(hass)
        prices._rates = None
        await setup(hass, sui_entry)
    pay_sui(sui, "P1", 2, ago=ago)
    await poll(hass, freezer)
    assert hass.states.get(LAST_SUI).state == name
    pay_sui(sui, "P2", 1.25)
    await poll(hass, freezer)
    assert hass.states.get(LAST_SUI).state == "Kaffee"


async def test_amount_expires(hass, sui, sui_entry, freezer, price):
    await setup(hass, sui_entry)
    await fill(hass, sui_entry, priced("Kaffee", 1, "eur", "SUI"))
    await change_price(hass, price, freezer, 0.8)
    freezer.tick(timedelta(minutes=16))
    pay_sui(sui, "P1", 2)
    await poll(hass, freezer)
    assert hass.states.get(LAST_SUI).state == "unlisted"
    # Noticed late, but paid in time.
    pay_sui(sui, "P2", 2, ago=300)
    await poll(hass, freezer)
    assert hass.states.get(LAST_SUI).state == "Kaffee"


@pytest.mark.parametrize(
    ("hours", "name"), [(5, "Kaffee"), (6, "Kaffee"), (7, "unlisted")]
)
async def test_no_price_for_hours(hass, sui, sui_entry, freezer, price, hours, name):
    """The amount is valid for a while after the price was last known."""
    await setup(hass, sui_entry)
    await fill(hass, sui_entry, priced("Kaffee", 1, "eur"))
    price.status = 500
    freezer.tick(timedelta(hours=hours, minutes=5))
    pay_sui(sui, "P1", 2)
    await poll(hass, freezer)
    assert hass.states.get(LAST_SUI).state == name
    pay_usdc(sui, "P2", 1.11)
    await poll(hass, freezer)
    assert hass.states.get(LAST_SUI).state == name


async def test_paid_before_the_first_price(hass, sui, sui_entry, freezer):
    await setup(hass, sui_entry)
    await fill(hass, sui_entry, priced("Kaffee", 1, "eur", "SUI"))
    pay_sui(sui, "P1", 2, ago=600)
    await poll(hass, freezer)
    assert hass.states.get(LAST_SUI).state == "Kaffee"


async def test_small_changes_do_not_change_the_amount(
    hass, node, entry, price, freezer
):
    await setup(hass, entry)
    prices = price_coordinator(hass)
    first = prices.rate("sui")
    await change_price(hass, price, freezer, 0.502)
    assert prices.rate("sui") is first
    await change_price(hass, price, freezer, 0.5025)
    assert prices.rate("sui").eur == Decimal("0.5025")
    # Nothing is left behind, except for other wallets.
    await hass.config_entries.async_remove(entry.entry_id)
    assert await prices._store.async_load() is None


async def test_card_shows_the_current_amount(
    hass, sui, sui_entry, price, freezer, hass_ws_client
):
    options(hass, sui_entry, scan_interval=10)
    await setup(hass, sui_entry)
    await fill(hass, sui_entry, priced("Kaffee", 1.99, "eur"), priced("Tee", 1))
    viewer, (wallet,) = await view(hass, hass_ws_client, sui_entry)

    def amounts(wallet):
        return [(i["name"], i["amount"], i["coin"]) for i in wallet["items"]]

    assert amounts(wallet) == [
        ("Kaffee", 3.98, "SUI"),
        ("Kaffee", 2.21, "USDC"),
        ("Tee", 1.67, "SUI"),
        ("Tee", 1, "USDC"),
    ]
    first = wallet["items"][0]
    assert (first["price"], first["currency"]) == (1.99, "EUR")
    price.sui = 1
    await price_coordinator(hass).async_refresh()
    (after,) = await viewer.next()
    assert amounts(after)[0] == ("Kaffee", 1.99, "SUI")
    assert [i["id"] for i in after["items"]] == [i["id"] for i in wallet["items"]]
    # Without a price, dollars can still be paid with a stablecoin.
    price.age = 6 * 3600
    await price_coordinator(hass).async_refresh()
    (after,) = await viewer.next()
    assert [a for _, a, _ in amounts(after)] == [None, None, None, 1]
    await look(hass, freezer)


async def test_qr_code(hass, sui, sui_entry):
    hass.config.language = "de"
    await setup(hass, sui_entry)
    await fill(hass, sui_entry, priced("Kaffee", 1.99))
    attributes = hass.states.get("image.sui_wallet_qr_code_kaffee").attributes
    assert (attributes["amount"], attributes["currency"]) == (1.99, "USD")
    assert attributes["coin"] == "SUI, USDC"
    await fill(hass, sui_entry, item("Kaffee", 9, "SUI"))
    names = {
        s.attributes["friendly_name"]
        for s in hass.states.async_all("image")
        if "item" in s.attributes
    }
    assert names == {
        "Sui wallet QR-Code Kaffee (1,99 $ (SUI/USDC))",
        "Sui wallet QR-Code Kaffee (9 SUI)",
    }


def contents(entry):
    return [(s.title, s.data["coin"]) for s in entry.subentries.values()]


async def set_up_all(hass, *entries):
    for one in entries:
        if one.state.name != "LOADED":
            await setup(hass, one)


async def test_several_wallets(
    hass, node, entry, sui, sui_entry, xrp, xrp_entry, freezer
):
    await set_up_all(hass, entry, sui_entry, xrp_entry)
    wallets = [sui_entry.entry_id, xrp_entry.entry_id]
    await fill(hass, entry, priced("Kaffee", 1.99, wallets=wallets))
    for one in (entry, sui_entry, xrp_entry):
        assert contents(one) == [("Kaffee: 1.99 $", "both")]
        assert "wallets" not in next(iter(one.subentries.values())).data
    # All of them were loaded again.
    pay(node, "P1", 79.6)
    pay_usdc(sui, "P1", 1.99)
    await poll(hass, freezer)
    assert hass.states.get(LAST).state == "Kaffee"
    assert hass.states.get(LAST_SUI).state == "Kaffee"

    # The stablecoin has another name there.
    usdc = priced("Tee", 3, "eur", "USDC")
    await fill(hass, sui_entry, usdc | {"wallets": [xrp_entry.entry_id]})
    assert contents(xrp_entry)[1] == ("Tee: 3 €", "RLUSD")
    native = priced("Saft", 7, "eur", "SUI", wallets=[xrp_entry.entry_id])
    await fill(hass, sui_entry, native)
    assert contents(xrp_entry)[2] == ("Saft: 7 €", "XRP")


async def test_change_in_several_wallets(
    hass, node, entry, sui, sui_entry, xrp, xrp_entry
):
    await set_up_all(hass, entry, sui_entry, xrp_entry)
    both = [sui_entry.entry_id, xrp_entry.entry_id]
    await fill(hass, entry, priced("Kaffee", 2, wallets=both))
    (first,) = entry.subentries

    async def suggested(one):
        (subentry_id,) = one.subentries
        result = await hass.config_entries.subentries.async_init(
            (one.entry_id, "item"),
            context={"source": "reconfigure", "subentry_id": subentry_id},
        )
        hass.config_entries.subentries.async_abort(result["flow_id"])
        field = next(k for k in result["data_schema"].schema if k == "wallets")
        return field.description["suggested_value"]

    assert sorted(await suggested(entry)) == sorted(both)
    await submit(hass, entry, priced("Kaffee", 3, wallets=both), first)
    titles = {contents(one)[0][0] for one in (entry, sui_entry, xrp_entry)}
    assert titles == {"Kaffee: 3 $"}

    # A wallet that is left out keeps its item, and is no longer part of it.
    await submit(hass, entry, priced("Kaffee", 4, wallets=both[:1]), first)
    assert contents(sui_entry)[0][0] == "Kaffee: 4 $"
    assert contents(xrp_entry)[0][0] == "Kaffee: 3 $"
    assert await suggested(entry) == both[:1]
    assert await suggested(xrp_entry) == []
    await submit(hass, entry, priced("Kaffee", 5), first)
    assert contents(sui_entry)[0][0] == "Kaffee: 4 $"
    assert await suggested(entry) == []

    # It can be added to more wallets later. A deleted one is added anew.
    hass.config_entries.async_remove_subentry(
        sui_entry, next(iter(sui_entry.subentries))
    )
    await hass.async_block_till_done()
    await submit(hass, entry, priced("Kaffee", 6, wallets=both[:1]), first)
    assert contents(sui_entry) == [("Kaffee: 6 $", "both")]


async def test_not_possible(hass, node, entry, sui, sui_entry):
    await set_up_all(hass, entry, sui_entry)
    await fill(hass, sui_entry, priced("Tee", 2), item("Saft", 30, "USDC"))
    iota = [entry.entry_id]
    for data, errors in (
        (item("x", 5, "both"), {"coin": "both_needs_currency"}),
        (priced("x", 1.999), {"amount": "invalid_amount"}),
        (priced("x", 0), {"amount": "invalid_amount"}),
        (priced("Tee", 2), {"amount": "already_listed"}),
        (priced("Tee", 2, coin="USDC"), {"amount": "already_listed"}),
        (priced("x", 9, coin="USDC", wallets=iota), {"wallets": "wallet_without_coin"}),
        (item("x", 9, "SUI") | {"wallets": iota}, {"wallets": "wallet_without_coin"}),
    ):
        result = await submit(hass, sui_entry, data)
        assert result["errors"] == errors, data
    result = await submit(
        hass, entry, priced("Tee", 2, coin="IOTA", wallets=[sui_entry.entry_id])
    )
    assert result["errors"] == {"wallets": "wallet_already_listed"}
    assert result["description_placeholders"]["wallet"] == "Sui wallet"
    # Nothing was saved halfway.
    assert contents(entry) == []
    assert len(contents(sui_entry)) == 2


@pytest.mark.parametrize(
    ("data", "similar"),
    [
        (priced("x", 1.02), True),
        (priced("x", 1.1), False),
        (priced("x", 0.9, "eur"), True),
        (item("x", 1.01, "USDC"), True),
        (item("x", 1.05, "USDC"), False),
        (item("x", 1.01, "SUI"), False),
    ],
)
async def test_warning_about_similar_prices(hass, sui, sui_entry, data, similar):
    await setup(hass, sui_entry)
    await fill(hass, sui_entry, priced("Kaffee", 1))
    result = await submit(hass, sui_entry, data)
    if similar:
        assert result["step_id"] == "similar"
        assert result["description_placeholders"]["similar"] == (
            "- Sui wallet: Kaffee: 1 $"
        )
        assert len(sui_entry.subentries) == 1
        result = await hass.config_entries.subentries.async_configure(
            result["flow_id"], {}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert len(sui_entry.subentries) == 2


async def test_choice_of_coins(hass, node, entry, sui, sui_entry):
    async def coins():
        result = await hass.config_entries.subentries.async_init(
            (entry.entry_id, "item"), context={"source": "user"}
        )
        schema = result["data_schema"].schema
        wallets = next((v for k, v in schema.items() if k == "wallets"), None)
        coin = next(v for k, v in schema.items() if k == "coin")
        return coin.config["options"], wallets and wallets.config["options"]

    await set_up_all(hass, entry, sui_entry)
    assert await coins() == (
        ["IOTA", "both"],
        [{"value": sui_entry.entry_id, "label": "Sui wallet (Sui)"}],
    )
    assert entry.unique_id == ME
    await hass.config_entries.async_remove(sui_entry.entry_id)
    assert await coins() == (["IOTA"], None)
