"""Timers started by payments."""

from datetime import timedelta
from decimal import Decimal

from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.util import dt as dt_util
import pytest

from .conftest import IOTA, ME, OTHER, tx
from .test_init import poll, setup


def pay(node, digest, iota, *, ago=5):
    """Receive a payment `ago` seconds before now."""
    nanos = int(iota * 10**9)
    when = int((dt_util.utcnow().timestamp() - ago) * 1000)
    changes = [(OTHER, IOTA, -nanos), (ME, IOTA, nanos)]
    node.incoming.insert(0, tx(digest, OTHER, changes, when=when))


def timer(hass, number=1):
    return hass.states.get(f"binary_sensor.wallet_timer_{number}")


def running(hass):
    return [n for n in range(1, 11) if timer(hass, n).state == "on"]


def options(hass, entry, **values):
    hass.config_entries.async_update_entry(entry, options=values)


async def test_all_timers_exist_and_old_payments_start_none(hass, node, entry):
    pay(node, "OLD", 1000)
    await setup(hass, entry)
    assert running(hass) == []
    assert hass.states.get("sensor.wallet_timer_10_end").state == "unknown"


@pytest.mark.parametrize(
    ("rate", "unit", "seconds"), [(500, "ms", 100), (0.5, "s", 100), (3, "s", 600)]
)
async def test_rate(hass, node, entry, freezer, rate, unit, seconds):
    options(hass, entry, time_per_iota=rate, time_unit=unit)
    await setup(hass, entry)
    pay(node, "P1", 200)
    await poll(hass, freezer)
    now = dt_util.utcnow()
    assert timer(hass).attributes["duration"] == seconds
    assert timer(hass).attributes["amount"] == 200
    end = dt_util.parse_datetime(hass.states.get("sensor.wallet_timer_1_end").state)
    assert abs(end - now - timedelta(seconds=seconds)) < timedelta(seconds=2)


async def test_add_mode(hass, node, entry, freezer):
    await setup(hass, entry)
    pay(node, "P1", 100)
    await poll(hass, freezer)
    pay(node, "P2", 100)
    await poll(hass, freezer)
    assert running(hass) == [1]
    assert timer(hass).attributes["duration"] == 200
    await poll(hass, freezer, 130)
    assert running(hass) == [1]
    await poll(hass, freezer, 10)
    assert running(hass) == []
    assert hass.states.get("sensor.wallet_timer_1_end").state == "unknown"
    # A later payment starts from zero.
    pay(node, "P3", 100)
    await poll(hass, freezer)
    assert timer(hass).attributes["duration"] == 100


async def test_parallel_mode_reuses_free_timer(hass, node, entry, freezer):
    options(hass, entry, timer_mode="parallel")
    await setup(hass, entry)
    pay(node, "P1", 100)
    await poll(hass, freezer)
    pay(node, "P2", 1000)
    await poll(hass, freezer)
    assert running(hass) == [1, 2]
    await poll(hass, freezer)
    assert running(hass) == [2]
    pay(node, "P3", 1000)
    await poll(hass, freezer)
    assert running(hass) == [1, 2]


async def test_payments_between_two_polls_all_count(hass, node, entry, freezer):
    """25 payments need two pages; the ones after ten extend a timer."""
    options(hass, entry, timer_mode="parallel")
    await setup(hass, entry)
    for number in range(25):
        pay(node, f"P{number}", 1000 + number, ago=30 - number)
    await poll(hass, freezer)
    assert running(hass) == list(range(1, 11))
    paid = sum(timer(hass, n).attributes["amount"] for n in range(1, 11))
    assert paid == sum(1000 + number for number in range(25))


async def test_payment_counts_once_with_inconsistent_nodes(hass, node, entry, freezer):
    """Nodes behind the endpoint may lag or order differently."""
    await setup(hass, entry)
    pay(node, "P1", 1000)
    pay(node, "P2", 1000)
    await poll(hass, freezer)
    both = node.incoming
    late = tx("P3", OTHER, [(ME, IOTA, 10**12)], when=int(both[0]["timestampMs"]))
    for view in ([both[1]], both, both[::-1], [], both):
        node.incoming = view
        await poll(hass, freezer, 11 + 50)
    assert timer(hass).attributes["amount"] == 2000
    # A payment that shows up behind an already handled one is still found.
    node.incoming = [*both, late]
    await poll(hass, freezer)
    assert timer(hass).attributes["amount"] == 3000


async def test_timer_survives_restart(hass, node, entry, freezer):
    await setup(hass, entry)
    pay(node, "P1", 1000)
    await poll(hass, freezer)
    before = timer(hass).attributes
    assert await hass.config_entries.async_unload(entry.entry_id)
    freezer.tick(timedelta(seconds=60))
    await setup(hass, entry)
    assert timer(hass).state == "on"
    assert timer(hass).attributes == before
    # Ends while Home Assistant is off.
    assert await hass.config_entries.async_unload(entry.entry_id)
    freezer.tick(timedelta(seconds=1000))
    await setup(hass, entry)
    assert timer(hass).state == "off"


async def test_timer_ends_while_node_is_down(hass, node, entry, freezer):
    await setup(hass, entry)
    pay(node, "P1", 100)
    await poll(hass, freezer)
    node.failing = {"iotax_getBalance"}
    await poll(hass, freezer)
    assert hass.states.get("sensor.wallet_balance").state == "unavailable"
    assert timer(hass).state == "on"
    await poll(hass, freezer)
    assert timer(hass).state == "off"


async def test_extreme_amounts(hass, node, entry, freezer):
    options(hass, entry, time_per_iota=86_400_000)
    await setup(hass, entry)
    pay(node, "P1", 4_000_000_000)
    pay(node, "P2", 4_000_000_000)
    await poll(hass, freezer)
    assert timer(hass).attributes["duration"] == 365 * 86400


async def test_new_wallet_counts_all_payments_after_downtime(
    hass, node, entry, freezer
):
    """The wallet was empty when added; payments came hours apart while down."""
    await setup(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    freezer.tick(timedelta(hours=10))
    pay(node, "P1", 1000, ago=6 * 3600)
    pay(node, "P2", 1000, ago=3600)
    await setup(hass, entry)
    assert timer(hass).attributes["amount"] == 2000


async def test_payments_before_setup_never_count(hass, node, entry, freezer):
    """More transactions than are read when a busy wallet is added."""
    for number in range(150):
        pay(node, f"P{number}", 1, ago=200 - number)
    await setup(hass, entry)
    await poll(hass, freezer)
    assert running(hass) == []
    pay(node, "NEW", 500)
    await poll(hass, freezer)
    assert timer(hass).attributes["amount"] == 500


@pytest.mark.parametrize("iota", [Decimal("0.0001"), Decimal("0.000000001")])
@pytest.mark.parametrize("unit", ["ms", "min"])
async def test_tiny_payment_starts_visible_timer(
    hass, node, entry, freezer, iota, unit
):
    """A timer is on long enough for automations to notice it."""
    options(hass, entry, time_per_iota=10, time_unit=unit)
    await setup(hass, entry)
    states = []
    async_track_state_change_event(
        hass,
        "binary_sensor.wallet_timer_1",
        lambda event: states.append(event.data["new_state"].state),
    )
    pay(node, "P1", iota)
    await poll(hass, freezer)
    assert timer(hass).attributes["duration"] == 1
    assert timer(hass).attributes["amount"] == float(iota)
    await poll(hass, freezer, 2)
    assert states == ["on", "off"]


async def test_tiny_payment_extends_exactly(hass, node, entry, freezer):
    """The shortest running time applies to starting, not to each payment."""
    options(hass, entry, time_per_iota=10, time_unit="min")
    await setup(hass, entry)
    pay(node, "P1", 1)
    await poll(hass, freezer)
    pay(node, "P2", Decimal("0.0001"))
    await poll(hass, freezer)
    assert timer(hass).attributes["duration"] == 600.06
    assert timer(hass).attributes["amount"] == 1.0001


@pytest.mark.parametrize(
    ("iota", "seconds"), [("0.1234", 74.04), ("0.05", 30), ("1.2345", 740.7)]
)
async def test_decimals(hass, node, entry, freezer, iota, seconds):
    options(hass, entry, time_per_iota=10, time_unit="min")
    await setup(hass, entry)
    pay(node, "P1", Decimal(iota))
    await poll(hass, freezer)
    assert timer(hass).attributes["duration"] == seconds
    assert hass.states.get("sensor.wallet_income_today_in_iota").state == iota
