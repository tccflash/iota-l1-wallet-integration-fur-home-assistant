"""QR code."""

from http import HTTPStatus
from io import BytesIO

from PIL import Image, ImageChops
import pytest
import zxingcpp

from custom_components.iotappuhass.qr import can_draw

from .conftest import ME
from .test_init import setup
from .test_timers import options

QR_CODE = "image.wallet_payment_qr_code"


async def fetch(hass_client, entity_id=QR_CODE):
    client = await hass_client()
    response = await client.get(f"/api/image_proxy/{entity_id}")
    assert response.status == HTTPStatus.OK
    return await response.read()


@pytest.mark.parametrize(
    "name", ["", "Kasse", "Wallbox Carport", "ÄÖÜ äöüß €", "W" * 60, "lang " * 12]
)
async def test_shows_exactly_the_address(hass, node, entry, hass_client, name):
    options(hass, entry, qr_name=name.strip())
    await setup(hass, entry)
    client = await hass_client()
    response = await client.get(f"/api/image_proxy/{QR_CODE}")
    assert response.status == HTTPStatus.OK
    assert response.content_type == "image/png"
    picture = Image.open(BytesIO(await response.read())).convert("L")
    assert picture.width >= 800
    # Nothing is cut off: the edge stays white.
    inner = ImageChops.invert(picture).getbbox()
    assert min(inner[0], inner[1]) >= 20
    assert picture.width - inner[2] >= 20 <= picture.height - inner[3]
    assert [code.text for code in zxingcpp.read_barcodes(picture)] == [ME]
    attributes = hass.states.get(QR_CODE).attributes
    assert attributes["address"] == ME
    assert attributes["network"] == "IOTA"
    assert attributes["qr_name"] == (name.strip() or None)


async def test_name_and_network_change_the_picture(
    hass, node, sui, entry, sui_entry, hass_client, freezer
):
    await setup(hass, entry)
    plain = await fetch(hass_client)
    other = "image.sui_wallet_payment_qr_code"
    assert hass.states.get(other).attributes["network"] == "Sui"
    # Same address, but the caption tells the networks apart.
    assert await fetch(hass_client, other) != plain
    before = hass.states.get(QR_CODE).state
    freezer.tick(60)
    options(hass, entry, qr_name="Kasse")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert await fetch(hass_client) != plain
    # Tells browsers to load it again.
    assert hass.states.get(QR_CODE).state != before


def test_characters():
    assert can_draw("Wallbox Straße 5 – 0,50 € „Süd“ Łódź")
    assert not can_draw("Auto 🚗")
    assert not can_draw("a\tb")


async def test_state_is_the_same_after_a_reload(hass, node, entry):
    await setup(hass, entry)
    before = hass.states.get(QR_CODE).state
    assert before not in ("unknown", "unavailable")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(QR_CODE).state == before


async def test_stays_available_without_node(hass, node, entry):
    await setup(hass, entry)
    node.failing.add("iotax_getBalance")
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("sensor.wallet_balance").state == "unavailable"
    assert hass.states.get(QR_CODE).state != "unavailable"
