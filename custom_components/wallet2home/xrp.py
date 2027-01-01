"""Client for the JSON-RPC API of the XRP Ledger."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
from typing import Any

from . import base58
from .client import (
    PAGE_SIZE,
    Coin,
    Direction,
    InvalidAddressError,
    NodeError,
    StakeSummary,
    Transaction,
    TransactionPage,
    WalletClient,
    is_worth_retrying,
)

XRP_COIN = Coin(symbol="XRP", price_id="ripple", decimals=6)
# The ledger allows more decimals, but nobody pays such an amount.
RLUSD_COIN = Coin(symbol="RLUSD", price_id="ripple-usd", decimals=6, is_dollar=True)
# Anyone can issue a coin of this name, so only the one of Ripple itself counts.
_RLUSD_CURRENCY = b"RLUSD".hex().upper().ljust(40, "0")
_RLUSD_ISSUER = "rMxCKbEDwqr76QuheSUMdEGf4B9xJ8m5De"

_ALPHABET = "rpshnaf39wBUDNEGHJKLM4PQRST7VWXYZ2bcdeCg65jkm8oFqi1tuvAxyz"
_SUCCESS = "tesSUCCESS"
_NO_ACCOUNT = "actNotFound"


def _decode(address: str) -> bytes | None:
    """Return what an address holds, or None if it has a typo."""
    if (data := base58.decode(address, _ALPHABET)) is None:
        return None
    payload, checksum = data[:-4], data[-4:]
    return (
        payload if sha256(sha256(payload).digest()).digest()[:4] == checksum else None
    )


def normalize_address(value: str) -> str:
    """Return the address if it is valid. Upper and lower case make a difference."""
    address = value.strip()
    if len(address) > 60:
        raise InvalidAddressError("invalid_xrp_address")
    payload = _decode(address)
    if payload and len(payload) == 21 and payload[0] == 0:
        return address
    # Address and destination tag in one, as some exchanges show it.
    if payload and len(payload) == 31 and payload[:2] == b"\x05\x44":
        raise InvalidAddressError("x_address")
    raise InvalidAddressError("invalid_xrp_address")


def _is_rlusd(amount: Mapping[str, Any], issuer_key: str = "issuer") -> bool:
    return (
        amount.get("currency") == _RLUSD_CURRENCY
        and amount.get(issuer_key) == _RLUSD_ISSUER
    )


def _parse_amount(amount: Any) -> tuple[Coin, Decimal] | None:
    """Return coin and amount, or None for any other token."""
    if isinstance(amount, str):
        return XRP_COIN, XRP_COIN.amount(amount)
    return (RLUSD_COIN, Decimal(amount["value"])) if _is_rlusd(amount) else None


def _balance_change(meta: Mapping[str, Any], address: str) -> int:
    """Return how much XRP the wallet has more or less afterwards, in drops."""
    for wrapper in meta["AffectedNodes"]:
        ((_, node),) = wrapper.items()
        final = node.get("FinalFields") or {}
        if (
            node["LedgerEntryType"] == "AccountRoot"
            and final.get("Account") == address
            and (before := (node.get("PreviousFields") or {}).get("Balance"))
        ):
            return int(final["Balance"]) - int(before)
    return 0


def _got_token(meta: Mapping[str, Any], address: str) -> bool:
    """Return whether the wallet has more of any token afterwards."""
    for wrapper in meta["AffectedNodes"]:
        ((_, node),) = wrapper.items()
        if node["LedgerEntryType"] != "RippleState":
            continue
        final = node.get("NewFields") or node.get("FinalFields") or {}
        previous = (node.get("PreviousFields") or {}).get("Balance")
        if "NewFields" not in node and previous is None:
            continue
        change = Decimal(final["Balance"]["value"]) - Decimal(
            previous["value"] if previous else 0
        )
        # The balance is stated from the view of the "low" side of the two.
        if (final["LowLimit"]["issuer"] == address and change > 0) or (
            final["HighLimit"]["issuer"] == address and change < 0
        ):
            return True
    return False


def parse_transaction(
    raw: dict[str, Any], timestamp: datetime, address: str, direction: Direction
) -> tuple[Transaction, ...]:
    """Convert a transaction. The result is empty if it is not relevant."""
    tx, meta = raw["tx_json"], raw["meta"]
    sender, recipient = tx["Account"], tx.get("Destination")
    # A failed transaction is on the ledger as well. It only costs the fee.
    if meta["TransactionResult"] != _SUCCESS or (sender == address) is not (
        direction is Direction.OUTGOING
    ):
        return ()

    if direction is Direction.INCOMING:
        # Others can also change the balance by trading with the wallet's offers.
        if tx["TransactionType"] != "Payment" or recipient != address:
            return ()
        # Less than the stated amount can arrive ("partial payment"), which is used
        # for fraud. Only what was really delivered counts.
        delivered = meta.get("delivered_amount")
        if delivered is None or delivered == "unavailable":
            if is_worth_retrying(timestamp):
                raise NodeError(f"Incomplete transaction {raw['hash']}")
            return ()
        parsed = _parse_amount(delivered)
        if parsed is None or parsed[1] <= 0:
            return ()
        return (
            Transaction(
                digest=raw["hash"],
                direction=direction,
                amount=parsed[1],
                coin=parsed[0].symbol,
                timestamp=timestamp,
                counterparties=(sender,),
            ),
        )

    # Someone else can be allowed to act for the wallet, and pays the fee then.
    fee = 0 if tx.get("Delegate") else int(tx["Fee"])
    sent = -_balance_change(meta, address) - fee
    if sent <= 0:
        return ()
    return (
        Transaction(
            digest=raw["hash"],
            direction=direction,
            amount=XRP_COIN.amount(sent),
            coin=XRP_COIN.symbol,
            timestamp=timestamp,
            counterparties=(recipient,) if recipient else (),
            fee=XRP_COIN.amount(fee),
            # Other types put coins into a pool, for example.
            is_swap=tx["TransactionType"] in ("OfferCreate", "Payment")
            and _got_token(meta, address),
        ),
    )


class XrpClient(WalletClient):
    """Client for one server of the XRP Ledger."""

    async def _call(self, method: str, **params: Any) -> dict[str, Any] | None:
        """Return the result, or None if the address never received any XRP."""
        payload = {"method": method, "params": [{"api_version": 2, **params}]}
        result = (await self._post(payload, method)).get("result")
        if not isinstance(result, dict):
            raise NodeError(f"{method}: response without result")
        if result.get("error") == _NO_ACCOUNT:
            return None
        if result.get("status") != "success":
            raise NodeError(f"{method}: {result.get('error')}")
        return result

    async def resolve_name(self, name: str) -> str:
        """Names are not supported on this network."""
        raise InvalidAddressError("name_not_found")

    async def get_balances(self, address: str) -> Mapping[str, Decimal]:
        """Return the balance of each coin by symbol, including the XRP reserve."""
        account, lines = await asyncio.gather(
            self._call("account_info", account=address, ledger_index="validated"),
            self._call(
                "account_lines",
                account=address,
                peer=_RLUSD_ISSUER,
                ledger_index="validated",
            ),
        )
        try:
            return {
                XRP_COIN.symbol: XRP_COIN.amount(
                    account["account_data"]["Balance"] if account else 0
                ),
                RLUSD_COIN.symbol: sum(
                    (
                        Decimal(line["balance"])
                        for line in (lines["lines"] if lines else ())
                        if _is_rlusd(line, "account")
                    ),
                    Decimal(0),
                ),
            }
        except (KeyError, TypeError, ArithmeticError) as err:
            raise NodeError("Unexpected balance format") from err

    async def get_stakes(self, address: str) -> StakeSummary:
        """Return nothing: there is no staking on this network."""
        return StakeSummary(active=Decimal(0), pending=Decimal(0))

    async def get_transactions(
        self, address: str, direction: Direction, cursor: str | None = None
    ) -> TransactionPage:
        """Return one page of transactions, newest first."""
        # There is no filter for the direction. -1 stands for all validated ledgers.
        result = await self._call(
            "account_tx",
            account=address,
            ledger_index_min=-1,
            ledger_index_max=-1,
            limit=PAGE_SIZE,
            **({"marker": json.loads(cursor)} if cursor else {}),
        )
        if result is None:
            return TransactionPage(items=(), next_cursor=None)
        try:
            items: list[tuple[datetime, tuple[Transaction, ...]]] = []
            for raw in result["transactions"]:
                # Not final yet; the next update sees it.
                if raw["validated"] is not True:
                    continue
                timestamp = datetime.fromisoformat(raw["close_time_iso"])
                items.append(
                    (timestamp, parse_transaction(raw, timestamp, address, direction))
                )
            marker = result.get("marker")
        except (
            AttributeError,
            KeyError,
            TypeError,
            ValueError,
            ArithmeticError,
        ) as err:
            raise NodeError("Unexpected transaction format") from err
        return TransactionPage(
            items=tuple(items), next_cursor=json.dumps(marker) if marker else None
        )
