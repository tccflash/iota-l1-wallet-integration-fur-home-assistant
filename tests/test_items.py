"""List of items, purchases and payments in USDC."""

from datetime import timedelta
from io import BytesIO
from types import MappingProxyType

from homeassistant.config_entries import SOURCE_USER, ConfigSubentry
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from PIL import Image, ImageChops
import pytest
from pytest_homeassistant_custom_component.common import async_capture_events
import zxingcpp

from custom_components.wallet2home.coordinator import wallet_store
from custom_components.wallet2home.qr import draw

from .conftest import ME, OTHER, SUI, USDC
from .test_image import fetch
from .test_init import poll, setup
from .test_sui import pay_sui
from .test_timers import options, pay, running, timer

PURCHASE = "event.wallet_purchase"
LAST = "sensor.wallet_last_purchase"
SUI_PURCHASE = "event.sui_wallet_purchase"
SUI_TIMER = "binary_sensor.sui_wallet_timer_1"


def item(name, amount, coin="IOTA", minutes=None):
    data = {"name": name, "amount": amount, "coin": coin, "kind": "fixed"}
    if minutes:
        data |= {"kind": "timer", "duration": {"minutes": minutes}}
    return data


async def submit(hass, entry, data, subentry_id=None):
    context = {"source": SOURCE_USER}
    if subentry_id:
        context = {"source": "reconfigure", "subentry_id": subentry_id}
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "item"), context=context
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], data
    )
    await hass.async_block_till_done()
    return result


async def fill(hass, entry, *items):
    for data in items:
        assert (await submit(hass, entry, data))["type"] is FlowResultType.CREATE_ENTRY


def pay_usdc(sui, digest, amount, coin=USDC, **kwargs):
    units = int(amount * 10**6)
    changes = [(OTHER, coin, -units), (OTHER, SUI, -1_000_000), (ME, coin, units)]
    pay_sui(sui, digest, 0, changes=changes, **kwargs)


def state(hass, name):
    return float(hass.states.get(f"sensor.sui_wallet_{name}").state)


async def test_edit_the_list(hass, sui, sui_entry):
    await setup(hass, sui_entry)
    await fill(hass, sui_entry, item(" Kaffee ", 2, "SUI"), item("Kaffee", 1, "USDC"))
    await fill(hass, sui_entry, item("Waschmaschine", 5.5, "USDC", 90))
    titles = [s.title for s in sui_entry.subentries.values()]
    assert titles == ["Kaffee: 2 SUI", "Kaffee: 1 USDC", "Waschmaschine: 5.5 USDC"]
    # Loaded again without a restart.
    types = hass.states.get(SUI_PURCHASE).attributes["event_types"]
    assert types == ["Kaffee", "Waschmaschine", "unlisted", "paused"]

    for data, errors in (
        (item("Kaffee", 2.0, "SUI"), {"amount": "already_listed"}),
        (item("Tee", 0, "SUI"), {"amount": "invalid_amount"}),
        (item("Tee", 0.0000001, "USDC"), {"amount": "invalid_amount"}),
        (item(" ", 3, "SUI"), {"name": "invalid_item_name"}),
        (item("Unlisted", 3, "SUI"), {"name": "invalid_item_name"}),
        (item("Paused", 3, "SUI"), {"name": "invalid_item_name"}),
        (item("x" * 61, 3, "SUI"), {"name": "item_name_too_long"}),
        (item("Tee", 3, "SUI") | {"kind": "timer"}, {"duration": "duration_missing"}),
    ):
        assert (await submit(hass, sui_entry, data))["errors"] == errors

    first = next(iter(sui_entry.subentries))
    result = await submit(hass, sui_entry, item("Kaffee", 1, "USDC"), first)
    assert result["errors"] == {"amount": "already_listed"}
    # The same amount is no conflict with itself.
    result = await submit(hass, sui_entry, item("Tee", 2, "SUI"), first)
    assert result["reason"] == "reconfigure_successful"
    assert sui_entry.subentries[first].title == "Tee: 2 SUI"
    types = hass.states.get(SUI_PURCHASE).attributes["event_types"]
    assert types == ["Tee", "Kaffee", "Waschmaschine", "unlisted", "paused"]
    hass.config_entries.async_remove_subentry(sui_entry, first)
    await hass.async_block_till_done()
    types = hass.states.get(SUI_PURCHASE).attributes["event_types"]
    assert types == ["Kaffee", "Waschmaschine", "unlisted", "paused"]


async def test_item_added_while_the_wallet_is_loading(hass, node, entry):
    real, added = node.result, []

    def result(name, params):
        if not added:
            data = item("Kaffee", 2)
            added.append(
                ConfigSubentry(
                    data=MappingProxyType(data),
                    subentry_type="item",
                    title="Kaffee: 2 IOTA",
                    unique_id="IOTA_2",
                )
            )
            hass.config_entries.async_add_subentry(entry, added[0])
        return real(name, params)

    node.result = result
    # Loaded again right away, so this may not see it as loaded.
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert "Kaffee" in hass.states.get(PURCHASE).attributes["event_types"]


async def test_iota_wallet_offers_only_iota(hass, node, entry):
    await setup(hass, entry)
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "item"), context={"source": SOURCE_USER}
    )
    coin = next(v for k, v in result["data_schema"].schema.items() if k == "coin")
    assert coin.config["options"] == ["IOTA"]


async def test_fixed_item_only_reports(hass, node, entry, freezer):
    await setup(hass, entry)
    await fill(hass, entry, item("Kaffee", 0.1))
    assert hass.states.get(LAST).state == "unknown"
    events = async_capture_events(hass, "state_changed")
    # The second coffee is a new purchase although the name stays the same.
    pay(node, "P1", 0.1, ago=9)
    pay(node, "P2", 0.1, ago=8)
    await poll(hass, freezer)
    seen = [e for e in events if e.data["entity_id"] == PURCHASE]
    assert [e.data["new_state"].attributes["digest"] for e in seen] == ["P1", "P2"]
    attributes = seen[0].data["new_state"].attributes
    assert attributes["event_type"] == "Kaffee"
    assert attributes["kind"] == "fixed"
    assert (attributes["amount"], attributes["coin"]) == (0.1, "IOTA")
    assert running(hass) == []
    assert hass.states.get(LAST).state == "Kaffee"
    assert hass.states.get(LAST).attributes["amount"] == 0.1
    # Still a payment and income.
    assert hass.states.get("event.wallet_payment").attributes["digest"] == "P2"
    assert float(hass.states.get("sensor.wallet_income_today_in_iota").state) == 0.2
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(LAST).state == "Kaffee"


@pytest.mark.parametrize(
    ("mode", "expected"), [("add", {1: 10800}), ("parallel", {1: 5400, 2: 5400})]
)
async def test_timer_item(hass, node, entry, freezer, mode, expected):
    """Runs for its own time, whatever the settings and the minimum say."""
    options(hass, entry, timer_mode=mode, minimum_amount=100, time_per_iota=1)
    await setup(hass, entry)
    await fill(hass, entry, item("Waschmaschine", 5, minutes=90))
    pay(node, "P1", 5, ago=9)
    pay(node, "P2", 5, ago=8)
    await poll(hass, freezer)
    durations = {n: timer(hass, n).attributes["duration"] for n in running(hass)}
    assert durations == expected
    attributes = hass.states.get(PURCHASE).attributes
    assert (attributes["event_type"], attributes["kind"]) == ("Waschmaschine", "timer")
    payment = hass.states.get("event.wallet_payment").attributes
    assert payment["below_minimum"] is False


@pytest.mark.parametrize(
    ("choice", "with_list", "starts"),
    [
        (None, False, True),  # as in earlier versions
        (None, True, False),
        ("timer", False, True),
        ("timer", True, True),
        ("nothing", False, False),
        ("nothing", True, False),
    ],
)
async def test_unlisted(hass, sui, sui_entry, freezer, choice, with_list, starts):
    chosen = {"unlisted_payments": choice} if choice else {}
    options(hass, sui_entry, time_per_iota=10, time_unit="min", **chosen)
    await setup(hass, sui_entry)
    if with_list:
        await fill(
            hass,
            sui_entry,
            item("Kaffee", 2, "SUI"),
            item("Espresso", 3, "SUI"),
            item("Waschmaschine", 5, "SUI", 90),
        )
    pay_sui(sui, "P1", 6.054)
    await poll(hass, freezer)
    assert (hass.states.get(SUI_TIMER).state == "on") is starts
    if starts:
        assert hass.states.get(SUI_TIMER).attributes["duration"] == 3632.4
    assert hass.states.get(SUI_PURCHASE).attributes["event_type"] == "unlisted"
    assert hass.states.get("sensor.sui_wallet_last_purchase").state == "unlisted"
    assert state(hass, "income_today_in_sui") == 6.054


async def test_choice_in_the_settings(hass, node, entry):
    await setup(hass, entry)

    async def default():
        result = await hass.config_entries.options.async_init(entry.entry_id)
        return result, result["data_schema"]({"timer_names": {}})

    assert (await default())[1]["unlisted_payments"] == "timer"
    await fill(hass, entry, item("Kaffee", 2))
    result, values = await default()
    assert values["unlisted_payments"] == "nothing"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], values | {"unlisted_payments": "timer"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["unlisted_payments"] == "timer"
    assert entry.runtime_data.unlisted_starts_timer is True


async def test_usdc(hass, sui, sui_entry, freezer):
    sui.usdc = "12500000"
    await setup(hass, sui_entry)
    await fill(
        hass,
        sui_entry,
        item("Kaffee", 1, "USDC"),
        item("Zwei SUI", 2, "SUI"),
        item("Waschmaschine", 5, "USDC", 90),
    )
    assert state(hass, "balance_in_usdc") == 12.5
    assert state(hass, "value_in_euro") == 7 * 0.5 + 12.5 * 0.9
    pay_usdc(sui, "P1", 1, ago=9)
    await poll(hass, freezer)
    attributes = hass.states.get(SUI_PURCHASE).attributes
    assert attributes["event_type"] == "Kaffee"
    assert (attributes["coin"], attributes["value_eur"]) == ("USDC", 0.9)
    # 2 USDC are not 2 SUI.
    pay_usdc(sui, "P2", 2)
    await poll(hass, freezer)
    assert hass.states.get(SUI_PURCHASE).attributes["event_type"] == "unlisted"
    pay_usdc(sui, "P3", 5)
    await poll(hass, freezer)
    assert hass.states.get(SUI_TIMER).attributes["duration"] == 5400
    assert hass.states.get(SUI_TIMER).attributes["token_amount"] == 5
    assert state(hass, "income_today_in_usdc") == 8
    assert state(hass, "income_today_in_sui") == 0
    assert state(hass, "income_today_in_euro") == pytest.approx(7.2)
    assert hass.states.get("binary_sensor.sui_wallet_incoming_transaction").state
    last = hass.states.get("sensor.sui_wallet_last_incoming_transaction")
    assert (float(last.state), last.attributes["unit_of_measurement"]) == (5, "USDC")
    assert last.attributes["explorer_url"] == "https://suiscan.xyz/mainnet/tx/P3"
    # The unit follows the coin.
    pay_sui(sui, "P4", 2)
    await poll(hass, freezer)
    last = hass.states.get("sensor.sui_wallet_last_incoming_transaction")
    assert (float(last.state), last.attributes["unit_of_measurement"]) == (2, "SUI")
    assert await hass.config_entries.async_reload(sui_entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, "income_today_in_usdc") == 8
    assert state(hass, "last_incoming_transaction") == 2


async def test_fake_usdc_is_ignored(hass, sui, sui_entry, freezer):
    await setup(hass, sui_entry)
    await fill(hass, sui_entry, item("Kaffee", 1, "USDC"))
    for number, coin in enumerate(
        (
            "0x5::usdc::USDC",
            USDC.replace("::usdc::", "::fake::"),
            USDC.replace("0xdba", "0x1dba"),
            USDC + "X",
        )
    ):
        pay_usdc(sui, f"F{number}", 1, coin=coin)
    await poll(hass, freezer)
    assert sui_entry.runtime_data.last_update_success
    assert hass.states.get(SUI_PURCHASE).state == "unknown"
    assert state(hass, "income_today_in_usdc") == 0


@pytest.mark.parametrize(
    ("currency", "seconds"), [("sui", None), ("usd", 200), ("eur", 180)]
)
async def test_unlisted_usdc(hass, sui, sui_entry, freezer, currency, seconds):
    """A rate in SUI says nothing about USDC, one in euro or dollar does."""
    options(hass, sui_entry, rate_currency=currency, time_per_iota=100)
    await setup(hass, sui_entry)
    pay_usdc(sui, "P1", 2)
    await poll(hass, freezer)
    assert hass.states.get(SUI_TIMER).attributes.get("duration") == seconds


async def test_both_coins_in_one_transaction(hass, sui, sui_entry, freezer):
    await setup(hass, sui_entry)
    await fill(hass, sui_entry, item("A", 1, "SUI"), item("B", 1, "USDC"))
    events = async_capture_events(hass, "state_changed")
    pay_sui(sui, "P1", 0, changes=[(ME, SUI, 10**9), (ME, USDC, 10**6)])
    await poll(hass, freezer)
    await poll(hass, freezer)
    seen = [
        e.data["new_state"].attributes["event_type"]
        for e in events
        if e.data["entity_id"] == SUI_PURCHASE
    ]
    assert seen == ["A", "B"]


async def test_missing_price(hass, sui, sui_entry, price, freezer):
    """A listed timer needs no price; the others wait for that of their coin."""
    options(
        hass,
        sui_entry,
        rate_currency="usd",
        time_per_iota=100,
        timer_mode="parallel",
        unlisted_payments="timer",
    )
    now = int(dt_util.utcnow().timestamp())
    price.body = {"sui": {"eur": 0.5, "usd": 0.6, "last_updated_at": now}}
    await setup(hass, sui_entry)
    await fill(hass, sui_entry, item("Waschmaschine", 5, "USDC", 90))
    pay_usdc(sui, "P1", 5, ago=9)
    pay_usdc(sui, "P2", 2, ago=8)
    pay_sui(sui, "P3", 1, ago=7)
    await poll(hass, freezer)
    name = "binary_sensor.sui_wallet_timer_{}"
    durations = [
        hass.states.get(name.format(n)).attributes.get("duration") for n in (1, 2, 3)
    ]
    assert durations == [5400, 60, None]
    assert state(hass, "income_today_in_dollar") == 0.6
    assert await hass.config_entries.async_reload(sui_entry.entry_id)
    price.body = None
    await poll(hass, freezer, 301)
    await poll(hass, freezer)
    assert state(hass, "income_today_in_dollar") == pytest.approx(7.6)
    freezer.tick(timedelta(seconds=1))
    started = [
        hass.states.get(name.format(n)).attributes.get("duration") for n in (2, 3)
    ]
    assert 200 in started


async def test_update_from_0_7(hass, sui, sui_entry, freezer):
    """Old data is read, and USDC received before the update is no new payment."""
    await setup(hass, sui_entry)
    pay_sui(sui, "OLD", 1, ago=30)
    await poll(hass, freezer)
    pay_usdc(sui, "BEFORE", 3, ago=120)
    assert await hass.config_entries.async_unload(sui_entry.entry_id)
    store: Store = wallet_store(hass, sui_entry.entry_id)
    stored = await store.async_load()
    for progress in stored["progress"].values():
        del progress["token_baseline"]
        if progress["last"]:
            del progress["last"]["coin"]
    for totals in stored["income"].values():
        del totals["token"]
    del stored["last_purchase"]
    stored["timers"] = [None] * 10
    stored["waiting"] = ["7"]
    stored["unvalued"] = [[dt_util.utcnow().isoformat(), "7"]]
    await store.async_save(stored)
    await setup(hass, sui_entry)
    await poll(hass, freezer)
    assert state(hass, "income_today_in_usdc") == 0
    assert state(hass, "last_incoming_transaction") == 1
    assert state(hass, "income_today_in_euro") == 0.5 + 3.5
    pay_usdc(sui, "AFTER", 4)
    await poll(hass, freezer)
    assert state(hass, "income_today_in_usdc") == 4


async def test_every_item_has_a_qr_code(hass, sui, sui_entry, hass_client):
    hass.config.language = "de"
    await setup(hass, sui_entry)
    coffee = item("Kaffee ☕", 0.5, "USDC") | {"description": " Mit  Milch "}
    await fill(hass, sui_entry, coffee, item("Wallbox", 1, "SUI", 15))
    registry = er.async_get(hass)

    def codes():
        return {
            e.original_name: e.entity_id
            for e in er.async_entries_for_config_entry(registry, sui_entry.entry_id)
            if e.translation_key == "item_qr_code"
        }

    assert list(codes()) == ["QR-Code Kaffee ☕", "QR-Code Wallbox"]
    code = codes()["QR-Code Kaffee ☕"]
    attributes = hass.states.get(code).attributes
    assert attributes["description"] == "Mit Milch"
    assert (attributes["amount"], attributes["coin"]) == (0.5, "USDC")
    assert attributes["network"] == "Sui"
    pictures = [await fetch(hass_client, entity_id) for entity_id in codes().values()]
    assert pictures[0] != pictures[1]
    for png in pictures:
        picture = Image.open(BytesIO(png)).convert("L")
        assert [c.text for c in zxingcpp.read_barcodes(picture)] == [ME]

    # The entity stays when the item changes, but the picture does not.
    first, second = sui_entry.subentries
    before = hass.states.get(code).state
    await submit(hass, sui_entry, item("Tee", 1.5, "USDC"), first)
    assert codes()["QR-Code Tee"] == code
    assert hass.states.get(code).state != before
    assert hass.states.get(code).attributes["description"] is None
    assert await fetch(hass_client, code) != pictures[0]
    # Two prices for the same name can be told apart.
    await fill(hass, sui_entry, item("Tee", 2, "SUI"))
    assert set(codes()) == {
        "QR-Code Tee (1,5 USDC)",
        "QR-Code Tee (2 SUI)",
        "QR-Code Wallbox",
    }
    hass.config_entries.async_remove_subentry(sui_entry, second)
    await hass.async_block_till_done()
    assert "QR-Code Wallbox" not in codes()
    assert len(codes()) == 2
    assert hass.states.get("image.sui_wallet_qr_code_zum_bezahlen")


@pytest.mark.parametrize(
    ("description", "error"),
    [("x" * 101, "description_too_long"), ("Mit 🥛", "invalid_description")],
)
async def test_description_must_fit(hass, node, entry, description, error):
    await setup(hass, entry)
    result = await submit(hass, entry, item("Kaffee", 1) | {"description": description})
    assert result["errors"] == {"description": error}


@pytest.mark.parametrize("description", ["", "Kurz", "W" * 100, "lang " * 20])
def test_captions_do_not_touch_the_code(description):
    png = draw(
        ME, "W" * 60, "Netzwerk: Sui", description=description.strip(), price="9" * 25
    )
    picture = Image.open(BytesIO(png)).convert("L")
    inner = ImageChops.invert(picture).getbbox()
    assert min(inner[0], inner[1]) >= 20
    assert picture.width - inner[2] >= 20 <= picture.height - inner[3]
    assert [c.text for c in zxingcpp.read_barcodes(picture)] == [ME]
