"""Config and options flow."""

from homeassistant.data_entry_flow import FlowResultType
import pytest

from custom_components.wallet2home.const import (
    DEFAULT_TIMER_NAMES,
    DOMAIN,
)
from custom_components.wallet2home.networks import NETWORKS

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
    assert result["data"] == {"network": "iota", "address": ME}
    assert result["title"] == "IOTA 0xa1a1…a1a1"
    # One minute per coin. Wallets without options keep the second they always had.
    assert result["options"] == {"time_unit": "min"}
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
    assert result["description_placeholders"] == {
        "wallet_name": name,
        "network": "IOTA",
        "address": ME,
    }
    assert not hass.config_entries.async_entries(DOMAIN)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert (result["title"], result["data"]) == (
        name,
        {"network": "iota", "address": ME},
    )
    await hass.async_block_till_done()


async def test_iota_name_with_own_title(hass, node):
    node.names = {"wallet.iota": ME}
    result = await submit(hass, address="@wallet", name=" Spar ")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["title"] == "Spar"
    assert result["options"] == {"time_unit": "min"}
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
        "qr_name": "  Wallbox   Carport ",
        "scan_interval": 120,
        "incoming_hold": 600,
        "node_url": NETWORKS["iota"].node_url,
    }
    for change, errors in (
        ({"node_url": "nonsense"}, {"node_url": "invalid_url"}),
        (
            {"timer_names": names | {"timer_2": "wallbox"}},
            {"base": "invalid_timer_names"},
        ),
        ({"timer_names": names | {"timer_2": " "}}, {"base": "invalid_timer_names"}),
        ({"qr_name": "x" * 61}, {"qr_name": "qr_name_too_long"}),
        ({"qr_name": "Auto 🚗"}, {"qr_name": "invalid_qr_name"}),
    ):
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], good | change
        )
        assert result["errors"] == errors
    result = await hass.config_entries.options.async_configure(result["flow_id"], good)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.update_interval.total_seconds() == 120
    assert entry.options["qr_name"] == "Wallbox Carport"
    # The entity ID stays, only the name changes.
    state = hass.states.get("binary_sensor.wallet_timer_1")
    assert state.attributes["friendly_name"] == "Wallet Wallbox"


async def test_sui_address(hass, node, sui, entry):
    """The same address can be added for both networks, once each."""
    result = await submit(hass, network="sui", address=ME)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"network": "sui", "address": ME}
    assert result["title"] == "Sui 0xa1a1…a1a1"
    await hass.async_block_till_done()
    for network in ("iota", "sui"):
        result = await submit(hass, network=network, address=ME)
        assert result["reason"] == "already_configured"


@pytest.mark.parametrize("text", ["shop.sui", " @Shop "])
async def test_sui_name(hass, sui, text):
    sui.names = {"shop.sui": ME}
    result = await submit(hass, network="sui", address=text)
    assert result["description_placeholders"] == {
        "wallet_name": "shop.sui",
        "network": "Sui",
        "address": ME,
    }
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["data"] == {"network": "sui", "address": ME}
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("network", "text", "error"),
    [
        ("sui", "unknown.sui", {"address": "name_not_found"}),
        ("sui", "empty.sui", {"address": "name_without_address"}),
        ("sui", "short.sui", {"base": "cannot_connect"}),
        ("sui", "wallet.iota", {"address": "other_network"}),
        ("iota", "Shop.SUI ", {"address": "other_network"}),
        ("sui", "bad name.sui", {"address": "invalid_name"}),
    ],
)
async def test_bad_name_for_network(hass, node, sui, network, text, error):
    sui.names = {"empty.sui": None, "short.sui": "0x12"}
    result = await submit(hass, network=network, address=text)
    assert result["errors"] == error


async def test_sui_options(hass, sui, sui_entry):
    assert await hass.config_entries.async_setup(sui_entry.entry_id)
    result = await hass.config_entries.options.async_init(sui_entry.entry_id)
    defaults = result["data_schema"]({"timer_names": {}})
    assert defaults["rate_currency"] == "sui"
    assert defaults["node_url"] == NETWORKS["sui"].node_url
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], defaults
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
