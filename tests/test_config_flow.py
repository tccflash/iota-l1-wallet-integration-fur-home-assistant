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
