"""Constants for the Wallet2Home integration."""

from typing import Final

DOMAIN: Final = "wallet2home"

CONF_ADDRESS: Final = "address"
CONF_NETWORK: Final = "network"
CONF_QR_NAME: Final = "qr_name"
CONF_NODE_URL: Final = "node_url"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_INCOMING_HOLD: Final = "incoming_hold"

DEFAULT_SCAN_INTERVAL: Final = 60
DEFAULT_INCOMING_HOLD: Final = 300
MIN_SCAN_INTERVAL: Final = 10
MAX_QR_NAME_LENGTH: Final = 60

# Payments are converted as: CONF_RATE_AMOUNT of CONF_RATE_CURRENCY buys
# CONF_TIME_PER_IOTA (named when only IOTA was possible) of CONF_TIME_UNIT. Any other
# currency than euro and dollar is the coin of the wallet.
CONF_RATE_AMOUNT: Final = "rate_amount"
CONF_RATE_CURRENCY: Final = "rate_currency"
CONF_MINIMUM: Final = "minimum_amount"  # in CONF_RATE_CURRENCY, 0 = off
CONF_TIME_PER_IOTA: Final = "time_per_iota"
CONF_TIME_UNIT: Final = "time_unit"
CONF_TIMER_MODE: Final = "timer_mode"
CONF_TIMER_NAMES: Final = "timer_names"
# What a payment does that is not on the list of items. Without this option: start a
# timer as long as the list is empty, otherwise nothing.
CONF_UNLISTED: Final = "unlisted_payments"
UNLISTED_TIMER: Final = "timer"
UNLISTED_NOTHING: Final = "nothing"

# An item of the list is a subentry of the wallet.
SUBENTRY_ITEM: Final = "item"
CONF_KIND: Final = "kind"
CONF_AMOUNT: Final = "amount"
CONF_COIN: Final = "coin"
PAY_BOTH: Final = "both"  # instead of a coin: whatever the wallet accepts
# What the amount of an item is stated in: its coin, or euro or dollar. Then the amount
# in coins follows the market price. Items from before 0.15.0 do not name it.
CONF_CURRENCY: Final = "currency"
CURRENCY_COIN: Final = "coin"
# The same item in several wallets. The choice of the form, and what connects them.
CONF_WALLETS: Final = "wallets"
CONF_GROUP: Final = "group"
# For items in euro and dollar: how much a payment may differ, and for how many minutes an
# amount that was shown stays valid after the price has changed.
CONF_TOLERANCE: Final = "price_tolerance"  # percent
CONF_PRICE_VALIDITY: Final = "price_validity"
DEFAULT_TOLERANCE: Final = 2
DEFAULT_PRICE_VALIDITY: Final = 15
CONF_DURATION: Final = "duration"
KIND_FIXED: Final = "fixed"
KIND_TIMER: Final = "timer"
# How many of the item one payment can buy at most, 1 = only the exact amount.
CONF_MAX_QUANTITY: Final = "max_quantity"
DEFAULT_MAX_QUANTITY: Final = 1
HIGHEST_QUANTITY: Final = 100
MAX_ITEM_NAME_LENGTH: Final = 60
MAX_ITEM_DESCRIPTION_LENGTH: Final = 100

UNIT_MILLISECONDS: Final = "ms"
UNIT_SECONDS: Final = "s"
UNIT_MINUTES: Final = "min"
CURRENCY_EUR: Final = "eur"
CURRENCY_USD: Final = "usd"
MODE_ADD: Final = "add"
MODE_PARALLEL: Final = "parallel"

DEFAULT_RATE_AMOUNT: Final = 1
DEFAULT_MINIMUM: Final = 0
DEFAULT_TIME_PER_IOTA: Final = 1
# Of wallets from before 0.15.1 that were never configured.
DEFAULT_TIME_UNIT: Final = UNIT_SECONDS
# New wallets start with this. A timer of one second per coin is easily missed.
NEW_WALLET_OPTIONS: Final = {CONF_TIME_UNIT: UNIT_MINUTES}
DEFAULT_TIMER_MODE: Final = MODE_ADD

EVENT_PAYMENT: Final = "payment"
EVENT_UNLISTED: Final = "unlisted"  # a purchase that is not on the list
EVENT_PAUSED: Final = "paused"  # a purchase while the wallet is paused

TIMER_COUNT: Final = 10
DEFAULT_MANUAL_MINUTES: Final = 10
MAX_MANUAL_MINUTES: Final = 1440
DEFAULT_TIMER_NAMES: Final = {
    f"timer_{number}": f"Timer {number}" for number in range(1, TIMER_COUNT + 1)
}
