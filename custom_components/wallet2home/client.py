"""What the clients of all networks have in common.

Only public data is read. No keys are needed and nothing is ever signed or sent.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
import re
from typing import Any

import aiohttp

REQUEST_TIMEOUT = 20

_ATTEMPTS = 3
_CONNECTION_LOST = (aiohttp.ServerDisconnectedError, aiohttp.ClientOSError)
PAGE_SIZE = 20
INCOMPLETE_GRACE = timedelta(hours=1)

ADDRESS = re.compile(r"0x[0-9a-f]{64}")
_LEGACY_ADDRESS = re.compile(r"(iota|smr)1[0-9a-z]+")
_EVM_ADDRESS = re.compile(r"0x[0-9a-f]{40}")
_LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
_MAX_NAME_LENGTH = 235


class NodeError(Exception):
    """The node could not be reached or returned something unusable."""


class RateLimitError(NodeError):
    """The node wants fewer requests."""


class InvalidAddressError(ValueError):
    """No usable address or name; `reason` is a config flow error key."""

    def __init__(self, reason: str) -> None:
        """Store the reason."""
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True, kw_only=True)
class Coin:
    """A coin the wallet can be paid with."""

    symbol: str
    price_id: str  # at CoinGecko
    decimals: int
    is_dollar: bool = False  # a stablecoin worth one dollar

    def amount(self, units: str | int) -> Decimal:
        """Convert the smallest unit to coins."""
        return Decimal(units) / 10**self.decimals


@dataclass(frozen=True, slots=True, kw_only=True)
class MoveCoin(Coin):
    """A coin on IOTA or Sui."""

    package: str  # without leading zeros
    module: str

    def matches(self, coin_type: str) -> bool:
        """Return whether this is the type of the real coin, not of a namesake."""
        package, _, rest = coin_type.partition("::")
        return (
            package.startswith("0x")
            and package[2:].lstrip("0") == self.package
            and rest == f"{self.module}::{self.symbol}"
        )

    @property
    def type(self) -> str:
        """Return the type for queries."""
        return f"0x{self.package}::{self.module}::{self.symbol}"


class Direction(StrEnum):
    """Direction of a transaction as seen from the wallet."""

    INCOMING = "incoming"
    OUTGOING = "outgoing"


@dataclass(frozen=True, slots=True, kw_only=True)
class Transaction:
    """A transaction that moved coins into or out of the wallet."""

    digest: str
    direction: Direction
    amount: Decimal
    coin: str
    timestamp: datetime
    counterparties: tuple[str, ...]
    fee: Decimal | None = None
    is_stake: bool = False
    # The wallet got another token for the coins.
    is_swap: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class StakeSummary:
    """Stake owned by the wallet, in coins. None is not known on this network."""

    active: Decimal
    pending: Decimal
    timelocked: Decimal | None = None
    estimated_reward: Decimal | None = None

    @property
    def total(self) -> Decimal:
        """Return the staked principal, without rewards."""
        return self.active + self.pending


@dataclass(frozen=True, slots=True, kw_only=True)
class TransactionPage:
    """One page of transactions, newest first."""

    # One transaction can move several coins, or none in the queried direction.
    items: tuple[tuple[datetime, tuple[Transaction, ...]], ...]
    next_cursor: str | None


def normalize_address(value: str) -> str:
    """Return the canonical form of an address on IOTA or Sui, where it is the same."""
    address = value.strip().lower()
    if ADDRESS.fullmatch(address):
        return address
    if _LEGACY_ADDRESS.fullmatch(address):
        raise InvalidAddressError("legacy_address")
    if _EVM_ADDRESS.fullmatch(address):
        raise InvalidAddressError("evm_address")
    raise InvalidAddressError("invalid_address")


def normalize_name(value: str, suffix: str) -> str | None:
    """Return a name as `sub.name.iota`, or None if it is not meant as a name.

    `@name` and `sub@name` are the short forms of `name.iota` and `sub.name.iota`.
    The suffix without dot (`iota` or `sui`) tells the network.
    """
    name = value.strip().lower()
    if "@" in name:
        sub, _, parent = name.partition("@")
        if "." in parent:
            raise InvalidAddressError("invalid_name")
        name = f"{sub}.{parent}.{suffix}" if sub else f"{parent}.{suffix}"
    elif not name.endswith(f".{suffix}"):
        return None
    if len(name) > _MAX_NAME_LENGTH or not all(
        _LABEL.fullmatch(label) for label in name.split(".")
    ):
        raise InvalidAddressError("invalid_name")
    return name


def is_worth_retrying(timestamp: datetime) -> bool:
    """Return whether details missing in a transaction may still appear.

    Old ones can be pruned for good. A recent one is worth another try, or a payment
    could be missed.
    """
    return datetime.now(UTC) - timestamp <= INCOMPLETE_GRACE


def has_gain(changes: Iterable[tuple[str, int]]) -> bool:
    """Return whether there is more of any token afterwards, by type and change."""
    totals: dict[str, int] = {}
    for token, change in changes:
        totals[token] = totals.get(token, 0) + change
    return any(total > 0 for total in totals.values())


def build_transaction(
    address: str,
    direction: Direction,
    *,
    coin: Coin,
    digest: str,
    timestamp: datetime,
    sender: str,
    changes: Mapping[str, int],
    fee: int,
    is_stake: bool,
    is_swap: bool = False,
) -> Transaction | None:
    """Return the transaction as seen from the wallet, or None if not relevant.

    Incoming: someone else sent it and the wallet's balance went up.
    Outgoing: the wallet sent it and coins left the wallet, network fee aside.

    `changes` are the balance changes by address, `fee` is what the wallet paid. It can
    pay the fee for someone else's transaction, and a fee can be negative (storage
    rebate). Neither is a payment.
    """
    if (sender == address) is not (direction is Direction.OUTGOING):
        return None
    received = changes.get(address, 0) + fee

    if direction is Direction.INCOMING:
        if received <= 0:
            return None
        return Transaction(
            digest=digest,
            direction=direction,
            amount=coin.amount(received),
            coin=coin.symbol,
            timestamp=timestamp,
            counterparties=(sender,),
        )

    if received >= 0:
        return None
    return Transaction(
        digest=digest,
        direction=direction,
        amount=coin.amount(-received),
        coin=coin.symbol,
        timestamp=timestamp,
        counterparties=tuple(
            owner for owner, value in changes.items() if owner != address and value > 0
        ),
        fee=coin.amount(fee),
        is_stake=is_stake,
        is_swap=is_swap,
    )


class WalletClient(ABC):
    """Client for one node of a network."""

    # How far to look back when the wallet is new, and for missed transactions later.
    max_pages_new = 5
    max_pages_catch_up = 50
    timeout = REQUEST_TIMEOUT

    def __init__(self, session: aiohttp.ClientSession, url: str) -> None:
        """Initialize the client."""
        self._session = session
        self._url = url

    async def _post(self, payload: dict[str, Any], what: str) -> dict[str, Any]:
        """Send a request and return the JSON object it is answered with."""
        for attempt in range(1, _ATTEMPTS + 1):
            try:
                async with self._session.post(
                    self._url,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=self.timeout),
                ) as response:
                    response.raise_for_status()
                    body = await response.json(content_type=None)
                break
            except aiohttp.ClientResponseError as err:
                error = RateLimitError if err.status == 429 else NodeError
                raise error(f"{what}: {err}") from err
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                # A server can close an idle connection at the very moment it is used
                # again. Nothing is wrong then, and every request only reads.
                if attempt < _ATTEMPTS and isinstance(err, _CONNECTION_LOST):
                    continue
                raise NodeError(f"{what}: {str(err) or type(err).__name__}") from err
        if not isinstance(body, dict):
            raise NodeError(f"{what}: unexpected response")
        return body

    # For clients that remember something between the updates.
    def start_over(self, address: str) -> None:  # noqa: B027
        """Prepare for a wallet that is new, even if it was known before."""

    def all_handled(self, address: str) -> None:  # noqa: B027
        """Note that everything read up to now was processed and never lost again."""

    @abstractmethod
    async def resolve_name(self, name: str) -> str:
        """Return the address a name points to."""

    @abstractmethod
    async def get_balances(self, address: str) -> Mapping[str, Decimal]:
        """Return the liquid balance of each coin by symbol."""

    @abstractmethod
    async def get_stakes(self, address: str) -> StakeSummary:
        """Return the stake."""

    @abstractmethod
    async def get_transactions(
        self, address: str, direction: Direction, cursor: str | None = None
    ) -> TransactionPage:
        """Return one page of transactions, newest first."""
