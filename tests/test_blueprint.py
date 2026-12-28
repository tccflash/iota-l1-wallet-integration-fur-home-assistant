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
from .test_timers import options, pay

FILE = "blueprints/automation/iotappuhass/geraet_nach_zahlung.yaml"
PATH = Path(__file__).parent.parent / FILE
REPOSITORY = "tccflash/iota-l1-wallet-integration-fur-home-assistant"
DEVICES = ["switch.socket", "light.sign"]


@pytest.fixture
def calls(hass):
    """Record switching: [(action, devices)]."""
    return {
        name: async_mock_service(hass, "homeassistant", name)
        for name in ("turn_on", "turn_off")
    }


async def automate(hass, **inputs):
    """Create an automation from the template."""

    def load(self, path):
        return models.Blueprint(
            yaml_util.load_yaml(PATH),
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
                        "path": "iotappuhass/geraet_nach_zahlung.yaml",
                        "input": {
                            "timer": "binary_sensor.wallet_timer_1",
                            "devices": DEVICES,
                            **inputs,
                        },
                    }
                }
            },
        )
        await hass.async_block_till_done()
    assert hass.states.async_entity_ids("automation")
    assert hass.states.get(hass.states.async_entity_ids("automation")[0]).state == "on"


def switched(calls):
    return len(calls["turn_on"]), len(calls["turn_off"])


async def test_import_from_github(hass, aioclient_mock):
    aioclient_mock.get(
        f"https://raw.githubusercontent.com/{REPOSITORY}/main/{FILE}",
        text=PATH.read_text("utf-8"),
    )
    url = f"https://github.com/{REPOSITORY}/blob/main/{FILE}"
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
