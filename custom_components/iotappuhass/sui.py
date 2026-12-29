"""Client for the GraphQL RPC of Sui."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import re
from typing import Any

from .client import (
    ADDRESS,
    PAGE_SIZE,
    Direction,
    InvalidAddressError,
    NodeError,
    StakeSummary,
    Transaction,
    TransactionPage,
    WalletClient,
    build_transaction,
    coins,
    is_worth_retrying,
)

_SUI_COIN = re.compile(r"0x0*2::sui::SUI")
_STAKE_FUNCTIONS = {
    "request_add_stake",
    "request_add_stake_mul_coin",
    "request_add_stake_non_entry",
}

_NAME = "query Name($name: String!) { nameRecord(name: $name) { target { address } } }"

_BALANCE = """query Balance($address: SuiAddress!) {
  address(address: $address) { balance(coinType: "0x2::sui::SUI") { totalBalance } }
}"""

_STAKES = """query Stakes($address: SuiAddress!, $cursor: String) {
  epoch { epochId }
  address(address: $address) {
    objects(first: 50, after: $cursor, filter: {type: "0x3::staking_pool::StakedSui"}) {
      pageInfo { hasNextPage endCursor }
      nodes { contents { json } }
    }
  }
}"""

_CHANGES = """pageInfo { hasNextPage endCursor }
          nodes { amount coinType { repr } owner { address } }"""

_TRANSACTIONS = f"""query Transactions(
  $filter: TransactionFilter!, $size: Int!, $cursor: String
) {{
  transactions(last: $size, before: $cursor, filter: $filter) {{
    pageInfo {{ hasPreviousPage startCursor }}
    nodes {{
      digest
      sender {{ address }}
      gasInput {{ gasSponsor {{ address }} }}
      kind {{
        ... on ProgrammableTransaction {{
          commands(first: 50) {{
            nodes {{ ... on MoveCallCommand {{ function {{ name module {{ name }} }} }} }}
          }}
        }}
      }}
      effects {{
        timestamp
        gasEffects {{ gasSummary {{ computationCost storageCost storageRebate }} }}
        balanceChanges(first: 50) {{
          {_CHANGES}
        }}
      }}
    }}
  }}
}}"""

_MORE_CHANGES = f"""query Changes($digest: String!, $cursor: String) {{
  transaction(digest: $digest) {{
    effects {{
      balanceChanges(first: 50, after: $cursor) {{
          {_CHANGES}
      }}
    }}
  }}
}}"""


def _timestamp(raw: dict[str, Any]) -> datetime | None:
    value = (raw.get("effects") or {}).get("timestamp")
    return datetime.fromisoformat(value) if value else None


def parse_transaction(
    raw: dict[str, Any],
    changes: list[dict[str, Any]],
    timestamp: datetime,
    address: str,
    direction: Direction,
) -> Transaction | None:
    """Convert a transaction, or return None if it is not relevant."""
    # The network itself is the sender of system transactions.
    if raw["sender"] is None:
        return None
    totals: dict[str, int] = {}
    for change in changes:
        owner = change["owner"] and change["owner"]["address"]
        if owner and _SUI_COIN.fullmatch(change["coinType"]["repr"]):
            totals[owner] = totals.get(owner, 0) + int(change["amount"])

    fee = 0
    if raw["gasInput"]["gasSponsor"]["address"] == address:
        gas = raw["effects"]["gasEffects"]["gasSummary"]
        fee = (
            int(gas["computationCost"])
            + int(gas["storageCost"])
            - int(gas["storageRebate"])
        )
    commands = ((raw["kind"] or {}).get("commands") or {}).get("nodes", ())
    calls = [c["function"] for c in commands if c.get("function")]
    return build_transaction(
        address,
        direction,
        digest=raw["digest"],
        timestamp=timestamp,
        sender=raw["sender"]["address"],
        changes=totals,
        fee=fee,
        is_stake=any(
            call["module"]["name"] == "sui_system" and call["name"] in _STAKE_FUNCTIONS
            for call in calls
        ),
    )


class SuiClient(WalletClient):
    """Client for one Sui GraphQL service."""

    async def _query(self, query: str, **variables: Any) -> dict[str, Any]:
        what = query.split("(", 1)[0]
        body = await self._post({"query": query, "variables": variables}, what)
        # With an error, the data is missing or incomplete.
        if errors := body.get("errors"):
            raise NodeError(f"{what}: {errors}")
        if not isinstance(data := body.get("data"), dict):
            raise NodeError(f"{what}: response without data")
        return data

    async def resolve_name(self, name: str) -> str:
        """Return the address a SuiNS name points to."""
        record = (await self._query(_NAME, name=name)).get("nameRecord")
        if record is None:
            raise InvalidAddressError("name_not_found")
        try:
            target = record["target"] and record["target"]["address"]
        except (KeyError, TypeError) as err:
            raise NodeError("Unexpected name format") from err
        if target is None:
            raise InvalidAddressError("name_without_address")
        if not isinstance(target, str) or not ADDRESS.fullmatch(target):
            raise NodeError("Unexpected name format")
        return target

    async def get_balance(self, address: str) -> Decimal:
        """Return the liquid SUI balance."""
        data = await self._query(_BALANCE, address=address)
        try:
            return coins(data["address"]["balance"]["totalBalance"])
        except (KeyError, TypeError, ArithmeticError) as err:
            raise NodeError("Unexpected balance format") from err

    async def get_stakes(self, address: str) -> StakeSummary:
        """Return the stake. The rewards are not part of the answer."""
        active = pending = 0
        cursor: str | None = None
        while True:
            data = await self._query(_STAKES, address=address, cursor=cursor)
            try:
                epoch = int(data["epoch"]["epochId"])
                objects = data["address"]["objects"]
                for node in objects["nodes"]:
                    stake = node["contents"]["json"]
                    principal = int(stake["principal"])
                    if int(stake["stake_activation_epoch"]) > epoch:
                        pending += principal
                    else:
                        active += principal
                page = objects["pageInfo"]
                following = page["endCursor"] if page["hasNextPage"] else None
            except (KeyError, TypeError, ValueError) as err:
                raise NodeError("Unexpected stake format") from err
            if following is None:
                return StakeSummary(active=coins(active), pending=coins(pending))
            if following == cursor:
                raise NodeError("Stakes: no progress")
            cursor = following

    async def _get_changes(self, raw: dict[str, Any]) -> list[dict[str, Any]]:
        """Return all balance changes: one transaction can pay hundreds of wallets."""
        page = raw["effects"]["balanceChanges"]
        changes = list(page["nodes"])
        cursor: str | None = None
        while page["pageInfo"]["hasNextPage"]:
            following = page["pageInfo"]["endCursor"]
            if following is None or following == cursor:
                raise NodeError("Changes: no progress")
            cursor = following
            data = await self._query(_MORE_CHANGES, digest=raw["digest"], cursor=cursor)
            page = data["transaction"]["effects"]["balanceChanges"]
            changes += page["nodes"]
        return changes

    async def get_transactions(
        self, address: str, direction: Direction, cursor: str | None = None
    ) -> TransactionPage:
        """Return one page of transactions, newest first."""
        # There is no filter for the recipient only.
        key = "sentAddress" if direction is Direction.OUTGOING else "affectedAddress"
        data = await self._query(
            _TRANSACTIONS, filter={key: address}, size=PAGE_SIZE, cursor=cursor
        )
        items: list[tuple[datetime, Transaction | None]] = []
        try:
            page = data["transactions"]
            for raw in reversed(page["nodes"]):
                # Not final yet; the next update sees it with a timestamp.
                if (timestamp := _timestamp(raw)) is None:
                    continue
                transaction = None
                if raw["effects"].get("balanceChanges") is not None:
                    changes = await self._get_changes(raw)
                    transaction = parse_transaction(
                        raw, changes, timestamp, address, direction
                    )
                elif is_worth_retrying(timestamp):
                    raise NodeError(f"Incomplete transaction {raw['digest']}")
                items.append((timestamp, transaction))
            info = page["pageInfo"]
            return TransactionPage(
                items=tuple(items),
                next_cursor=info["startCursor"] if info["hasPreviousPage"] else None,
            )
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            raise NodeError("Unexpected transaction format") from err
