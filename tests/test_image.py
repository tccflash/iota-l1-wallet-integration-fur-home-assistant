"""QR code."""

from http import HTTPStatus
from io import BytesIO

from PIL import Image
import zxingcpp

from .conftest import ME
from .test_init import setup

QR_CODE = "image.wallet_payment_qr_code"


async def test_shows_exactly_the_address(hass, node, entry, hass_client):
    await setup(hass, entry)
    client = await hass_client()
    response = await client.get(f"/api/image_proxy/{QR_CODE}")
    assert response.status == HTTPStatus.OK
    assert response.content_type == "image/png"
    picture = Image.open(BytesIO(await response.read())).convert("L")
    assert picture.width == picture.height >= 800
    assert [code.text for code in zxingcpp.read_barcodes(picture)] == [ME]
    assert hass.states.get(QR_CODE).attributes["address"] == ME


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
