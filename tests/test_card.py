"""The dashboard card: its file and what it is told."""

from pathlib import Path
import re

from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
import pytest

from custom_components.wallet2home.const import DOMAIN

from .conftest import ME
from .test_controls import PAUSE, START, STOP, call, press
from .test_init import poll, setup
from .test_items import fill, item, submit
from .test_timers import options, pay

CARD = (
    Path(__file__).parent.parent
    / "custom_components/wallet2home/frontend/wallet2home-card.js"
)


def device_of(hass, entry):
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return device.id


class Viewer:
    """A card on a dashboard."""

    def __init__(self, client):
        self.client = client

    async def open(self, *devices):
        await self.client.send_json_auto_id(
            {"type": "wallet2home/subscribe", "devices": list(devices)}
        )
        assert (await self.client.receive_json())["success"]
        return await self.next()

    async def next(self):
        return (await self.client.receive_json())["event"]["wallets"]

    async def is_quiet(self):
        """Return whether nothing was sent before the answer to this."""
        await self.client.send_json_auto_id({"type": "ping"})
        return (await self.client.receive_json())["type"] == "pong"


async def view(hass, hass_ws_client, *entries, **kwargs):
    viewer = Viewer(await hass_ws_client(hass, **kwargs))
    return viewer, await viewer.open(*(device_of(hass, entry) for entry in entries))


async def test_file_is_loaded_by_the_dashboard(hass, node, entry, hass_client_no_auth):
    await setup(hass, entry)
    (url,) = [u for u in hass.data[DATA_EXTRA_MODULE_URL].urls if DOMAIN in u]
    assert re.fullmatch(r"/wallet2home/wallet2home-card\.js\?v=\d+\.\d+\.\d+", url)
    response = await (await hass_client_no_auth()).get(url)
    assert response.status == 200
    assert "javascript" in response.headers["Content-Type"]
    assert await response.text() == CARD.read_text("utf-8")


def test_texts_in_all_languages():
    script = CARD.read_text("utf-8")
    german, english = re.findall(r"^  (?:de|en): {\n(.*?)^  },", script, re.M | re.S)
    keys = [
        re.findall(r"(?:^    |, )(\w+): \"", part, re.M) for part in (german, english)
    ]
    assert keys[0] == keys[1]
    fields = [re.findall(r"{\w+}", part) for part in (german, english)]
    assert sorted(fields[0]) == sorted(fields[1])


async def test_what_a_visitor_sees(
    hass, node, entry, hass_ws_client, hass_read_only_access_token
):
    await setup(hass, entry)
    await fill(
        hass,
        entry,
        item("Kaffee", 2)
        | {"icon": "mdi:coffee", "description": "Groß", "max_quantity": 3},
        item("Wallbox", 0.5, minutes=15),
    )
    # No administrator is needed.
    _, (wallet,) = await view(
        hass, hass_ws_client, entry, access_token=hass_read_only_access_token
    )
    first, second = entry.subentries
    assert wallet.pop("qr_code").startswith("data:image/svg+xml")
    assert wallet == {
        "name": "Wallet",
        "loaded": True,
        "online": True,
        "paused": False,
        "network": "IOTA",
        "coin": "IOTA",
        "address": ME,
        "items": [
            {
                "id": first,
                "name": "Kaffee",
                "description": "Groß",
                "icon": "mdi:coffee",
                "amount": 2.0,
                "coin": "IOTA",
                "price": None,
                "currency": None,
                "seconds": None,
                "max_quantity": 3,
            },
            {
                "id": second,
                "name": "Wallbox",
                "description": "",
                "icon": "",
                "amount": 0.5,
                "coin": "IOTA",
                "price": None,
                "currency": None,
                "seconds": 900.0,
                "max_quantity": 1,
            },
        ],
        "rate": None,
        "timers": [],
        "payments": [],
    }


async def look(hass, freezer):
    """Read the wallet again, soon enough to keep the connection alive."""
    await poll(hass, freezer, seconds=11)


async def test_payments(hass, node, entry, freezer, hass_ws_client):
    options(hass, entry, scan_interval=10)
    await setup(hass, entry)
    await fill(hass, entry, item("Kaffee", 2), item("Wallbox", 0.5, minutes=15))
    viewer, _ = await view(hass, hass_ws_client, entry)
    await look(hass, freezer)
    assert await viewer.is_quiet()

    pay(node, "P1", 2)
    await look(hass, freezer)
    (wallet,) = await viewer.next()
    coffee = {
        "id": "P1 IOTA",
        "name": "Kaffee",
        "quantity": 1,
        "amount": 2.0,
        "coin": "IOTA",
        "paused": False,
        "fixed": True,
        "card": None,
    }
    noticed = wallet["payments"][0].pop("noticed")
    assert noticed == pytest.approx(dt_util.utcnow().timestamp())
    assert wallet["payments"] == [coffee]
    assert wallet["timers"] == []

    pay(node, "P2", 0.5)
    pay(node, "P3", 7, ago=4)
    await look(hass, freezer)
    (wallet,) = await viewer.next()
    assert [(p["name"], p["fixed"]) for p in wallet["payments"]] == [
        ("Kaffee", True),
        ("Wallbox", False),
        (None, False),
    ]
    (timer,) = wallet["timers"]
    assert (timer["index"], timer["name"], timer["seconds"]) == (0, "Timer 1", 900)
    # They stay for a card that was away, but not forever.
    for number in range(4, 14):
        pay(node, f"P{number}", 2, ago=20 - number)
    await look(hass, freezer)
    (wallet,) = await viewer.next()
    assert [p["id"] for p in wallet["payments"]] == [f"P{n} IOTA" for n in range(4, 14)]


async def test_controls_and_outage(hass, node, entry, freezer, hass_ws_client):
    options(hass, entry, scan_interval=10)
    await setup(hass, entry)
    viewer, (wallet,) = await view(hass, hass_ws_client, entry)
    assert wallet["rate"] == {
        "amount": 1,
        "currency": "IOTA",
        "time": 1,
        "unit": "s",
        "minimum": 0,
    }
    await press(hass, START)
    assert (await viewer.next())[0]["timers"][0]["seconds"] == 600
    await press(hass, STOP)
    assert (await viewer.next())[0]["timers"] == []
    await call(hass, "switch", "turn_on", PAUSE)
    assert (await viewer.next())[0]["paused"] is True
    node.failing.add("iotax_getBalance")
    await look(hass, freezer)
    assert (await viewer.next())[0]["online"] is False


async def test_follows_a_wallet_that_is_loaded_again(
    hass, node, entry, freezer, hass_ws_client
):
    options(hass, entry, scan_interval=10)
    await setup(hass, entry)
    viewer, _ = await view(hass, hass_ws_client, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert await viewer.next() == [{"name": "Wallet", "loaded": False}]
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert (await viewer.next())[0]["loaded"] is True

    await submit(hass, entry, item("Kaffee", 2))
    wallets = await viewer.next()
    while not wallets[0]["loaded"] or not wallets[0]["items"]:
        wallets = await viewer.next()
    pay(node, "P1", 2)
    await look(hass, freezer)
    assert (await viewer.next())[0]["payments"][0]["name"] == "Kaffee"

    listeners = len(entry.runtime_data._listeners)
    await viewer.client.send_json_auto_id(
        {"type": "unsubscribe_events", "subscription": 1}
    )
    assert (await viewer.client.receive_json())["success"]
    assert len(entry.runtime_data._listeners) == listeners - 1


async def test_several_wallets_and_a_removed_one(
    hass, node, entry, sui, sui_entry, hass_ws_client
):
    await setup(hass, entry)
    if sui_entry.state.name != "LOADED":
        await setup(hass, sui_entry)
    options(hass, entry, qr_name="Kaffee-Ecke", rate_currency="eur", rate_amount=0.1)
    await hass.async_block_till_done()
    viewer, wallets = await view(hass, hass_ws_client, entry, sui_entry)
    assert [(w["name"], w["network"]) for w in wallets] == [
        ("Kaffee-Ecke", "IOTA"),
        (sui_entry.title, "Sui"),
    ]
    assert wallets[0]["rate"]["currency"] == "EUR"
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    while wallets[0]:
        wallets = await viewer.next()
    assert wallets[1]["loaded"] is True


async def test_names_for_the_editor(hass, node, entry, hass_ws_client):
    await setup(hass, entry)
    await fill(hass, entry, item("Wallbox", 5), item("Kaffee", 2), item("Kaffee", 3))
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "wallet2home/item_names"})
    assert (await client.receive_json())["result"] == ["Kaffee", "Wallbox"]
