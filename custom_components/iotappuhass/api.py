"""Read-only client for the JSON-RPC API of the IOTA L1 (Rebased).

Only public data is read. No keys are needed and nothing is ever signed or sent.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
import re
from typing import Any

import aiohttp

NANOS_PER_IOTA = Decimal(1_000_000_000)
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=20)
PAGE_SIZE = 20
INCOMPLETE_GRACE = timedelta(hours=1)

_ADDRESS = re.compile(r"0x[0-9a-f]{64}")
_LEGACY_ADDRESS = re.compile(r"(iota|smr)1[0-9a-z]+")
_EVM_ADDRESS = re.compile(r"0x[0-9a-f]{40}")
_LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
_MAX_NAME_LENGTH = 235
_IOTA_COIN = re.compile(r"0x0*2::iota::IOTA")
_STAKE_FUNCTIONS = {
    "request_add_stake",
    "request_add_stake_mul_coin",
    "request_add_stake_non_entry",
}


class IotaApiError(Exception):
    """The node could not be reached or returned something unusable."""


class InvalidAddressError(ValueError):
    """No usable IOTA L1 address or name; `reason` is a config flow error key."""

    def __init__(self, reason: str) -> None:
        """Store the reason."""
        super().__init__(reason)
        self.reason = reason


class Direction(StrEnum):
    """Direction of a transaction as seen from the wallet."""

    INCOMING = "incoming"
    OUTGOING = "outgoing"


@dataclass(frozen=True, slots=True, kw_only=True)
class Transaction:
    """A transaction that moved IOTA into or out of the wallet."""

    digest: str
    direction: Direction
    amount: Decimal
    timestamp: datetime
    counterparties: tuple[str, ...]
    fee: Decimal | None = None
    is_stake: bool = False


@dataclass(frozen=True, slots=True, kw_only=True)
class StakeSummary:
    """Stake owned by the wallet, in IOTA."""

    active: Decimal
    pending: Decimal
    timelocked: Decimal
    estimated_reward: Decimal

    @property
    def total(self) -> Decimal:
        """Return the staked principal, without rewards."""
        return self.active + self.pending


@dataclass(frozen=True, slots=True, kw_only=True)
class TransactionPage:
    """One page of transactions, newest first."""

    # None marks a transaction that did not move IOTA in the queried direction.
    items: tuple[tuple[datetime, Transaction | None], ...]
    next_cursor: str | None


def normalize_address(value: str) -> str:
    """Return the canonical form of an IOTA L1 address."""
    address = value.strip().lower()
    if _ADDRESS.fullmatch(address):
        return address
    if _LEGACY_ADDRESS.fullmatch(address):
        raise InvalidAddressError("legacy_address")
    if _EVM_ADDRESS.fullmatch(address):
        raise InvalidAddressError("evm_address")
    raise InvalidAddressError("invalid_address")


def normalize_name(value: str) -> str | None:
    """Return an IOTA name as `sub.name.iota`, or None if it is not meant as a name.

    `@name` and `sub@name` are the short forms of `name.iota` and `sub.name.iota`.
    """
    name = value.strip().lower()
    if "@" in name:
        sub, _, parent = name.partition("@")
        if "." in parent:
            raise InvalidAddressError("invalid_name")
        name = f"{sub}.{parent}.iota" if sub else f"{parent}.iota"
    elif not name.endswith(".iota"):
        return None
    if len(name) > _MAX_NAME_LENGTH or not all(
        _LABEL.fullmatch(label) for label in name.split(".")
    ):
        raise InvalidAddressError("invalid_name")
    return name


def _iota(nanos: str | int) -> Decimal:
    return Decimal(nanos) / NANOS_PER_IOTA


def _timestamp(raw: dict[str, Any]) -> datetime:
    return datetime.fromtimestamp(int(raw["timestampMs"]) / 1000, UTC)


def _owner_address(owner: Any) -> str | None:
    return owner.get("AddressOwner") if isinstance(owner, dict) else None


def parse_transaction(
    raw: dict[str, Any], address: str, direction: Direction
) -> Transaction | None:
    """Convert a transaction block, or return None if it is not relevant.

    Incoming: someone else sent it and the wallet's IOTA balance went up.
    Outgoing: the wallet sent it and IOTA left the wallet, network fee aside.
    """
    timestamp = _timestamp(raw)
    if raw.get("balanceChanges") is None or not raw.get("transaction"):
        # Old ones can be pruned for good. A recent one is worth another try, or a
        # payment could be missed.
        if datetime.now(UTC) - timestamp > INCOMPLETE_GRACE:
            return None
        raise IotaApiError(f"Incomplete transaction {raw.get('digest')}")

    data = raw["transaction"]["data"]
    sender: str = data["sender"]
    if (sender == address) is not (direction is Direction.OUTGOING):
        return None

    changes: dict[str, int] = {}
    for change in raw["balanceChanges"]:
        owner = _owner_address(change["owner"])
        if owner and _IOTA_COIN.fullmatch(change["coinType"]):
            changes[owner] = changes.get(owner, 0) + int(change["amount"])
    net = changes.get(address, 0)

    # The wallet can pay the fee for someone else's transaction, and a fee can be
    # negative (storage rebate). Neither is a payment.
    fee = 0
    if data["gasData"]["owner"] == address:
        gas = raw["effects"]["gasUsed"]
        fee = (
            int(gas["computationCost"])
            + int(gas["storageCost"])
            - int(gas["storageRebate"])
        )
    received = net + fee

    if direction is Direction.INCOMING:
        if received <= 0:
            return None
        return Transaction(
            digest=raw["digest"],
            direction=direction,
            amount=_iota(received),
            timestamp=timestamp,
            counterparties=(sender,),
        )

    if received >= 0:
        return None
    commands = data["transaction"].get("transactions") or []
    calls = [c["MoveCall"] for c in commands if isinstance(c, dict) and "MoveCall" in c]
    return Transaction(
        digest=raw["digest"],
        direction=direction,
        amount=_iota(-received),
        timestamp=timestamp,
        counterparties=tuple(
            owner for owner, value in changes.items() if owner != address and value > 0
        ),
        fee=_iota(fee),
        is_stake=any(
            call["module"] in ("iota_system", "timelocked_staking")
            and call["function"] in _STAKE_FUNCTIONS
            for call in calls
        ),
    )


class IotaClient:
    """Client for one IOTA node."""

    def __init__(self, session: aiohttp.ClientSession, url: str) -> None:
        """Initialize the client."""
        self._session = session
        self._url = url

    async def _call(self, method: str, *params: Any) -> Any:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        try:
            async with self._session.post(
                self._url, json=payload, timeout=REQUEST_TIMEOUT
            ) as response:
                response.raise_for_status()
                body = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise IotaApiError(f"{method}: {err or type(err).__name__}") from err
        if not isinstance(body, dict):
            raise IotaApiError(f"{method}: unexpected response")
        if error := body.get("error"):
            raise IotaApiError(f"{method}: {error}")
        if "result" not in body:
            raise IotaApiError(f"{method}: response without result")
        return body["result"]

    async def resolve_name(self, name: str) -> str:
        """Return the address an IOTA name points to."""
        record = await self._call("iotax_iotaNamesLookup", name)
        # Expired names are unknown to the node, too.
        if record is None:
            raise InvalidAddressError("name_not_found")
        try:
            target = record["targetAddress"]
        except (KeyError, TypeError) as err:
            raise IotaApiError("Unexpected name format") from err
        if target is None:
            raise InvalidAddressError("name_without_address")
        if not isinstance(target, str) or not _ADDRESS.fullmatch(target):
            raise IotaApiError("Unexpected name format")
        return target

    async def get_balance(self, address: str) -> Decimal:
        """Return the liquid IOTA balance."""
        result = await self._call("iotax_getBalance", address)
        try:
            return _iota(result["totalBalance"])
        except (KeyError, TypeError, ArithmeticError) as err:
            raise IotaApiError("Unexpected balance format") from err

    async def get_stakes(self, address: str) -> StakeSummary:
        """Return normal and timelocked stake."""
        normal, timelocked = await asyncio.gather(
            self._call("iotax_getStakes", address),
            self._call("iotax_getTimelockedStakes", address),
        )
        totals = {"Active": 0, "Pending": 0}
        locked = reward = 0
        try:
            for is_locked, groups in ((False, normal), (True, timelocked)):
                for stake in (s for group in groups for s in group["stakes"]):
                    if stake["status"] not in totals:
                        continue
                    principal = int(stake["principal"])
                    totals[stake["status"]] += principal
                    reward += int(stake.get("estimatedReward") or 0)
                    if is_locked:
                        locked += principal
        except (KeyError, TypeError, ValueError) as err:
            raise IotaApiError("Unexpected stake format") from err
        return StakeSummary(
            active=_iota(totals["Active"]),
            pending=_iota(totals["Pending"]),
            timelocked=_iota(locked),
            estimated_reward=_iota(reward),
        )

    async def get_transactions(
        self, address: str, direction: Direction, cursor: str | None = None
    ) -> TransactionPage:
        """Return one page of transactions, newest first."""
        # Full nodes do not support the combined FromOrToAddress filter.
        key = "FromAddress" if direction is Direction.OUTGOING else "ToAddress"
        query = {
            "filter": {key: address},
            "options": {
                "showBalanceChanges": True,
                "showEffects": True,
                "showInput": True,
            },
        }
        result = await self._call(
            "iotax_queryTransactionBlocks", query, cursor, PAGE_SIZE, True
        )
        try:
            return TransactionPage(
                items=tuple(
                    (_timestamp(raw), parse_transaction(raw, address, direction))
                    for raw in result["data"]
                    # Not final yet; the next update sees it with a timestamp.
                    if raw.get("timestampMs")
                ),
                next_cursor=result.get("nextCursor")
                if result.get("hasNextPage")
                else None,
            )
        except (KeyError, TypeError, ValueError, ArithmeticError) as err:
            raise IotaApiError("Unexpected transaction format") from err
