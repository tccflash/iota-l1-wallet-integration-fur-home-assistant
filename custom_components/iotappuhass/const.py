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

# Payments are converted as: CONF_RATE_AMOUNT of CONF_RATE_CURRENCY buys
# CONF_TIME_PER_IOTA (named when only IOTA was possible) of CONF_TIME_UNIT.
CONF_RATE_AMOUNT: Final = "rate_amount"
CONF_RATE_CURRENCY: Final = "rate_currency"
CONF_MINIMUM: Final = "minimum_amount"  # in CONF_RATE_CURRENCY, 0 = off
CONF_TIME_PER_IOTA: Final = "time_per_iota"
CONF_TIME_UNIT: Final = "time_unit"
CONF_TIMER_MODE: Final = "timer_mode"
CONF_TIMER_NAMES: Final = "timer_names"

UNIT_MILLISECONDS: Final = "ms"
UNIT_SECONDS: Final = "s"
UNIT_MINUTES: Final = "min"
CURRENCY_IOTA: Final = "iota"
CURRENCY_EUR: Final = "eur"
CURRENCY_USD: Final = "usd"
MODE_ADD: Final = "add"
MODE_PARALLEL: Final = "parallel"

DEFAULT_RATE_AMOUNT: Final = 1
DEFAULT_RATE_CURRENCY: Final = CURRENCY_IOTA
DEFAULT_MINIMUM: Final = 0
DEFAULT_TIME_PER_IOTA: Final = 1
DEFAULT_TIME_UNIT: Final = UNIT_SECONDS
DEFAULT_TIMER_MODE: Final = MODE_ADD

EVENT_PAYMENT: Final = "payment"

TIMER_COUNT: Final = 10
DEFAULT_TIMER_NAMES: Final = {
    f"timer_{number}": f"Timer {number}" for number in range(1, TIMER_COUNT + 1)
}
