"""Entities, transaction detection and error handling."""

from datetime import timedelta

import aiohttp
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.wallet2home.const import DOMAIN
from custom_components.wallet2home.coordinator import Progress

from .conftest import IOTA, ME, OTHER, tx

BALANCE = "sensor.wallet_balance"
STAKED = "sensor.wallet_staked_balance"
OUT = "sensor.wallet_last_outgoing_transaction"
IN = "sensor.wallet_last_incoming_transaction"
FLAG = "binary_sensor.wallet_incoming_transaction"


async def setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def poll(hass, freezer, seconds=61):
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


def received(digest, nanos, **kwargs):
    return tx(digest, OTHER, [(OTHER, IOTA, -nanos), (ME, IOTA, nanos)], **kwargs)


async def test_values(hass, node, entry):
    node.stakes = [
        {
            "stakes": [
                {
                    "principal": "5000000000",
                    "status": "Active",
                    "estimatedReward": "7000000",
                },
                {"principal": "2000000000", "status": "Pending"},
                {"principal": "9000000000", "status": "Unstaked"},
            ]
        }
    ]
    node.timelocked = [
        {
            "stakes": [
                {"principal": "3000000000", "status": "Active", "estimatedReward": "0"}
            ]
        }
    ]
    node.outgoing = [
        tx("O1", ME, [(ME, IOTA, -2_501_000_000), (OTHER, IOTA, 2_500_000_000)])
    ]
    node.incoming = [received("I1", 750_000_000)]
    await setup(hass, entry)

    assert hass.states.get(BALANCE).state == "1234.567890123"
    assert hass.states.get(BALANCE).attributes["unit_of_measurement"] == "IOTA"
    staked = hass.states.get(STAKED)
    assert float(staked.state) == 10
    assert staked.attributes["pending"] == 2
    assert staked.attributes["timelocked"] == 3
    out = hass.states.get(OUT)
    assert float(out.state) == 2.5
    assert out.attributes["fee"] == 0.001
    assert out.attributes["counterparties"] == [OTHER]
    assert out.attributes["is_stake"] is False
    assert float(hass.states.get(IN).state) == 0.75
    # An old payment must not raise the flag when Home Assistant starts.
    assert hass.states.get(FLAG).state == "off"


async def test_empty_wallet(hass, node, entry):
    node.balance = "0"
    await setup(hass, entry)
    assert float(hass.states.get(BALANCE).state) == 0
    assert hass.states.get(OUT).state == "unknown"
    assert hass.states.get(IN).state == "unknown"
    assert hass.states.get(FLAG).state == "off"


async def test_incoming_flag_turns_on_and_off(hass, node, entry, freezer):
    await setup(hass, entry)
    node.incoming = [received("I1", 1_000_000_000)]
    await poll(hass, freezer)
    assert hass.states.get(FLAG).state == "on"
    await poll(hass, freezer, 200)
    assert hass.states.get(FLAG).state == "on"
    await poll(hass, freezer, 101)
    assert hass.states.get(FLAG).state == "off"


async def test_second_payment_extends_flag(hass, node, entry, freezer):
    await setup(hass, entry)
    node.incoming = [received("I1", 1_000_000_000)]
    await poll(hass, freezer)
    node.incoming.insert(0, received("I2", 1_000_000_000))
    await poll(hass, freezer, 200)
    await poll(hass, freezer, 200)
    assert hass.states.get(FLAG).state == "on"
    assert hass.states.get(IN).attributes["digest"] == "I2"


async def test_recent_payment_during_restart(hass, node, entry):
    now = int(dt_util.utcnow().timestamp() * 1000)
    node.incoming = [received("I1", 1_000_000_000, when=now - 60_000)]
    await setup(hass, entry)
    assert hass.states.get(FLAG).state == "on"


async def test_irrelevant_transactions_are_skipped(hass, node, entry, freezer):
    """Own change, unstaking, other tokens and pure fees are no payments."""
    await setup(hass, entry)
    unstake = tx("U", ME, [(ME, IOTA, 5_000_000_000)])
    node.incoming = [
        tx("T", OTHER, [(ME, "0x9::x::X", 50)]),
        unstake,
        tx("C", ME, [(ME, IOTA, -2_000_000_000), (OTHER, IOTA, 1_999_000_000)]),
    ]
    node.outgoing = [unstake, tx("G", ME, [(ME, IOTA, -1_000_000)])]
    await poll(hass, freezer)
    assert hass.states.get(FLAG).state == "off"
    assert hass.states.get(IN).state == "unknown"
    assert hass.states.get(OUT).state == "unknown"


async def test_stake_is_marked(hass, node, entry):
    call = {"module": "iota_system", "function": "request_add_stake"}
    node.outgoing = [tx("S", ME, [(ME, IOTA, -10_001_000_000)], calls=[call])]
    await setup(hass, entry)
    assert float(hass.states.get(OUT).state) == 10
    assert hass.states.get(OUT).attributes["is_stake"] is True


async def test_paging_finds_older_payment_once(hass, node, entry, freezer):
    noise = [
        tx(f"N{i}", OTHER, [(ME, "0x9::x::X", 1)], when=1_700_000_000_000 - i * 300_000)
        for i in range(45)
    ]
    node.incoming = [*noise, received("I1", 4_000_000_000, when=1_600_000_000_000)]
    await setup(hass, entry)
    assert float(hass.states.get(IN).state) == 4
    # Later polls stop at the known newest transaction: one query per direction.
    node.queries = 0
    await poll(hass, freezer)
    assert node.queries == 2
    assert float(hass.states.get(IN).state) == 4
    assert hass.states.get(FLAG).state == "off"


async def test_payment_survives_partly_failed_update(hass, node, entry, freezer):
    await setup(hass, entry)
    node.incoming = [received("I1", 1_000_000_000)]
    node.failing = {"iotax_getStakes"}
    await poll(hass, freezer)
    assert hass.states.get(BALANCE).state == "unavailable"
    node.failing = set()
    await poll(hass, freezer)
    assert hass.states.get(FLAG).state == "on"
    assert float(hass.states.get(IN).state) == 1


async def test_retry_and_unload(hass, node, entry):
    node.failing = {"iotax_getBalance"}
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    node.failing = set()
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert entry.state is ConfigEntryState.LOADED
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_last_transactions_survive_pruning(hass, node, entry):
    node.outgoing = [
        tx("O1", ME, [(ME, IOTA, -2_501_000_000), (OTHER, IOTA, 2_500_000_000)])
    ]
    node.incoming = [received("I1", 1_000_000_000)]
    await setup(hass, entry)
    before = [hass.states.get(e) for e in (OUT, IN)]
    node.outgoing = node.incoming = []
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    after = [hass.states.get(e) for e in (OUT, IN)]
    assert [(s.state, s.attributes) for s in after] == [
        (s.state, s.attributes) for s in before
    ]
    assert hass.states.get(FLAG).state == "off"


async def test_payment_while_home_assistant_was_down(hass, node, entry):
    await setup(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    node.incoming = [received("I1", 1_000_000_000)]  # long before now
    await setup(hass, entry)
    assert hass.states.get(FLAG).state == "on"


async def test_lagging_node_does_not_bring_back_old_payment(hass, node, entry):
    old, new = received("I1", 1), received("I2", 2, when=1_700_000_100_000)
    node.incoming = [new, old]
    await setup(hass, entry)
    node.incoming = [old]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(IN).attributes["digest"] == "I2"
    assert hass.states.get(FLAG).state == "off"


async def test_removal_deletes_stored_data(hass, node, entry, hass_storage):
    node.incoming = [received("I1", 1)]
    await setup(hass, entry)
    assert f"wallet2home.{entry.entry_id}" in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    assert f"wallet2home.{entry.entry_id}" not in hass_storage


async def test_sponsored_fee_rebate_is_no_payment(hass, node, entry):
    """Seen on mainnet: the wallet pays the fee of others and gets a rebate."""
    rebate = tx("R", OTHER, [(ME, IOTA, 462_400)], fee=-462_400)
    rebate["transaction"]["data"]["gasData"]["owner"] = ME
    node.incoming = [rebate]
    await setup(hass, entry)
    assert hass.states.get(IN).state == "unknown"


async def test_existing_entities_get_new_precision(hass, node, entry):
    """Entities from before 0.5.1 switch from two to four decimals."""
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "sensor", DOMAIN, f"{ME}_balance", config_entry=entry
    )
    registry.async_update_entity_options(
        old.entity_id, "sensor", {"suggested_display_precision": 2}
    )
    await setup(hass, entry)
    options = registry.async_get(old.entity_id).options["sensor"]
    assert options["suggested_display_precision"] == 4


@pytest.mark.parametrize(
    "lost", [aiohttp.ServerDisconnectedError(), aiohttp.ClientOSError(104, "reset")]
)
async def test_connection_closed_while_idle(
    hass, node, entry, freezer, monkeypatch, lost
):
    """A lost connection is no outage, unless it stays that way."""
    await setup(hass, entry)
    result, left = node.result, 2

    def lose(name, params):
        nonlocal left
        if left:
            left -= 1
            raise lost
        return result(name, params)

    monkeypatch.setattr(node, "result", lose)
    await poll(hass, freezer)
    assert left == 0
    assert hass.states.get(BALANCE).state != "unavailable"
    left = 1000
    await poll(hass, freezer)
    assert hass.states.get(BALANCE).state == "unavailable"
    left = 0
    await poll(hass, freezer)
    assert hass.states.get(BALANCE).state != "unavailable"


async def test_swap(hass, node, entry, freezer):
    """The coins given away are outgoing. What the wallet gets is no payment."""
    await setup(hass, entry)
    token = "0x9::x::X"
    back = tx("B", ME, [(ME, IOTA, 5_000_000_000), (ME, token, -50)])
    other = tx("O", ME, [(ME, token, -50), (ME, "0x8::y::Y", 7)])
    node.incoming = [back, other]
    node.outgoing = [back, other]
    await poll(hass, freezer)
    assert hass.states.get(OUT).state == "unknown"

    swap = tx("S", ME, [(ME, IOTA, -2_001_000_000), (ME, token, 50)], when=NEWER)
    node.incoming.insert(0, swap)
    node.outgoing.insert(0, swap)
    await poll(hass, freezer)
    assert float(hass.states.get(OUT).state) == 2
    assert hass.states.get(OUT).attributes["is_swap"] is True
    assert hass.states.get(IN).state == "unknown"
    assert hass.states.get(FLAG).state == "off"


NEWER = 1_700_000_100_000


@pytest.mark.parametrize(
    "others",
    [
        [(OTHER, IOTA, 2_000_000_000)],
        # Someone else got the token, or it was sent along.
        [(OTHER, "0x9::x::X", 50)],
        [(ME, "0x9::x::X", -50), (OTHER, "0x9::x::X", 50)],
        [(ME, "0x9::x::X", 50), (ME, "0x9::x::X", -50)],
    ],
)
async def test_payment_is_no_swap(hass, node, entry, others):
    node.outgoing = [tx("S", ME, [(ME, IOTA, -2_001_000_000), *others])]
    await setup(hass, entry)
    assert float(hass.states.get(OUT).state) == 2
    assert hass.states.get(OUT).attributes["is_swap"] is False


async def test_transaction_stored_by_an_older_version():
    stored = {
        "digest": "S",
        "direction": "outgoing",
        "amount": "2",
        "coin": "IOTA",
        "timestamp": "2026-12-30T12:00:00+00:00",
        "counterparties": [],
        "fee": "0.001",
        "is_stake": False,
    }
    data = {"last": stored, "newest": None, "baseline": None, "handled": {}}
    assert Progress.from_json(data, "IOTA").last.is_swap is False
