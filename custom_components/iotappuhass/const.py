"""Constants for the IOTAppuHASS integration."""

from typing import Final

DOMAIN: Final = "iotappuhass"

CONF_ADDRESS: Final = "address"
CONF_NODE_URL: Final = "node_url"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_INCOMING_HOLD: Final = "incoming_hold"

DEFAULT_NODE_URL: Final = "https://api.mainnet.iota.cafe"
DEFAULT_SCAN_INTERVAL: Final = 60
DEFAULT_INCOMING_HOLD: Final = 300
MIN_SCAN_INTERVAL: Final = 10

EXPLORER_TX_URL: Final = "https://explorer.iota.org/txblock/{digest}"

CONF_TIME_PER_IOTA: Final = "time_per_iota"
CONF_TIME_UNIT: Final = "time_unit"
CONF_TIMER_MODE: Final = "timer_mode"
CONF_TIMER_NAMES: Final = "timer_names"

UNIT_MILLISECONDS: Final = "ms"
UNIT_SECONDS: Final = "s"
MODE_ADD: Final = "add"
MODE_PARALLEL: Final = "parallel"

DEFAULT_TIME_PER_IOTA: Final = 1
DEFAULT_TIME_UNIT: Final = UNIT_SECONDS
DEFAULT_TIMER_MODE: Final = MODE_ADD

TIMER_COUNT: Final = 10
DEFAULT_TIMER_NAMES: Final = {
    f"timer_{number}": f"Timer {number}" for number in range(1, TIMER_COUNT + 1)
}
