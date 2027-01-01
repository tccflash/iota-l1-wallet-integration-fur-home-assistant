"""Wallets on the XRP Ledger."""

from datetime import timedelta

from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
import pytest

from custom_components.wallet2home.client import InvalidAddressError
from custom_components.wallet2home.xrp import normalize_address

from .conftest import ME, RLUSD_ISSUER, XRP_ME, XRP_OTHER, rlusd, xrp_tx
from .test_config_flow import submit
from .test_init import poll, setup
from .test_items import fill, item
from .test_timers import options

BALANCE = "sensor.xrp_wallet_balance"
IN = "sensor.xrp_wallet_last_incoming_transaction"
OUT = "sensor.xrp_wallet_last_outgoing_transaction"
TIMER = "binary_sensor.xrp_wallet_timer_1"
EVENT = "event.xrp_wallet_payment"
PURCHASE = "sensor.xrp_wallet_last_purchase"


def pay_xrp(xrp, digest, delivered, *, ago=5, sender=XRP_OTHER, to=XRP_ME, **kwargs):
    when = (dt_util.utcnow() - timedelta(seconds=ago)).isoformat()
    xrp.transactions.insert(
        0, xrp_tx(digest, sender, to, delivered, when=when, **kwargs)
    )


def value(hass, entity_id):
    return float(hass.states.get(entity_id).state)


async def test_values(hass, xrp, xrp_entry):
    xrp.lines = [
        {"account": XRP_OTHER, "currency": rlusd("1")["currency"], "balance": "999"},
        {"account": RLUSD_ISSUER, "currency": "USD", "balance": "999"},
        {"account": RLUSD_ISSUER, "currency": rlusd("1")["currency"], "balance": "4.5"},
    ]
    xrp.transactions = [
        xrp_tx("O1", XRP_ME, XRP_OTHER, "2500000", change=(9_000_012, 6_500_000)),
        xrp_tx("I1", XRP_OTHER, XRP_ME, "750000"),
    ]
    await setup(hass, xrp_entry)
    assert value(hass, BALANCE) == 25
    assert hass.states.get(BALANCE).attributes["unit_of_measurement"] == "XRP"
    assert value(hass, "sensor.xrp_wallet_balance_in_rlusd") == 4.5
    assert value(hass, "sensor.xrp_wallet_value_in_euro") == 25 * 2 + 4.5 * 0.9
    assert hass.states.get("sensor.xrp_wallet_staked_balance") is None
    assert value(hass, IN) == 0.75
    out = hass.states.get(OUT)
    assert float(out.state) == 2.5
    assert out.attributes["fee"] == 0.000012
    assert out.attributes["counterparties"] == [XRP_OTHER]
    assert "is_stake" not in out.attributes
    assert out.attributes["explorer_url"].endswith("/transactions/O1")
    entities = er.async_entries_for_config_entry(er.async_get(hass), xrp_entry.entry_id)
    assert len(entities) == 51
    code = hass.states.get("image.xrp_wallet_payment_qr_code").attributes
    assert (code["address"], code["network"]) == (XRP_ME, "XRP Ledger")


async def test_payments_in_both_coins(hass, xrp, xrp_entry, freezer):
    options(hass, xrp_entry, rate_currency="eur", rate_amount=1, time_per_iota=60)
    await setup(hass, xrp_entry)
    pay_xrp(xrp, "P1", "1500000")
    await poll(hass, freezer)
    assert hass.states.get(TIMER).attributes["duration"] == 180
    pay_xrp(xrp, "P2", rlusd("2"))
    await poll(hass, freezer)
    event = hass.states.get(EVENT).attributes
    assert (event["amount"], event["coin"], event["value_usd"]) == (2, "RLUSD", 2)
    last = hass.states.get(IN)
    assert (float(last.state), last.attributes["unit_of_measurement"]) == (2, "RLUSD")
    assert last.attributes["explorer_url"].endswith("/transactions/P2")
    assert value(hass, "sensor.xrp_wallet_income_today_in_xrp") == 1.5
    assert value(hass, "sensor.xrp_wallet_income_today_in_rlusd") == 2
    assert value(hass, "sensor.xrp_wallet_income_today_in_euro") == 4.8


async def test_last_payment_before_the_wallet_was_added(hass, xrp, xrp_entry):
    pay_xrp(xrp, "OLD", rlusd("0.001"), ago=3600)
    await setup(hass, xrp_entry)
    last = hass.states.get(IN)
    assert float(last.state) == 0.001
    assert last.attributes["unit_of_measurement"] == "RLUSD"
    assert hass.states.get(PURCHASE).state == "unknown"


async def test_link_to_the_explorer(hass, xrp, xrp_entry):
    await setup(hass, xrp_entry)
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), xrp_entry.entry_id)
    assert [d.configuration_url for d in devices] == [
        f"https://livenet.xrpl.org/accounts/{XRP_ME}"
    ]


async def test_items(hass, xrp, xrp_entry, freezer):
    await setup(hass, xrp_entry)
    await fill(hass, xrp_entry, item("Kaffee", 0.5, "RLUSD"), item("Tee", 1, "XRP", 5))
    pay_xrp(xrp, "P1", rlusd("0.50"))
    await poll(hass, freezer)
    assert hass.states.get(PURCHASE).state == "Kaffee"
    pay_xrp(xrp, "P2", "1000000")
    await poll(hass, freezer)
    assert hass.states.get(PURCHASE).state == "Tee"
    assert hass.states.get(TIMER).attributes["duration"] == 300


async def test_only_what_was_delivered_counts(hass, xrp, xrp_entry, freezer):
    """A partial payment states a high amount but delivers almost nothing."""
    await setup(hass, xrp_entry)
    pay_xrp(xrp, "P1", "10", Amount="100000000", DeliverMax="100000000", Flags=131072)
    await poll(hass, freezer)
    assert value(hass, IN) == 0.00001


async def test_no_payments(hass, xrp, xrp_entry, freezer):
    await setup(hass, xrp_entry)
    pay_xrp(xrp, "FAKE", rlusd("100", issuer=XRP_OTHER))
    pay_xrp(xrp, "OTHER_TOKEN", rlusd("100", currency="USD"))
    pay_xrp(xrp, "MPT", {"mpt_issuance_id": "00", "value": "100"})
    pay_xrp(xrp, "FAILED", None, result="tecUNFUNDED_PAYMENT")
    pay_xrp(xrp, "TRADE", None, kind="OfferCreate", to=None, change=(5, 9_000_000))
    pay_xrp(xrp, "FORWARDED", "5000000", to=RLUSD_ISSUER)
    pay_xrp(xrp, "SELF", "5000000", sender=XRP_ME, change=(5_000_012, 5_000_000))
    pay_xrp(xrp, "FEE", None, sender=XRP_ME, to=None, kind="TrustSet", change=(12, 0))
    pay_xrp(xrp, "OPEN", "5000000")
    xrp.transactions[0]["validated"] = False
    await poll(hass, freezer)
    assert xrp_entry.runtime_data.last_update_success
    assert hass.states.get(IN).state == "unknown"
    assert hass.states.get(OUT).state == "unknown"
    assert hass.states.get(TIMER).state == "off"
    # Counts as soon as it is final.
    xrp.transactions[0]["validated"] = True
    await poll(hass, freezer)
    assert value(hass, IN) == 5


async def test_first_payment_opens_the_account(hass, xrp, xrp_entry, freezer):
    xrp.balance = None
    await setup(hass, xrp_entry)
    assert value(hass, BALANCE) == 0
    xrp.balance = "2000000"
    pay_xrp(xrp, "P1", "2000000")
    await poll(hass, freezer)
    assert value(hass, BALANCE) == 2
    assert hass.states.get(TIMER).attributes["amount"] == 2


async def test_many_payments(hass, xrp, xrp_entry, freezer):
    await setup(hass, xrp_entry)
    for number in range(45):
        pay_xrp(xrp, f"P{number}", "1000000", ago=50 - number)
    await poll(hass, freezer)
    assert hass.states.get(TIMER).attributes["amount"] == 45


@pytest.mark.parametrize("method", ["account_info", "account_lines", "account_tx"])
async def test_node_error_loses_no_payment(hass, xrp, xrp_entry, freezer, method):
    await setup(hass, xrp_entry)
    pay_xrp(xrp, "P1", "1000000")
    xrp.failing = {method}
    await poll(hass, freezer)
    assert hass.states.get(BALANCE).state == "unavailable"
    xrp.failing = set()
    await poll(hass, freezer)
    assert hass.states.get(TIMER).attributes["amount"] == 1


async def test_incomplete_transaction_is_read_again(hass, xrp, xrp_entry, freezer):
    await setup(hass, xrp_entry)
    pay_xrp(xrp, "P1", None)
    await poll(hass, freezer)
    assert not xrp_entry.runtime_data.last_update_success
    xrp.transactions[0]["meta"]["delivered_amount"] = "1000000"
    await poll(hass, freezer)
    assert value(hass, IN) == 1


async def test_create(hass, xrp):
    result = await submit(hass, network="xrp", address=f" {XRP_ME} ")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"network": "xrp", "address": XRP_ME}
    assert result["title"] == "XRP Ledger rG1QQv…3jCn"
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("network", "address", "error"),
    [
        ("xrp", XRP_ME[:-1] + "m", "invalid_xrp_address"),
        ("xrp", XRP_ME.lower(), "invalid_xrp_address"),
        ("xrp", "@wallet", "invalid_xrp_address"),
        ("xrp", "", "invalid_xrp_address"),
        ("xrp", "r" * 5000, "invalid_xrp_address"),
        ("xrp", "wallet.xrp", "invalid_xrp_address"),
        ("xrp", "X7AcgcsBL6XDcUb289X4mJ8djcdyKaB5hJDWMArnXr61cqZ", "x_address"),
        ("xrp", ME, "other_network"),
        ("xrp", "wallet.sui", "other_network"),
        ("iota", XRP_ME, "other_network"),
        ("sui", XRP_ME, "other_network"),
        ("iota", "wallet.xrp", "invalid_address"),
    ],
)
async def test_bad_address(hass, network, address, error):
    result = await submit(hass, network=network, address=address)
    assert result["errors"] == {"address": error}


@pytest.mark.parametrize("position", range(1, len(XRP_ME)))
def test_every_typo_is_noticed(position):
    char = "a" if XRP_ME[position] != "a" else "b"
    with pytest.raises(InvalidAddressError):
        normalize_address(XRP_ME[:position] + char + XRP_ME[position + 1 :])


def line(before, after, *, low=XRP_ME, high=RLUSD_ISSUER):
    """Return the change of a token as the ledger describes it."""
    limits = {"LowLimit": {"issuer": low}, "HighLimit": {"issuer": high}}
    fields = {"Balance": {"value": after}, **limits}
    if before is None:
        node = {"CreatedNode": {"NewFields": fields}}
    else:
        previous = {"Balance": {"value": before}} if before != after else {}
        node = {"ModifiedNode": {"FinalFields": fields, "PreviousFields": previous}}
    next(iter(node.values()))["LedgerEntryType"] = "RippleState"
    return node


HIGH = {"low": RLUSD_ISSUER, "high": XRP_ME}


@pytest.mark.parametrize(
    ("change", "kind", "to", "is_swap"),
    [
        (line("1", "3.5"), "OfferCreate", None, True),
        (line(None, "2.5"), "OfferCreate", None, True),
        (line("-1", "-3.5", **HIGH), "OfferCreate", None, True),
        (line("1", "3.5"), "Payment", XRP_ME, True),
        (line("3.5", "1"), "Payment", XRP_OTHER, False),
        (line("-3.5", "-1", **HIGH), "Payment", XRP_OTHER, False),
        (line("1", "1"), "Payment", XRP_OTHER, False),
        (line("1", "3.5", low=XRP_OTHER), "Payment", XRP_OTHER, False),
        (line("1", "3.5"), "AMMDeposit", None, False),
    ],
)
async def test_swap(hass, xrp, xrp_entry, freezer, change, kind, to, is_swap):
    await setup(hass, xrp_entry)
    pay_xrp(
        xrp,
        "SWAP",
        rlusd("2.5") if to else None,
        sender=XRP_ME,
        to=to,
        kind=kind,
        change=(5_000_012, 4_000_000),
        lines=[change],
    )
    await poll(hass, freezer)
    assert value(hass, OUT) == 1
    assert hass.states.get(OUT).attributes["is_swap"] is is_swap
    assert hass.states.get(IN).state == "unknown"
    assert hass.states.get(EVENT).state == "unknown"
