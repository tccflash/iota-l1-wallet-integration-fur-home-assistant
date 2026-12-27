"""Config and options flow."""

from homeassistant.data_entry_flow import FlowResultType
import pytest

from custom_components.iotappuhass.const import (
    DEFAULT_NODE_URL,
    DEFAULT_TIMER_NAMES,
    DOMAIN,
)

from .conftest import ME


async def submit(hass, **data):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(result["flow_id"], data)


async def test_create(hass, node):
    result = await submit(hass, address=f"  {ME.upper().replace('0X', '0x')} ")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"address": ME}
    assert result["title"] == "IOTAppuHASS 0xa1a1…a1a1"
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("address", "error"),
    [
        ("hello", "invalid_address"),
        (ME[:-1], "invalid_address"),
        (
            "iota1qpszqzadsym6wpppd6z037dvlejmjuke7s24hm95s9fg9vpua7vluaw60xu",
            "legacy_address",
        ),
        ("0x" + "Ab" * 20, "evm_address"),
    ],
)
async def test_bad_address(hass, node, address, error):
    result = await submit(hass, address=address)
    assert result["errors"] == {"address": error}


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("wallet.iota", "wallet.iota"),
        ("  @Wallet ", "wallet.iota"),
        ("Kasse.my-shop.IOTA", "kasse.my-shop.iota"),
        ("kasse@my-shop", "kasse.my-shop.iota"),
    ],
)
async def test_iota_name(hass, node, text, name):
    node.names = {name: ME}
    result = await submit(hass, address=text)
    assert result["step_id"] == "confirm"
    assert result["description_placeholders"] == {"iota_name": name, "address": ME}
    assert not hass.config_entries.async_entries(DOMAIN)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert (result["title"], result["data"]) == (name, {"address": ME})
    await hass.async_block_till_done()


async def test_iota_name_with_own_title(hass, node):
    node.names = {"wallet.iota": ME}
    result = await submit(hass, address="@wallet", name=" Spar ")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["title"] == "Spar"
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("text", "error"),
    [
        ("unknown.iota", "name_not_found"),
        ("empty.iota", "name_without_address"),
        ("bad name.iota", "invalid_name"),
        ("-bad.iota", "invalid_name"),
        ("müller.iota", "invalid_name"),
        (".iota", "invalid_name"),
        ("@", "invalid_name"),
        ("a@b@c", "invalid_name"),
        ("someone@example.com", "invalid_name"),
        ("a" * 64 + ".iota", "invalid_name"),
        (".".join(["a" * 60] * 4) + ".iota", "invalid_name"),
    ],
)
async def test_bad_iota_name(hass, node, text, error):
    node.names = {"empty.iota": None}
    result = await submit(hass, address=text)
    assert result["errors"] == {"address": error}


@pytest.mark.parametrize("target", ["0x12", 5])
async def test_iota_name_with_unusable_answer(hass, node, target):
    node.names = {"wallet.iota": target}
    result = await submit(hass, address="wallet.iota")
    assert result["errors"] == {"base": "cannot_connect"}


async def test_iota_name_node_down(hass, node):
    node.failing = {"iotax_iotaNamesLookup"}
    result = await submit(hass, address="wallet.iota")
    assert result["errors"] == {"base": "cannot_connect"}


async def test_iota_name_of_known_wallet(hass, node, entry):
    node.names = {"wallet.iota": ME}
    result = await submit(hass, address="wallet.iota")
    assert result["reason"] == "already_configured"


async def test_cannot_connect_then_recover(hass, node):
    node.failing = {"iotax_getBalance"}
    result = await submit(hass, address=ME, name="Spar")
    assert result["errors"] == {"base": "cannot_connect"}
    node.failing = set()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"address": ME, "name": "Spar"}
    )
    assert result["title"] == "Spar"
    await hass.async_block_till_done()


async def test_duplicate(hass, node, entry):
    result = await submit(hass, address=ME)
    assert result["reason"] == "already_configured"


async def test_options(hass, node, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    names = DEFAULT_TIMER_NAMES | {"timer_1": " Wallbox "}
    good = {
        "rate_amount": 0.1,
        "rate_currency": "eur",
        "time_per_iota": 500,
        "time_unit": "ms",
        "minimum_amount": 0,
        "timer_mode": "parallel",
        "timer_names": names,
        "scan_interval": 120,
        "incoming_hold": 600,
        "node_url": DEFAULT_NODE_URL,
    }
    for change, errors in (
        ({"node_url": "nonsense"}, {"node_url": "invalid_url"}),
        (
            {"timer_names": names | {"timer_2": "wallbox"}},
            {"base": "invalid_timer_names"},
        ),
        ({"timer_names": names | {"timer_2": " "}}, {"base": "invalid_timer_names"}),
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], good | change
        )
        assert result["errors"] == errors
    result = await hass.config_entries.options.async_configure(result["flow_id"], good)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.update_interval.total_seconds() == 120
    # The entity ID stays, only the name changes.
    state = hass.states.get("binary_sensor.wallet_timer_1")
    assert state.attributes["friendly_name"] == "Wallet Wallbox"
