"""Sui wallets."""

from datetime import timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
import pytest

from .conftest import ME, OTHER, SUI, USDC, sui_tx
from .test_init import poll, setup
from .test_timers import options, pay, timer

BALANCE = "sensor.sui_wallet_balance"
OUT = "sensor.sui_wallet_last_outgoing_transaction"
IN = "sensor.sui_wallet_last_incoming_transaction"
TIMER = "binary_sensor.sui_wallet_timer_1"
EVENT = "event.sui_wallet_payment"


def pay_sui(sui, digest, amount, *, ago=5, **kwargs):
    units = int(amount * 10**9)
    when = (dt_util.utcnow() - timedelta(seconds=ago)).isoformat()
    changes = kwargs.pop("changes", [(OTHER, SUI, -units), (ME, SUI, units)])
    sui.transactions.insert(0, sui_tx(digest, OTHER, changes, when=when, **kwargs))


async def test_values(hass, sui, sui_entry):
    sui.stakes = [(2_000_000_000, 99), (1_000_000_000, 100), (500_000_000, 101)]
    sui.transactions = [
        sui_tx("O1", ME, [(ME, SUI, -2_501_000_000), (OTHER, SUI, 2_500_000_000)]),
        sui_tx("I1", OTHER, [(OTHER, SUI, -760_000_000), (ME, SUI, 750_000_000)]),
    ]
    await setup(hass, sui_entry)
    balance = hass.states.get(BALANCE)
    assert balance.state == "7"
    assert balance.attributes["unit_of_measurement"] == "SUI"
    staked = hass.states.get("sensor.sui_wallet_staked_balance")
    assert float(staked.state) == 3.5
    assert (staked.attributes["active"], staked.attributes["pending"]) == (3, 0.5)
    # Not known, so not shown as zero.
    assert "estimated_reward" not in staked.attributes
    out = hass.states.get(OUT)
    assert float(out.state) == 2.5
    assert out.attributes["fee"] == 0.001
    assert out.attributes["counterparties"] == [OTHER]
    assert out.attributes["is_stake"] is False
    assert out.attributes["explorer_url"] == "https://suiscan.xyz/mainnet/tx/O1"
    assert float(hass.states.get(IN).state) == 0.75
    price = hass.states.get("sensor.sui_wallet_sui_price_in_euro")
    assert float(price.state) == 0.5
    assert price.attributes["unit_of_measurement"] == "EUR/SUI"
    assert float(hass.states.get("sensor.sui_wallet_value_in_euro").state) == 5.25
    assert hass.states.get("sensor.sui_wallet_income_today_in_sui")


async def test_payment(hass, sui, sui_entry, freezer):
    options(hass, sui_entry, rate_currency="eur", rate_amount=0.5, time_per_iota=60)
    await setup(hass, sui_entry)
    pay_sui(sui, "P1", 2)
    await poll(hass, freezer)
    await poll(hass, freezer, 10)
    assert hass.states.get(TIMER).state == "on"
    assert hass.states.get(TIMER).attributes["duration"] == 120
    event = hass.states.get(EVENT).attributes
    assert (event["amount"], event["coin"], event["value_eur"]) == (2, "SUI", 1)
    assert float(hass.states.get("sensor.sui_wallet_income_today_in_sui").state) == 2


async def test_no_payments(hass, sui, sui_entry, freezer):
    """Neither other coins, own transactions, refunds nor the network itself."""
    await setup(hass, sui_entry)
    pay_sui(sui, "TOKEN", 1, changes=[(ME, "0x5::sui::SUI", 10**12)])
    pay_sui(sui, "SPONSORED", 1, changes=[(ME, SUI, -1_000_000)], sponsor=ME)
    pay_sui(sui, "SHARED", 1, changes=[(None, SUI, 10**9)])
    now = dt_util.utcnow().isoformat()
    sui.transactions.insert(0, sui_tx("SYSTEM", None, [(ME, SUI, 10**9)], when=now))
    sui.transactions.insert(0, sui_tx("UNSTAKE", ME, [(ME, SUI, 10**9)], when=now))
    await poll(hass, freezer)
    assert sui_entry.runtime_data.last_update_success
    assert hass.states.get(IN).state == "unknown"
    assert hass.states.get(OUT).state == "unknown"
    assert hass.states.get(TIMER).state == "off"


async def test_stake_is_marked(hass, sui, sui_entry):
    sui.transactions = [
        sui_tx(
            "S",
            ME,
            [(ME, SUI, -(10**9) - 1_000_000)],
            calls=[("sui_system", "request_add_stake")],
        )
    ]
    await setup(hass, sui_entry)
    assert hass.states.get(OUT).attributes["is_stake"] is True


async def test_payment_among_many_recipients(hass, sui, sui_entry, freezer):
    await setup(hass, sui_entry)
    changes = [(f"0x{n:064x}", SUI, 5) for n in range(1, 121)] + [(ME, SUI, 10**9)]
    pay_sui(sui, "MANY", 1, changes=changes)
    await poll(hass, freezer)
    assert float(hass.states.get(IN).state) == 1


async def test_many_payments_and_stakes(hass, sui, sui_entry, freezer):
    await setup(hass, sui_entry)
    sui.stakes = [(10**9, 1)] * 120
    for number in range(45):
        pay_sui(sui, f"P{number}", 1, ago=50 - number)
    await poll(hass, freezer)
    assert hass.states.get(TIMER).attributes["amount"] == 45
    assert float(hass.states.get("sensor.sui_wallet_staked_balance").state) == 120


@pytest.mark.parametrize("query", ["Balance", "Stakes", "Transactions"])
async def test_node_error_loses_no_payment(hass, sui, sui_entry, freezer, query):
    await setup(hass, sui_entry)
    pay_sui(sui, "P1", 1)
    sui.failing = {query}
    await poll(hass, freezer)
    assert hass.states.get(BALANCE).state == "unavailable"
    sui.failing = set()
    await poll(hass, freezer)
    assert hass.states.get(BALANCE).state == "7"
    assert hass.states.get(TIMER).attributes["amount"] == 1


async def test_incomplete_transaction_is_read_again(hass, sui, sui_entry, freezer):
    await setup(hass, sui_entry)
    pay_sui(sui, "P1", 1)
    effects = sui.transactions[0]["effects"]
    changes, effects["balanceChanges"] = effects["balanceChanges"], None
    await poll(hass, freezer)
    assert not sui_entry.runtime_data.last_update_success
    effects["balanceChanges"] = changes
    await poll(hass, freezer)
    assert float(hass.states.get(IN).state) == 1


async def test_networks_do_not_affect_each_other(
    hass, node, sui, entry, sui_entry, price, freezer
):
    """Same address on both networks, and one of them down."""
    await setup(hass, entry)
    assert sui_entry.state is ConfigEntryState.LOADED
    entities = er.async_get(hass)
    ids = [
        {e.unique_id for e in er.async_entries_for_config_entry(entities, i.entry_id)}
        for i in (entry, sui_entry)
    ]
    assert (len(ids[0]), len(ids[1])) == (47, 51)
    assert f"{ME}_balance" in ids[0]
    assert f"sui_{ME}_balance" in ids[1]
    devices = dr.async_get(hass)
    assert (
        dr.async_entries_for_config_entry(devices, sui_entry.entry_id)[0].manufacturer
        == "Sui"
    )
    assert price.requests == 1

    sui.failing = {"Balance"}
    pay(node, "P1", 3)
    await poll(hass, freezer)
    assert hass.states.get(BALANCE).state == "unavailable"
    assert timer(hass).attributes["amount"] == 3
    assert hass.states.get(TIMER).state == "off"
    sui.failing, node.failing = set(), {"iotax_getBalance"}
    pay_sui(sui, "P2", 4)
    await poll(hass, freezer)
    assert hass.states.get(TIMER).attributes["amount"] == 4
    assert hass.states.get("sensor.wallet_balance").state == "unavailable"


async def test_missing_price_of_one_coin(hass, node, sui, entry, sui_entry, price):
    now = int(dt_util.utcnow().timestamp())
    price.body = {"iota": {"eur": 0.02, "usd": 0.025, "last_updated_at": now}}
    await setup(hass, entry)
    assert hass.states.get("sensor.wallet_iota_price_in_euro").state == "0.02"
    state = hass.states.get("sensor.sui_wallet_sui_price_in_euro")
    assert state.state == "unavailable"


@pytest.mark.parametrize("token", [USDC, "0x5::x::X"])
async def test_swap(hass, sui, sui_entry, freezer, token):
    await setup(hass, sui_entry)
    now = dt_util.utcnow().isoformat()
    back = [(ME, SUI, 10**9), (ME, token, -900_000)]
    sui.transactions.insert(0, sui_tx("BACK", ME, back, when=now))
    await poll(hass, freezer)
    assert hass.states.get(OUT).state == "unknown"

    swap = [(ME, SUI, -(10**9) - 1_000_000), (ME, token, 900_000)]
    now = dt_util.utcnow().isoformat()
    sui.transactions.insert(0, sui_tx("SWAP", ME, swap, when=now))
    await poll(hass, freezer)
    assert float(hass.states.get(OUT).state) == 1
    assert hass.states.get(OUT).attributes["is_swap"] is True
    assert hass.states.get(IN).state == "unknown"
    assert hass.states.get(EVENT).state == "unknown"
    assert hass.states.get(TIMER).state == "off"
