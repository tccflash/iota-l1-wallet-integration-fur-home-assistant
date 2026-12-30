"""Actions of the Wallet2Home integration."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.components.binary_sensor import DOMAIN as BINARY_SENSOR_DOMAIN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv, service
import voluptuous as vol

from .const import CONF_DURATION, DOMAIN


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions for single timers."""
    service.async_register_platform_entity_service(
        hass,
        DOMAIN,
        "start_timer",
        entity_domain=BINARY_SENSOR_DOMAIN,
        schema={
            vol.Required(CONF_DURATION): vol.All(
                cv.positive_time_period, vol.Range(min=timedelta(seconds=1))
            )
        },
        func="async_start_timer",
    )
    service.async_register_platform_entity_service(
        hass,
        DOMAIN,
        "stop_timer",
        entity_domain=BINARY_SENSOR_DOMAIN,
        schema=None,
        func="async_stop_timer",
    )
