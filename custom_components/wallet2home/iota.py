"""Client for the JSON-RPC API of the IOTA L1 (Rebased)."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from .client import (
    ADDRESS,
    PAGE_SIZE,
    Direction,
    InvalidAddressError,
    MoveCoin,
    NodeError,
    StakeSummary,
    Transaction,
    TransactionPage,
    WalletClient,
    build_transaction,
    has_gain,
    is_worth_retrying,
)

IOTA_COIN = MoveCoin(
    symbol="IOTA", price_id="iota", package="2", module="iota", decimals=9
)
_STAKE_FUNCTIONS = {
    "request_add_stake",
    "request_add_stake_mul_coin",
    "request_add_stake_non_entry",
}


def _timestamp(raw: dict[str, Any]) -> datetime:
    return datetime.fromtimestamp(int(raw["timestampMs"]) / 1000, UTC)


def _owner_address(owner: Any) -> str | None:
    return owner.get("AddressOwner") if isinstance(owner, dict) else None


def parse_transaction(
    raw: dict[str, Any], address: str, direction: Direction
) -> tuple[Transaction, ...]:
    """Convert a transaction block. The result is empty if it is not relevant."""
    timestamp = _timestamp(raw)
    if raw.get("balanceChanges") is None or not raw.get("transaction"):
        if is_worth_retrying(timestamp):
            raise NodeError(f"Incomplete transaction {raw.get('digest')}")
        return ()

    data = raw["transaction"]["data"]
    changes: dict[str, int] = {}
    for change in raw["balanceChanges"]:
        owner = _owner_address(change["owner"])
        if owner and IOTA_COIN.matches(change["coinType"]):
            changes[owner] = changes.get(owner, 0) + int(change["amount"])

    fee = 0
    if data["gasData"]["owner"] == address:
        gas = raw["effects"]["gasUsed"]
        fee = (
            int(gas["computationCost"])
            + int(gas["storageCost"])
            - int(gas["storageRebate"])
        )
    commands = data["transaction"].get("transactions") or []
    calls = [c["MoveCall"] for c in commands if isinstance(c, dict) and "MoveCall" in c]
    transaction = build_transaction(
        address,
        direction,
        coin=IOTA_COIN,
        digest=raw["digest"],
        timestamp=timestamp,
        sender=data["sender"],
        changes=changes,
        fee=fee,
        is_stake=any(
            call["module"] in ("iota_system", "timelocked_staking")
            and call["function"] in _STAKE_FUNCTIONS
            for call in calls
        ),
        is_swap=has_gain(
            (change["coinType"], int(change["amount"]))
            for change in raw["balanceChanges"]
            if _owner_address(change["owner"]) == address
            and not IOTA_COIN.matches(change["coinType"])
        ),
    )
    return (transaction,) if transaction else ()


class IotaClient(WalletClient):
    """Client for one IOTA node."""

    async def _call(self, method: str, *params: Any) -> Any:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        body = await self._post(payload, method)
        if error := body.get("error"):
            raise NodeError(f"{method}: {error}")
        if "result" not in body:
            raise NodeError(f"{method}: response without result")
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
            raise NodeError("Unexpected name format") from err
        if target is None:
            raise InvalidAddressError("name_without_address")
        if not isinstance(target, str) or not ADDRESS.fullmatch(target):
            raise NodeError("Unexpected name format")
        return target

    async def get_balances(self, address: str) -> Mapping[str, Decimal]:
        """Return the liquid IOTA balance."""
        result = await self._call("iotax_getBalance", address)
        try:
            return {IOTA_COIN.symbol: IOTA_COIN.amount(result["totalBalance"])}
        except (KeyError, TypeError, ArithmeticError) as err:
            raise NodeError("Unexpected balance format") from err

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
            raise NodeError("Unexpected stake format") from err
        coins = IOTA_COIN.amount
        return StakeSummary(
            active=coins(totals["Active"]),
            pending=coins(totals["Pending"]),
            timelocked=coins(locked),
            estimated_reward=coins(reward),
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
            raise NodeError("Unexpected transaction format") from err
