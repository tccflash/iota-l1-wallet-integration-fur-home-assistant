"""Client for the JSON-RPC API of Solana."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import heapq
import json
from typing import Any

import aiohttp

from . import base58
from .client import (
    Coin,
    Direction,
    InvalidAddressError,
    NodeError,
    RateLimitError,
    StakeSummary,
    Transaction,
    TransactionPage,
    WalletClient,
    has_gain,
    is_worth_retrying,
)

SOL_COIN = Coin(symbol="SOL", price_id="solana", decimals=9)
USDC_COIN = Coin(symbol="USDC", price_id="usd-coin", decimals=6, is_dollar=True)
# Anyone can create a token of this name, so only the one of Circle itself counts.
_USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"

_TOKEN_PROGRAM = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA"
_TOKEN_ACCOUNT_PROGRAM = "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL"
_STAKE_PROGRAM = "Stake11111111111111111111111111111111111111"
_STAKE_ACCOUNT_SIZE = 200
_STAKE_OWNER_OFFSET = 44  # who may withdraw it

_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
# The curve public keys are points on (Ed25519).
_PRIME = 2**255 - 19
_CURVE_D = -121665 * pow(121666, -1, _PRIME) % _PRIME

# Every transaction needs a request of its own, and the public node answers only 10
# requests of a kind within 10 seconds.
MAX_CALLS = 8
CALLS_PERIOD = 10.0
_LIMITED = ("getSignaturesForAddress", "getTransaction")
# Others behind the same internet connection use up the limit as well.
_ATTEMPTS = 4
_TRANSACTIONS_PER_PAGE = 10
# Both directions are read from the same page.
_PAGE_LIFETIME = 5.0
_MAX_CACHED = 500
# The node answers at once from its latest data, but takes up to 30 seconds if it has to
# search the archive, because an account had fewer transactions lately than asked for.
# That is the normal case, so the search ends at a transaction of a block that is old
# enough. Any transaction will do. This many slots are at least 10 minutes.
_LIMIT_AGE_SLOTS = 4000
_LIMIT_LIFETIME = timedelta(minutes=30)
# Stake only changes every two days or so.
_STAKES_LIFETIME = timedelta(minutes=10)

type _Parsed = Mapping[Direction, tuple[Transaction, ...]]

# When the last calls were made or will be made, by node and method. All wallets share
# the limit of a node.
_calls: dict[tuple[str, str], deque[float]] = {}
# What is known about final transactions, which never change, by wallet and signature. The
# newest are read again and again, also after the entry is reloaded for a new item.
_transactions: dict[str, dict[str, _Parsed]] = {}
# A transaction that is old enough and when it was looked up, by node.
_old_transactions: dict[str, tuple[datetime, str]] = {}
# The transaction up to which everything was processed, by node and wallet.
_handled: dict[tuple[str, str], str] = {}

type _Page = tuple[tuple[tuple[datetime, _Parsed], ...], str | None]
_IRRELEVANT: _Parsed = {Direction.INCOMING: (), Direction.OUTGOING: ()}


def _is_public_key(data: bytes) -> bool:
    """Return whether the bytes are a point on the curve.

    Wallets are. Accounts that belong to a program, like token accounts, never are.
    """
    y = int.from_bytes(data, "little") % 2**255 % _PRIME
    x_squared = (y * y - 1) * pow(_CURVE_D * y * y + 1, -1, _PRIME) % _PRIME
    return x_squared == 0 or pow(x_squared, (_PRIME - 1) // 2, _PRIME) == 1


def normalize_address(value: str) -> str:
    """Return the address if it is valid. Upper and lower case make a difference."""
    address = value.strip()
    data = base58.decode(address, _ALPHABET) if len(address) <= 44 else None
    if data is None or len(data) != 32:
        raise InvalidAddressError("invalid_sol_address")
    # There is no checksum, but this also notices every other typo.
    if not _is_public_key(data):
        raise InvalidAddressError("no_sol_wallet")
    return address


def token_account(address: str) -> str:
    """Return the account that receives the wallet's USDC.

    It follows from the wallet's address, and wallet apps send there. A payment does not
    have to mention the wallet itself.
    """
    owner, token_program, mint, program = (
        base58.decode(text, _ALPHABET) or b""
        for text in (address, _TOKEN_PROGRAM, _USDC_MINT, _TOKEN_ACCOUNT_PROGRAM)
    )
    for bump in range(255, -1, -1):
        data = sha256(
            owner
            + token_program
            + mint
            + bytes([bump])
            + program
            + b"ProgramDerivedAddress"
        ).digest()
        if not _is_public_key(data):
            return base58.encode(data, _ALPHABET)
    raise ValueError("no account")  # practically impossible


def _token_changes(meta: Mapping[str, Any]) -> dict[str, int]:
    """Return the change of the USDC balance by owner."""
    changes: dict[str, int] = {}
    for key, sign in (("preTokenBalances", -1), ("postTokenBalances", 1)):
        for balance in meta[key] or ():
            if balance["mint"] == _USDC_MINT:
                owner = balance["owner"]
                changes[owner] = changes.get(owner, 0) + sign * int(
                    balance["uiTokenAmount"]["amount"]
                )
    return changes


def _is_swap(
    meta: Mapping[str, Any], address: str, sent: int, deltas: Sequence[int]
) -> bool:
    """Return whether the wallet got a token for the SOL it sent.

    `deltas` are the changes in SOL by account index.
    """
    own = [
        (balance, sign)
        for key, sign in (("preTokenBalances", -1), ("postTokenBalances", 1))
        for balance in meta[key] or ()
        if balance.get("owner") == address
    ]
    # SOL in the wallet's own token accounts was not spent. It is the deposit for a new
    # account, or was only wrapped.
    kept = sum(deltas[index] for index in {b["accountIndex"] for b, _ in own})
    return sent > kept and has_gain(
        (balance["mint"], sign * int(balance["uiTokenAmount"]["amount"]))
        for balance, sign in own
        # Without decimals it is a single piece (NFT).
        if balance["uiTokenAmount"]["decimals"] > 0
    )


def parse_transaction(
    raw: dict[str, Any], digest: str, timestamp: datetime, address: str
) -> _Parsed:
    """Convert a transaction, as seen from the wallet in both directions."""
    meta, message = raw["meta"], raw["transaction"]["message"]
    if meta["err"] is not None:
        return _IRRELEVANT
    keys = [key["pubkey"] for key in message["accountKeys"]]
    changes = {
        key: after - before
        for key, before, after in zip(
            keys, meta["preBalances"], meta["postBalances"], strict=True
        )
    }
    token_changes = _token_changes(meta)

    def senders(values: Mapping[str, int]) -> tuple[str, ...]:
        """Return who paid. The fee can be paid by someone else."""
        sender = min(values, key=lambda key: values[key])
        return (sender if values[sender] < 0 else keys[0],)

    # What the wallet signed is its own doing, for example a swap or unstaking.
    if not any(
        key["pubkey"] == address and key["signer"] for key in message["accountKeys"]
    ):
        return {
            Direction.OUTGOING: (),
            Direction.INCOMING: tuple(
                Transaction(
                    digest=digest,
                    direction=Direction.INCOMING,
                    amount=coin.amount(values[address]),
                    coin=coin.symbol,
                    timestamp=timestamp,
                    counterparties=senders(values),
                )
                for coin, values in ((SOL_COIN, changes), (USDC_COIN, token_changes))
                if values.get(address, 0) > 0
            ),
        }

    fee = meta["fee"] if keys[0] == address else 0
    sent = -changes[address] - fee
    # Sending USDC can cost SOL as well: a deposit for the recipient's new account.
    if sent <= 0 or token_changes.get(address, 0) < 0:
        return _IRRELEVANT
    return {
        Direction.INCOMING: (),
        Direction.OUTGOING: (
            Transaction(
                digest=digest,
                direction=Direction.OUTGOING,
                amount=SOL_COIN.amount(sent),
                coin=SOL_COIN.symbol,
                timestamp=timestamp,
                counterparties=tuple(
                    key
                    for key, value in changes.items()
                    if key != address and value > 0
                ),
                fee=SOL_COIN.amount(fee),
                is_stake=any(
                    instruction["programId"] == _STAKE_PROGRAM
                    for instruction in message["instructions"]
                ),
                is_swap=_is_swap(
                    meta,
                    address,
                    sent,
                    [
                        after - before
                        for before, after in zip(
                            meta["preBalances"], meta["postBalances"], strict=True
                        )
                    ],
                ),
            ),
        ),
    }


class SolanaClient(WalletClient):
    """Client for one Solana node. Made for a single wallet."""

    # Few, because all of them have to wait for the limit.
    max_pages_new = 1
    max_pages_catch_up = 20
    timeout = 60

    def __init__(self, session: aiohttp.ClientSession, url: str) -> None:
        """Initialize the client."""
        super().__init__(session, url)
        self._lock = asyncio.Lock()
        self._pages: dict[str | None, tuple[float, _Page]] = {}
        self._stakes: tuple[datetime, StakeSummary] | None = None
        # Where the current search ends, and where it may end once all is processed.
        self._until: str | None = None
        self._next_until: str | None = None

    def start_over(self, address: str) -> None:
        """Look for the last transactions of a new wallet without a limit."""
        _handled.pop((self._url, address), None)

    def all_handled(self, address: str) -> None:
        """Let the next search end later."""
        if self._next_until:
            _handled[self._url, address] = self._next_until

    async def _find_old_transaction(self) -> str | None:
        """Return a transaction that is at least 10 minutes old."""
        now = datetime.now(UTC)
        found = _old_transactions.get(self._url)
        if found and now - found[0] < _LIMIT_LIFETIME:
            return found[1]
        final = {"commitment": "finalized"}
        try:
            slot = await self._call("getSlot", final)
            slots = await self._call(
                "getBlocksWithLimit", max(slot - _LIMIT_AGE_SLOTS, 0), 1, final
            )
            block = await self._call(
                "getBlock",
                slots[0],
                {
                    "transactionDetails": "signatures",
                    "rewards": False,
                    "maxSupportedTransactionVersion": 1,
                    **final,
                },
            )
            signature = block["signatures"][0]
        except (NodeError, IndexError, KeyError, TypeError):
            # Only slower without it. An even older one is fine as well.
            return found[1] if found else None
        _old_transactions[self._url] = (now, signature)
        return signature

    async def _call(self, method: str, *params: Any) -> Any:
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        for attempt in range(1, _ATTEMPTS + 1):
            if method in _LIMITED:
                await self._wait_for_limit(method)
            try:
                body = await self._post(payload, method)
                break
            except RateLimitError:
                if attempt == _ATTEMPTS:
                    raise
                await asyncio.sleep(CALLS_PERIOD / 2)
        if "result" not in body:
            raise NodeError(f"{method}: {body.get('error')}")
        return body["result"]

    async def _wait_for_limit(self, method: str) -> None:
        now = asyncio.get_running_loop().time()
        calls = _calls.setdefault((self._url, method), deque())
        while len(calls) >= MAX_CALLS:
            now = max(now, calls.popleft() + CALLS_PERIOD)
        calls.append(now)
        await asyncio.sleep(max(0.0, now - asyncio.get_running_loop().time()))

    async def resolve_name(self, name: str) -> str:
        """Names are not supported on this network."""
        raise InvalidAddressError("name_not_found")

    async def get_balances(self, address: str) -> Mapping[str, Decimal]:
        """Return the balance of each coin by symbol."""
        balance, accounts = await asyncio.gather(
            self._call("getBalance", address, {"commitment": "finalized"}),
            self._call(
                "getTokenAccountsByOwner",
                address,
                {"mint": _USDC_MINT},
                {"encoding": "jsonParsed", "commitment": "finalized"},
            ),
        )
        try:
            return {
                SOL_COIN.symbol: SOL_COIN.amount(balance["value"]),
                USDC_COIN.symbol: USDC_COIN.amount(
                    sum(
                        int(
                            account["account"]["data"]["parsed"]["info"]["tokenAmount"][
                                "amount"
                            ]
                        )
                        for account in accounts["value"]
                    )
                ),
            }
        except (KeyError, TypeError, ValueError, ArithmeticError) as err:
            raise NodeError("Unexpected balance format") from err

    async def get_stakes(self, address: str) -> StakeSummary:
        """Return the stake. Rewards are added to it by the network."""
        now = datetime.now(UTC)
        if self._stakes and now - self._stakes[0] < _STAKES_LIFETIME:
            return self._stakes[1]
        try:
            stakes = await self._read_stakes(address)
        except NodeError:
            # No reason to miss a payment.
            if self._stakes:
                return self._stakes[1]
            raise
        self._stakes = (now, stakes)
        return stakes

    async def _read_stakes(self, address: str) -> StakeSummary:
        epoch, accounts = await asyncio.gather(
            self._call("getEpochInfo", {"commitment": "finalized"}),
            self._call(
                "getProgramAccounts",
                _STAKE_PROGRAM,
                {
                    "encoding": "jsonParsed",
                    "commitment": "finalized",
                    "filters": [
                        {"dataSize": _STAKE_ACCOUNT_SIZE},
                        {"memcmp": {"offset": _STAKE_OWNER_OFFSET, "bytes": address}},
                    ],
                },
            ),
        )
        active = pending = 0
        try:
            for item in accounts:
                account = item["account"]
                stake = account["data"]["parsed"]["info"].get("stake")
                if stake and int(stake["delegation"]["activationEpoch"]) < epoch[
                    "epoch"
                ] <= int(stake["delegation"]["deactivationEpoch"]):
                    active += account["lamports"]
                else:
                    pending += account["lamports"]
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            raise NodeError("Unexpected stake format") from err
        return StakeSummary(
            active=SOL_COIN.amount(active), pending=SOL_COIN.amount(pending)
        )

    async def get_transactions(
        self, address: str, direction: Direction, cursor: str | None = None
    ) -> TransactionPage:
        """Return one page of transactions, newest first."""
        async with self._lock:
            now = asyncio.get_running_loop().time()
            read, page = self._pages.get(cursor, (0.0, None))
            if page is None or now - read > _PAGE_LIFETIME:
                try:
                    page = await self._read_page(address, cursor)
                except (
                    AttributeError,
                    IndexError,
                    KeyError,
                    TypeError,
                    ValueError,
                    ArithmeticError,
                ) as err:
                    raise NodeError("Unexpected transaction format") from err
                now = asyncio.get_running_loop().time()
                self._pages = {
                    key: value
                    for key, value in self._pages.items()
                    if now - value[0] <= _PAGE_LIFETIME
                } | {cursor: (now, page)}
        items, next_cursor = page
        return TransactionPage(
            items=tuple((timestamp, parsed[direction]) for timestamp, parsed in items),
            next_cursor=next_cursor,
        )

    async def _read_page(self, address: str, cursor: str | None) -> _Page:
        """Read the transactions of the wallet and of its USDC account together."""
        if cursor is None:
            self._next_until = await self._find_old_transaction()
            self._until = _handled.get((self._url, address))
        # The signature each account's list goes on after, None is the newest.
        before: dict[str, str | None] = (
            json.loads(cursor)
            if cursor
            else {address: None, token_account(address): None}
        )
        found: list[list[dict[str, Any]]] = await asyncio.gather(
            *(
                self._call(
                    "getSignaturesForAddress",
                    account,
                    {
                        "limit": _TRANSACTIONS_PER_PAGE,
                        "commitment": "finalized",
                        **({"before": signature} if signature else {}),
                        **({"until": self._until} if self._until else {}),
                    },
                )
                for account, signature in before.items()
            )
        )
        lists = dict(zip(before, found, strict=True))
        page: dict[str, dict[str, Any]] = {}
        for entry in heapq.merge(*lists.values(), key=lambda entry: -entry["slot"]):
            if len(page) == _TRANSACTIONS_PER_PAGE:
                break
            page.setdefault(entry["signature"], entry)

        following: dict[str, str | None] = {}
        for account, entries in lists.items():
            position = before[account]
            for entry in entries:
                if entry["signature"] not in page:
                    following[account] = position
                    break
                position = entry["signature"]
            else:
                if len(entries) == _TRANSACTIONS_PER_PAGE:
                    following[account] = position

        items = []
        for signature, entry in page.items():
            # Not known yet; the next update sees it.
            if entry["blockTime"] is None:
                continue
            timestamp = datetime.fromtimestamp(entry["blockTime"], UTC)
            # A failed one only costs the fee.
            parsed = (
                _IRRELEVANT
                if entry["err"] is not None
                else await self._read_transaction(signature, timestamp, address)
            )
            items.append((timestamp, parsed))
        return tuple(items), json.dumps(following) if following else None

    async def _read_transaction(
        self, signature: str, timestamp: datetime, address: str
    ) -> _Parsed:
        cache = _transactions.setdefault(address, {})
        if (known := cache.pop(signature, None)) is None:
            raw = await self._call(
                "getTransaction",
                signature,
                {
                    "encoding": "jsonParsed",
                    "commitment": "finalized",
                    "maxSupportedTransactionVersion": 1,
                },
            )
            if raw is None:
                if is_worth_retrying(timestamp):
                    raise NodeError(f"Incomplete transaction {signature}")
                known = _IRRELEVANT
            else:
                known = parse_transaction(raw, signature, timestamp, address)
        # The most recently used are at the end.
        cache[signature] = known
        while len(cache) > _MAX_CACHED:
            del cache[next(iter(cache))]
        return known
