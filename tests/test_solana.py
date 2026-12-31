"""Wallets on Solana."""

import asyncio
from datetime import timedelta

from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest

from custom_components.wallet2home import solana as module
from custom_components.wallet2home.solana import normalize_address, token_account

from .conftest import ME, SOL_ME, SOL_OTHER, XRP_ME, sol_tx
from .test_config_flow import submit
from .test_init import poll, setup
from .test_items import fill, item
from .test_timers import options

BALANCE = "sensor.solana_wallet_balance"
STAKED = "sensor.solana_wallet_staked_balance"
IN = "sensor.solana_wallet_last_incoming_transaction"
OUT = "sensor.solana_wallet_last_outgoing_transaction"
TIMER = "binary_sensor.solana_wallet_timer_1"
EVENT = "event.solana_wallet_payment"
PURCHASE = "sensor.solana_wallet_last_purchase"
STAKE_PROGRAM = "Stake11111111111111111111111111111111111111"
SOL = 10**9
USDC = 10**6


def add(solana, digest, signer=SOL_OTHER, sol=None, usdc=None, *, ago=5, **kwargs):
    when = int((dt_util.utcnow() - timedelta(seconds=ago)).timestamp())
    tx = sol_tx(digest, signer, sol, usdc, when=when, **kwargs)
    solana.transactions.insert(0, tx)


def pay_sol(solana, digest, amount, **kwargs):
    units = int(amount * SOL)
    add(solana, digest, sol={SOL_OTHER: -units, SOL_ME: units}, **kwargs)


def pay_usdc(solana, digest, amount, **kwargs):
    units = int(amount * USDC)
    add(solana, digest, usdc={SOL_OTHER: -units, SOL_ME: units}, **kwargs)


def value(hass, entity_id):
    return float(hass.states.get(entity_id).state)


async def test_values(hass, solana, sol_entry):
    solana.usdc = ["4000000", "500000"]
    never = 2**64 - 1
    solana.stakes = [
        (5 * SOL, (90, never)),
        (2 * SOL, (90, 100)),  # still active until the end of the epoch
        (3 * SOL, (100, never)),  # becomes active
        (SOL, (90, 99)),  # can be withdrawn
        (SOL, None),
    ]
    add(solana, "I1", sol={SOL_OTHER: -750_000_000, SOL_ME: 750_000_000}, ago=900)
    add(
        solana,
        "O1",
        SOL_ME,
        sol={SOL_ME: -5 * SOL, "StakeAccount": 5 * SOL},
        programs=["11111111111111111111111111111111", STAKE_PROGRAM],
    )
    await setup(hass, sol_entry)
    assert value(hass, BALANCE) == 3
    assert hass.states.get(BALANCE).attributes["unit_of_measurement"] == "SOL"
    assert value(hass, "sensor.solana_wallet_balance_in_usdc") == 4.5
    assert value(hass, STAKED) == 12
    assert hass.states.get(STAKED).attributes["active"] == 7
    assert value(hass, "sensor.solana_wallet_value_in_euro") == 15 * 100 + 4.5 * 0.9
    assert value(hass, IN) == 0.75
    assert hass.states.get(IN).attributes["counterparties"] == [SOL_OTHER]
    out = hass.states.get(OUT)
    assert float(out.state) == 5
    assert out.attributes["fee"] == 0.000005
    assert out.attributes["is_stake"] is True
    assert out.attributes["counterparties"] == ["StakeAccount"]
    assert out.attributes["explorer_url"] == "https://explorer.solana.com/tx/O1"
    entities = er.async_entries_for_config_entry(er.async_get(hass), sol_entry.entry_id)
    assert len(entities) == 51
    code = hass.states.get("image.solana_wallet_payment_qr_code").attributes
    assert (code["address"], code["network"]) == (SOL_ME, "Solana")


async def test_payments_in_both_coins(hass, solana, sol_entry, freezer):
    options(hass, sol_entry, rate_currency="eur", rate_amount=1, time_per_iota=60)
    await setup(hass, sol_entry)
    await fill(hass, sol_entry, item("Kaffee", 0.5, "USDC"), item("Tee", 0.01, "SOL"))
    pay_usdc(solana, "P1", 0.5)
    await poll(hass, freezer)
    assert hass.states.get(PURCHASE).state == "Kaffee"
    event = hass.states.get(EVENT).attributes
    assert (event["amount"], event["coin"], event["sender"]) == (0.5, "USDC", SOL_OTHER)
    assert value(hass, IN) == 0.5
    assert hass.states.get(IN).attributes["unit_of_measurement"] == "USDC"
    pay_sol(solana, "P2", 0.01)
    await poll(hass, freezer)
    assert hass.states.get(PURCHASE).state == "Tee"
    assert value(hass, "sensor.solana_wallet_income_today_in_sol") == 0.01
    assert value(hass, "sensor.solana_wallet_income_today_in_usdc") == 0.5
    assert value(hass, "sensor.solana_wallet_income_today_in_euro") == 1.45
    # Seen again and again, but it counts once.
    await poll(hass, freezer)
    assert value(hass, "sensor.solana_wallet_income_today_in_usdc") == 0.5
    assert solana.calls.count("getTransaction") <= 4


async def test_fee_paid_by_someone_else(hass, solana, sol_entry, freezer):
    await setup(hass, sol_entry)
    pay_usdc(solana, "P1", 2, payer="Sponsor")
    await poll(hass, freezer)
    assert hass.states.get(EVENT).attributes["sender"] == SOL_OTHER
    add(solana, "O1", SOL_ME, sol={SOL_ME: -SOL, SOL_OTHER: SOL}, payer="Sponsor")
    await poll(hass, freezer)
    assert value(hass, OUT) == 1
    assert hass.states.get(OUT).attributes["fee"] == 0


async def test_no_payments(hass, solana, sol_entry, freezer):
    await setup(hass, sol_entry)
    pay_usdc(solana, "FAKE", 100, mint="Fake")
    pay_sol(solana, "FAILED", 5, err={"InstructionError": [0, "Custom"]})
    add(solana, "MENTIONED", sol={SOL_ME: 0})
    add(solana, "SWAP", SOL_ME, sol={SOL_ME: SOL}, usdc={SOL_ME: -100 * USDC})
    add(solana, "BUY", SOL_ME, usdc={SOL_ME: 100 * USDC, "Pool": -100 * USDC})
    add(solana, "UNSTAKE", SOL_ME, sol={SOL_ME: SOL, "Stake": -SOL})
    add(solana, "FEE", SOL_ME)
    # Sending USDC to someone new also costs the deposit for the account.
    add(
        solana,
        "SENT",
        SOL_ME,
        sol={SOL_ME: -2_039_280, "New": 2_039_280},
        usdc={SOL_ME: -USDC, SOL_OTHER: USDC},
    )
    await poll(hass, freezer)
    assert sol_entry.runtime_data.last_update_success
    assert hass.states.get(IN).state == "unknown"
    assert hass.states.get(OUT).state == "unknown"
    assert hass.states.get(EVENT).state == "unknown"
    assert hass.states.get(TIMER).state == "off"


async def test_many_payments_of_both_kinds(hass, solana, sol_entry, freezer):
    options(hass, sol_entry, rate_currency="usd", rate_amount=1, time_per_iota=1)
    await setup(hass, sol_entry)
    # Uneven, so that the pages of both accounts end at different times.
    for number in range(60):
        pay = pay_usdc if number % 7 and number % 5 else pay_sol
        pay(solana, f"P{number}", 1, ago=70 - number // 3)
    await poll(hass, freezer)
    sol = sum(not (n % 7 and n % 5) for n in range(60))
    assert value(hass, "sensor.solana_wallet_income_today_in_sol") == sol
    assert value(hass, "sensor.solana_wallet_income_today_in_usdc") == 60 - sol


@pytest.mark.parametrize("both", [1, 5, 8, 9])
async def test_transaction_in_both_lists(hass, solana, sol_entry, freezer, both):
    """The wallet and its USDC account are part of the same transactions."""
    await setup(hass, sol_entry)
    for number in range(30):
        add(
            solana,
            f"P{number}",
            sol={SOL_ME: 0} if number % both == 0 else None,
            usdc={SOL_OTHER: -USDC, SOL_ME: USDC},
            ago=9,  # all in the same block
        )
    await poll(hass, freezer)
    assert value(hass, "sensor.solana_wallet_income_today_in_usdc") == 30


@pytest.mark.parametrize(
    "method",
    [
        "getBalance",
        "getTokenAccountsByOwner",
        "getSignaturesForAddress",
        "getTransaction",
    ],
)
async def test_node_error_loses_no_payment(hass, solana, sol_entry, freezer, method):
    await setup(hass, sol_entry)
    pay_sol(solana, "P1", 1)
    solana.failing = {method}
    await poll(hass, freezer)
    assert hass.states.get(BALANCE).state == "unavailable"
    solana.failing = set()
    await poll(hass, freezer)
    assert hass.states.get(TIMER).attributes["amount"] == 1


async def test_stake_error_does_not_stop_payments(hass, solana, sol_entry, freezer):
    solana.stakes = [(SOL, (90, 200))]
    await setup(hass, sol_entry)
    solana.failing = {"getProgramAccounts"}
    pay_sol(solana, "P1", 1)
    freezer.tick(700)
    await poll(hass, freezer)
    assert solana.calls.count("getProgramAccounts") == 2
    assert value(hass, STAKED) == 1
    assert hass.states.get(TIMER).attributes["amount"] == 1


async def test_incomplete_transaction_is_read_again(hass, solana, sol_entry, freezer):
    await setup(hass, sol_entry)
    pay_sol(solana, "P1", 1)
    raw = solana.transactions[0]["raw"]
    solana.transactions[0]["raw"] = None
    solana.getSignaturesForAddress = lambda account, options: (
        [
            {
                "signature": "P1",
                "slot": 1,
                "blockTime": solana.transactions[0]["when"],
                "err": None,
            }
        ]
        if account == SOL_ME
        else []
    )
    await poll(hass, freezer)
    assert not sol_entry.runtime_data.last_update_success
    solana.transactions[0]["raw"] = raw
    await poll(hass, freezer)
    assert value(hass, IN) == 1


@pytest.mark.parametrize(("limited", "success"), [(3, True), (4, False)])
async def test_too_many_requests(hass, solana, sol_entry, freezer, limited, success):
    await setup(hass, sol_entry)
    pay_sol(solana, "P1", 1)
    solana.limited = limited
    await poll(hass, freezer)
    assert sol_entry.runtime_data.last_update_success is success
    await poll(hass, freezer)
    assert value(hass, IN) == 1


async def test_limit_is_kept(monkeypatch):
    """No more than allowed within any period, for all wallets together."""
    monkeypatch.setattr(module, "CALLS_PERIOD", 0.3)
    client = module.SolanaClient(None, "http://limit.test")
    other = module.SolanaClient(None, "http://limit.test")
    times = []

    async def call(c):
        await c._wait_for_limit("getTransaction")
        times.append(asyncio.get_running_loop().time())

    await asyncio.gather(*(call(c) for c in (client, other) for _ in range(12)))
    assert len(times) == 24
    assert times[module.MAX_CALLS - 1] - times[0] < 0.1
    for first, last in zip(times, times[module.MAX_CALLS :], strict=False):
        assert last - first > 0.28


async def test_both_directions_share_a_page(hass, solana, sol_entry, monkeypatch):
    monkeypatch.setattr(module, "_PAGE_LIFETIME", 5)
    pay_sol(solana, "P1", 1)
    await setup(hass, sol_entry)
    assert solana.calls.count("getSignaturesForAddress") == 2
    assert solana.calls.count("getTransaction") == 1


async def test_slow_search_only_once(hass, solana, sol_entry, freezer):
    """The node takes long to find out that there are no more transactions."""
    await setup(hass, sol_entry)
    assert solana.unlimited == 2
    for number in range(8):
        freezer.tick(1200)
        pay_usdc(solana, f"P{number}", 1, ago=1190)
        await poll(hass, freezer)
    await fill(hass, sol_entry, item("Kaffee", 0.5, "USDC"))
    assert solana.unlimited == 2
    assert solana.calls.count("getBlock") <= 6
    assert float(hass.states.get(IN).state) == 1
    assert solana.calls.count("getTransaction") == 8


async def test_nothing_is_skipped_after_a_long_outage(hass, solana, sol_entry, freezer):
    await setup(hass, sol_entry)
    freezer.tick(3000)
    await poll(hass, freezer)
    # Seen by the node, but not readable for hours.
    pay_usdc(solana, "P1", 1)
    solana.failing = {"getTransaction"}
    for _ in range(5):
        freezer.tick(7200)
        await poll(hass, freezer)
        assert not sol_entry.runtime_data.last_update_success
    solana.failing = set()
    await poll(hass, freezer)
    assert value(hass, IN) == 1
    assert solana.unlimited == 2


async def test_search_without_old_transaction(hass, solana, sol_entry, freezer):
    solana.failing = {"getBlock"}
    await setup(hass, sol_entry)
    pay_sol(solana, "P1", 1)
    await poll(hass, freezer)
    assert value(hass, IN) == 1


async def test_added_again(hass, solana, sol_entry, freezer):
    """The last transactions are looked for again."""
    pay_sol(solana, "P1", 1)
    await setup(hass, sol_entry)
    freezer.tick(7200)
    await poll(hass, freezer)
    data = dict(sol_entry.data)
    await hass.config_entries.async_remove(sol_entry.entry_id)
    await submit(hass, **data)
    await hass.async_block_till_done()
    (state,) = (
        s
        for s in hass.states.async_all("sensor")
        if s.entity_id.endswith("last_incoming_transaction")
    )
    assert float(state.state) == 1


async def test_reload_reads_no_transaction_again(hass, solana, sol_entry, freezer):
    await setup(hass, sol_entry)
    for number in range(20):
        pay_usdc(solana, f"P{number}", 1, ago=30 - number)
    await poll(hass, freezer)
    assert solana.calls.count("getTransaction") == 20
    await fill(hass, sol_entry, item("Kaffee", 0.5, "USDC"))
    assert solana.calls.count("getTransaction") == 20
    assert value(hass, "sensor.solana_wallet_income_today_in_usdc") == 20


async def test_create(hass, solana):
    result = await submit(hass, network="sol", address=f" {SOL_ME} ")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"network": "sol", "address": SOL_ME}
    assert result["title"] == f"Solana {SOL_ME[:6]}…{SOL_ME[-4:]}"
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("network", "address", "error"),
    [
        ("sol", SOL_ME[:-3], "invalid_sol_address"),
        ("sol", SOL_ME[:-1] + "0", "invalid_sol_address"),
        ("sol", "", "invalid_sol_address"),
        ("sol", "z" * 44, "invalid_sol_address"),
        ("sol", "z" * 5000, "invalid_sol_address"),
        ("sol", "wallet.sol", "invalid_sol_address"),
        ("sol", token_account(SOL_ME), "no_sol_wallet"),
        ("sol", ME, "other_network"),
        ("sol", XRP_ME, "other_network"),
        ("sol", "wallet.sui", "other_network"),
        ("iota", SOL_ME, "other_network"),
        ("xrp", SOL_ME, "other_network"),
    ],
)
async def test_bad_address(hass, network, address, error):
    result = await submit(hass, network=network, address=address)
    assert result["errors"] == {"address": error}


def test_token_account_on_the_real_network():
    # Circle's own coin, read from the network.
    assert (
        token_account("FidApgTYLEVyQjMjBYQeB8HJ7FTdC5myYHQLz4CziSGb")
        == "3MqjBNfzyd21HtsZrJ6mnoAnVRZg6uNsK3TJEoQKrgdA"
    )


def test_shortest_addresses():
    assert normalize_address("1" * 32) == "1" * 32


@pytest.mark.parametrize(
    ("spent", "extra", "is_swap"),
    [
        (SOL, {}, True),
        (SOL, {"mint": "Other"}, True),
        (SOL, {"deposit": 2_039_280}, True),
        # Claiming a token only costs the deposit, and wrapping SOL is no swap either.
        (2_039_280, {"deposit": 2_039_280}, False),
        # A single piece (NFT).
        (SOL, {"mint": "Picture", "decimals": 0}, False),
    ],
)
async def test_swap(hass, solana, sol_entry, freezer, spent, extra, is_swap):
    await setup(hass, sol_entry)
    add(
        solana,
        "SWAP",
        SOL_ME,
        sol={SOL_ME: -spent, "Pool": spent - extra.get("deposit", 0)},
        usdc={SOL_ME: 100 * USDC, "Pool": -100 * USDC},
        **extra,
    )
    await poll(hass, freezer)
    assert value(hass, OUT) == spent / SOL
    assert hass.states.get(OUT).attributes["is_swap"] is is_swap
    assert hass.states.get(IN).state == "unknown"
    assert hass.states.get(EVENT).state == "unknown"
    assert hass.states.get(TIMER).state == "off"
