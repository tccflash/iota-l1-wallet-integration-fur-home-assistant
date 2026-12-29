"""Automation template (blueprint)."""

import asyncio
from pathlib import Path
from unittest.mock import patch

from homeassistant.components.blueprint import models
from homeassistant.components.blueprint.importer import fetch_blueprint_from_url
from homeassistant.core import CoreState
from homeassistant.setup import async_setup_component
from homeassistant.util import yaml as yaml_util
import pytest
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_mock_service,
)

from .test_init import poll, setup
from .test_items import fill, item
from .test_timers import options, pay

FILE = "blueprints/automation/iotappuhass/geraet_nach_zahlung.yaml"
FILES = [FILE, "blueprints/automation/iotappuhass/device_on_payment.yaml"]
PATH = Path(__file__).parent.parent / FILE
PURCHASES = [
    "blueprints/automation/iotappuhass/kauf_ausfuehren.yaml",
    "blueprints/automation/iotappuhass/action_on_purchase.yaml",
]
REPOSITORY = "tccflash/iota-l1-wallet-integration-fur-home-assistant"
DEVICES = ["switch.socket", "light.sign"]


@pytest.fixture
def calls(hass):
    """Record switching: [(action, devices)]."""
    return {
        name: async_mock_service(hass, "homeassistant", name)
        for name in ("turn_on", "turn_off")
    }


async def automate(hass, file=FILE, **inputs):
    """Create an automation from the template."""
    if file == FILE:
        inputs = {
            "timer": "binary_sensor.wallet_timer_1",
            "devices": DEVICES,
            **inputs,
        }

    def load(self, path):
        return models.Blueprint(
            yaml_util.load_yaml(PATH.with_name(Path(file).name)),
            expected_domain=self.domain,
            path=path,
            schema=self._blueprint_schema,
        )

    for device in DEVICES:
        hass.states.async_set(device, "off")
    with patch.object(models.DomainBlueprints, "_load_blueprint", load):
        assert await async_setup_component(
            hass,
            "automation",
            {
                "automation": {
                    "use_blueprint": {
                        "path": f"iotappuhass/{Path(file).name}",
                        "input": inputs,
                    }
                }
            },
        )
        await hass.async_block_till_done()
    assert hass.states.async_entity_ids("automation")
    assert hass.states.get(hass.states.async_entity_ids("automation")[0]).state == "on"


def switched(calls):
    return len(calls["turn_on"]), len(calls["turn_off"])


def without_texts(value):
    """Remove everything that is only shown to people."""
    if isinstance(value, dict):
        return {
            key: without_texts(item)
            for key, item in value.items()
            if key not in ("name", "description", "note", "source_url")
        }
    if isinstance(value, list):
        return [without_texts(item) for item in value]
    return value


@pytest.mark.parametrize("files", [FILES, PURCHASES])
def test_both_languages_do_the_same(files):
    """So the tests below hold for the English template too."""
    german, english = (
        without_texts(yaml_util.load_yaml(PATH.with_name(Path(file).name)))
        for file in files
    )
    assert german == english


@pytest.mark.parametrize("file", FILES + PURCHASES)
async def test_import_from_github(hass, aioclient_mock, file):
    aioclient_mock.get(
        f"https://raw.githubusercontent.com/{REPOSITORY}/main/{file}",
        text=PATH.with_name(Path(file).name).read_text("utf-8"),
    )
    url = f"https://github.com/{REPOSITORY}/blob/main/{file}"
    imported = await fetch_blueprint_from_url(hass, url)
    assert imported.blueprint.domain == "automation"
    assert imported.blueprint.metadata["source_url"] == url
    assert imported.blueprint.validate() is None


async def test_on_for_the_paid_time(hass, node, entry, freezer, calls):
    options(hass, entry, time_per_iota=1, time_unit="s")
    await setup(hass, entry)
    await automate(hass)
    pay(node, "P1", 100)
    await poll(hass, freezer)
    assert switched(calls) == (1, 0)
    assert calls["turn_on"][0].data["entity_id"] == DEVICES
    pay(node, "P2", 100)  # extends, nothing to switch
    await poll(hass, freezer)
    assert switched(calls) == (1, 0)
    await poll(hass, freezer, 145)
    assert switched(calls) == (1, 1)
    assert calls["turn_off"][0].data["entity_id"] == DEVICES


async def test_additional_actions(hass, node, entry, freezer, calls):
    options(hass, entry, time_per_iota=1, time_unit="s")
    await setup(hass, entry)
    started = async_capture_events(hass, "started")
    ended = async_capture_events(hass, "ended")
    await automate(hass, on_start=[{"event": "started"}], on_end=[{"event": "ended"}])
    pay(node, "P1", 100)
    await poll(hass, freezer, 61)
    assert (len(started), len(ended)) == (1, 0)
    # A reload while running switches again but reports no new start.
    assert await hass.config_entries.async_reload(entry.entry_id)
    for _ in range(3):
        await hass.async_block_till_done()
    assert switched(calls) == (2, 0)
    assert (len(started), len(ended)) == (1, 0)
    await poll(hass, freezer, 105)
    assert switched(calls) == (2, 1)
    assert (len(started), len(ended)) == (1, 1)


async def test_additional_actions_do_not_delay_switching(hass, calls):
    timer = "binary_sensor.wallet_timer_1"
    ended = async_capture_events(hass, "ended")
    hass.states.async_set(timer, "off")
    await automate(
        hass, on_start=[{"delay": {"hours": 1}}], on_end=[{"event": "ended"}]
    )
    # Not async_block_till_done, that would wait for the delay.
    hass.states.async_set(timer, "on")
    await asyncio.sleep(0.05)
    assert switched(calls) == (1, 0)
    hass.states.async_set(timer, "off")
    await hass.async_block_till_done()
    assert switched(calls) == (1, 1)
    assert len(ended) == 1


async def test_start_of_home_assistant(hass, node, entry, calls):
    """Off if the timer ended while Home Assistant was not running."""
    await setup(hass, entry)
    hass.set_state(CoreState.not_running)
    await automate(hass)
    assert switched(calls) == (0, 0)
    await hass.async_start()
    await hass.async_block_till_done()
    assert switched(calls) == (0, 1)


async def test_device_comes_back(hass, node, entry, freezer, calls):
    options(hass, entry, time_per_iota=1, time_unit="min")
    await setup(hass, entry)
    await automate(hass)
    hass.states.async_set("switch.socket", "unavailable")
    hass.states.async_set("switch.socket", "on")
    await hass.async_block_till_done()
    assert switched(calls) == (0, 1)
    pay(node, "P1", 100)
    await poll(hass, freezer)
    hass.states.async_set("switch.socket", "unavailable")
    hass.states.async_set("switch.socket", "off")
    await hass.async_block_till_done()
    assert switched(calls) == (2, 1)
    # Switching by hand is left alone.
    hass.states.async_set("switch.socket", "on")
    hass.states.async_set("switch.socket", "off")
    await hass.async_block_till_done()
    assert switched(calls) == (2, 1)


T1, T2 = "binary_sensor.wallet_timer_1", "binary_sensor.sui_wallet_timer_1"


async def test_several_timers(hass, calls, freezer):
    """One device paid with IOTA or Sui: on until the last timer ended."""
    started = async_capture_events(hass, "started")
    ended = async_capture_events(hass, "ended")
    hass.states.async_set(T1, "off")
    hass.states.async_set(T2, "off")
    await automate(
        hass,
        timer=[T1, T2],
        on_start=[{"event": "started"}],
        on_end=[{"event": "ended"}],
    )
    for entity_id, state, expected in (
        (T1, "on", (1, 0, 1, 0)),
        (T2, "on", (2, 0, 1, 0)),
        (T1, "off", (2, 0, 1, 0)),
        (T2, "off", (2, 1, 1, 1)),
        (T2, "on", (3, 1, 2, 1)),
    ):
        freezer.tick(60)
        hass.states.async_set(entity_id, state)
        await hass.async_block_till_done()
        assert (*switched(calls), len(started), len(ended)) == expected


async def test_timers_starting_together(hass, calls):
    started = async_capture_events(hass, "started")
    hass.states.async_set(T1, "off")
    hass.states.async_set(T2, "off")
    await automate(hass, timer=[T1, T2], on_start=[{"event": "started"}])
    hass.states.async_set(T1, "on")
    hass.states.async_set(T2, "on")
    await hass.async_block_till_done()
    assert switched(calls)[0] >= 1
    assert started


async def test_other_wallet_not_loaded(hass, calls):
    hass.states.async_set(T1, "unavailable")
    hass.states.async_set(T2, "unavailable")
    await automate(hass, timer=[T1, T2])
    # Unclear whether the other one still runs: leave the device alone.
    hass.states.async_set(T1, "off")
    await hass.async_block_till_done()
    assert switched(calls) == (0, 0)
    # But a payment works, and its end switches off.
    hass.states.async_set(T1, "on")
    await hass.async_block_till_done()
    hass.states.async_set(T1, "off")
    await hass.async_block_till_done()
    assert switched(calls) == (1, 1)
    # Paid time that is found out about later is still given.
    hass.states.async_set(T2, "on")
    await hass.async_block_till_done()
    assert switched(calls) == (2, 1)


async def test_purchase(hass, node, entry, freezer):
    await setup(hass, entry)
    await fill(hass, entry, item("Kaffee", 2), item("Tee", 1))
    made = async_capture_events(hass, "made")
    late = async_capture_events(hass, "late")
    await automate(
        hass,
        PURCHASES[0],
        purchase=["event.wallet_purchase"],
        items=["Kaffee"],
        actions=[{"event": "made"}],
        on_late=[{"event": "late"}],
    )

    # Two coffees at once are two coffees.
    pay(node, "P1", 2, ago=9)
    pay(node, "P2", 2, ago=8)
    pay(node, "P3", 1, ago=7)
    pay(node, "P4", 5, ago=6)
    await poll(hass, freezer)
    await hass.async_block_till_done()
    assert (len(made), len(late)) == (2, 0)
    # Loading the wallet again is no purchase.
    pay(node, "P5", 2)
    await poll(hass, freezer)
    await hass.async_block_till_done()
    assert len(made) == 3
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert (len(made), len(late)) == (3, 0)
    # Paid long ago, for example while Home Assistant was off.
    pay(node, "P6", 2, ago=400)
    await poll(hass, freezer)
    await hass.async_block_till_done()
    assert (len(made), len(late)) == (3, 1)
