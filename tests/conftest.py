"""Fixtures: in-memory IOTA, Sui, Solana and XRP Ledger nodes behind Home Assistant's HTTP mock."""

from datetime import UTC, datetime
import json
import re

from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.wallet2home.const import DOMAIN
from custom_components.wallet2home.networks import NETWORKS
from custom_components.wallet2home.solana import token_account
from custom_components.wallet2home.price import PRICE_URL

ME = "0x" + "a1" * 32
OTHER = "0x" + "b2" * 32
IOTA = "0x2::iota::IOTA"
SUI = "0x" + "2".zfill(64) + "::sui::SUI"
USDC = "0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC"

XRP_ME = "rG1QQv2nh2gr7RCZ1P8YYcBUKCCN633jCn"
XRP_OTHER = "rPT1Sjq2YGrBMTttX4GZHjKu9dyfzbpAYe"
RLUSD_ISSUER = "rMxCKbEDwqr76QuheSUMdEGf4B9xJ8m5De"
RLUSD_CURRENCY = "524C555344000000000000000000000000000000"


def tx(digest, sender, changes, *, when=1_700_000_000_000, fee=1_000_000, calls=()):
    """Build a transaction block as the node returns it."""
    return {
        "digest": digest,
        "timestampMs": str(when),
        "transaction": {
            "data": {
                "sender": sender,
                "gasData": {"owner": sender},
                "transaction": {
                    "kind": "ProgrammableTransaction",
                    "transactions": [{"MoveCall": call} for call in calls],
                },
            }
        },
        "effects": {
            "gasUsed": {
                "computationCost": str(fee),
                "storageCost": "2000",
                "storageRebate": "2000",
            }
        },
        "balanceChanges": [
            {"owner": {"AddressOwner": owner}, "coinType": coin, "amount": str(amount)}
            for owner, coin, amount in changes
        ],
    }


class FakeNode:
    """Answers the JSON-RPC methods the integration uses."""

    def __init__(self):
        self.balance = "1234567890123"
        self.stakes = []
        self.timelocked = []
        self.outgoing = []  # newest first
        self.incoming = []
        self.names = {}  # name: address, or None if not linked
        self.failing = set()
        self.queries = 0

    async def handle(self, method, url, data):
        from pytest_homeassistant_custom_component.test_util.aiohttp import (
            AiohttpClientMockResponse,
        )

        request = data if isinstance(data, dict) else json.loads(data)
        name, params = request["method"], request["params"]
        if name in self.failing:
            body = {"error": {"code": -32000, "message": "boom"}}
        else:
            body = {"result": self.result(name, params)}
        return AiohttpClientMockResponse(method, url, json={"jsonrpc": "2.0", **body})

    def result(self, name, params):
        if name == "iotax_getBalance":
            return {
                "coinType": IOTA,
                "coinObjectCount": 1,
                "totalBalance": self.balance,
            }
        if name == "iotax_getStakes":
            return self.stakes
        if name == "iotax_getTimelockedStakes":
            return self.timelocked
        if name == "iotax_iotaNamesLookup":
            if params[0] not in self.names:
                return None
            return {"nftId": OTHER, "targetAddress": self.names[params[0]], "data": {}}
        assert name == "iotax_queryTransactionBlocks"
        self.queries += 1
        query, cursor, limit, descending = params
        assert descending is True
        data = self.outgoing if "FromAddress" in query["filter"] else self.incoming
        digests = [t["digest"] for t in data]
        start = digests.index(cursor) + 1 if cursor else 0
        page = data[start : start + limit]
        return {
            "data": page,
            "nextCursor": page[-1]["digest"] if page else cursor,
            "hasNextPage": start + limit < len(data),
        }


def sui_tx(
    digest, sender, changes, *, when="2023-11-14T22:13:20Z", sponsor=None, calls=()
):
    """Build a transaction as the Sui GraphQL service returns it."""
    return {
        "digest": digest,
        "sender": sender and {"address": sender},
        "gasInput": {"gasSponsor": sender and {"address": sponsor or sender}},
        "kind": {
            "commands": {
                "nodes": [
                    {},
                    *(
                        {"function": {"name": name, "module": {"name": module}}}
                        for module, name in calls
                    ),
                ]
            }
        },
        "effects": {
            "timestamp": when,
            "gasEffects": {
                "gasSummary": {
                    "computationCost": 1_000_000,
                    "storageCost": 2000,
                    "storageRebate": 2000,
                }
            },
            "balanceChanges": [
                {
                    "amount": str(amount),
                    "coinType": {"repr": coin},
                    "owner": owner and {"address": owner},
                }
                for owner, coin, amount in changes
            ],
        },
    }


class FakeSui:
    """Answers the GraphQL queries the integration uses."""

    def __init__(self):
        self.balance = "7000000000"
        self.usdc = "0"
        self.epoch = 100
        self.stakes = []  # (principal, activation epoch)
        self.transactions = []  # newest first
        self.names = {}
        self.failing = set()
        self.requests = []

    async def handle(self, method, url, data):
        from pytest_homeassistant_custom_component.test_util.aiohttp import (
            AiohttpClientMockResponse,
        )

        request = data if isinstance(data, dict) else json.loads(data)
        name = re.match(r"query (\w+)", request["query"])[1]
        self.requests.append(name)
        if name in self.failing:
            body = {"data": None, "errors": [{"message": "boom"}]}
        else:
            body = {"data": getattr(self, f"on_{name.lower()}")(**request["variables"])}
        return AiohttpClientMockResponse(method, url, json=body)

    @staticmethod
    def forward(items, cursor, size=50):
        start = int(cursor or 0)
        return {
            "pageInfo": {
                "hasNextPage": start + size < len(items),
                "endCursor": str(start + size),
            },
            "nodes": items[start : start + size],
        }

    def on_name(self, name):
        if name not in self.names:
            return {"nameRecord": None}
        target = self.names[name]
        return {"nameRecord": {"target": target and {"address": target}}}

    def on_balance(self, address, token):
        assert token == USDC
        return {
            "address": {
                "native": {"totalBalance": self.balance},
                "token": {"totalBalance": self.usdc},
            }
        }

    def on_stakes(self, address, cursor):
        nodes = [
            {
                "contents": {
                    "json": {"principal": str(p), "stake_activation_epoch": str(e)}
                }
            }
            for p, e in self.stakes
        ]
        return {
            "epoch": {"epochId": self.epoch},
            "address": {"objects": self.forward(nodes, cursor)},
        }

    def on_changes(self, digest, cursor):
        found = next(t for t in self.transactions if t["digest"] == digest)
        changes = found["effects"]["balanceChanges"]
        return {
            "transaction": {
                "effects": {"balanceChanges": self.forward(changes, cursor)}
            }
        }

    def on_transactions(self, filter, size, cursor):
        ((key, address),) = filter.items()
        assert key in ("sentAddress", "affectedAddress")
        found = [
            t
            for t in self.transactions
            if key == "affectedAddress" or t["sender"] == {"address": address}
        ]
        start = int(cursor or 0)
        nodes = []
        for t in found[start : start + size]:
            effects = dict(t["effects"])
            if effects["balanceChanges"] is not None:
                effects["balanceChanges"] = self.forward(
                    effects["balanceChanges"], None
                )
            nodes.append(t | {"effects": effects})
        return {
            "transactions": {
                "pageInfo": {
                    "hasPreviousPage": start + size < len(found),
                    "startCursor": str(start + size),
                },
                "nodes": nodes[::-1],
            }
        }


def rlusd(value, issuer=RLUSD_ISSUER, currency=RLUSD_CURRENCY):
    return {"currency": currency, "issuer": issuer, "value": value}


def xrp_tx(
    digest,
    sender,
    recipient,
    delivered,
    *,
    when="2023-11-14T22:13:20Z",
    kind="Payment",
    result="tesSUCCESS",
    change=None,
    lines=(),
    **fields,
):
    """Build a transaction as the XRP Ledger returns it.

    `change` is the wallet's XRP before and after it, in drops. `lines` are the nodes
    of its other tokens.
    """
    nodes = [{"ModifiedNode": {"LedgerEntryType": "DirectoryNode"}}, *lines]
    if change:
        before, after = change
        nodes.append(
            {
                "ModifiedNode": {
                    "LedgerEntryType": "AccountRoot",
                    "FinalFields": {"Account": XRP_ME, "Balance": str(after)},
                    "PreviousFields": {"Balance": str(before)},
                }
            }
        )
    meta = {"TransactionResult": result, "AffectedNodes": nodes}
    if delivered is not None:
        meta["delivered_amount"] = delivered
    tx_json = {"TransactionType": kind, "Account": sender, "Fee": "12", **fields}
    if recipient:
        tx_json["Destination"] = recipient
    return {
        "hash": digest,
        "validated": True,
        "close_time_iso": when,
        "tx_json": tx_json,
        "meta": meta,
    }


class FakeXrp:
    """Answers the methods the integration uses."""

    def __init__(self):
        self.balance = "25000000"  # None: the address never received anything
        self.lines = []
        self.transactions = []  # newest first
        self.failing = set()

    async def handle(self, method, url, data):
        from pytest_homeassistant_custom_component.test_util.aiohttp import (
            AiohttpClientMockResponse,
        )

        request = data if isinstance(data, dict) else json.loads(data)
        name, (params,) = request["method"], request["params"]
        assert (params["api_version"], params["account"]) == (2, XRP_ME)
        if name in self.failing:
            result = {"status": "error", "error": "tooBusy"}
        elif self.balance is None:
            result = {"status": "error", "error": "actNotFound"}
        else:
            result = {"status": "success", **getattr(self, name)(params)}
        return AiohttpClientMockResponse(method, url, json={"result": result})

    def account_info(self, params):
        assert params["ledger_index"] == "validated"
        return {"account_data": {"Balance": self.balance}}

    def account_lines(self, params):
        assert params["ledger_index"] == "validated"
        return {"lines": self.lines}

    def account_tx(self, params):
        assert params["ledger_index_min"] == params["ledger_index_max"] == -1
        start = params["marker"]["seq"] if "marker" in params else 0
        end = start + params["limit"]
        more = (
            {"marker": {"ledger": 7, "seq": end}}
            if end < len(self.transactions)
            else {}
        )
        return {"transactions": self.transactions[start:end], **more}


SOL_ME = "2GV4znj34w9fLLHrn9sjsnN9qq4WNRgki8wWAdqS5T6i"
SOL_OTHER = "iFE1R1cib6rVBSw49eS9qLmo1uK8Weg7i8JtjxK6Cgd"
SOL_USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"


def sol_tx(
    digest,
    signer,
    sol=None,
    usdc=None,
    *,
    when=1_700_000_000,
    fee=5000,
    payer=None,
    err=None,
    mint=SOL_USDC,
    programs=(),
    decimals=6,
    deposit=0,
):
    """Build a transaction as a Solana node returns it.

    `deposit` is the SOL that went into the signer's own token account.
    `sol` and `usdc` are the changes by address, network fee aside. As on the real
    network, someone who only receives USDC is not among the accounts.
    """
    payer = payer or signer
    changes = {payer: 0, signer: 0, **(sol or {})}
    changes[payer] -= fee
    if signer in (usdc or {}):
        changes[f"TokenAccountOf{signer}"] = deposit
    accounts = list(changes)

    def balances(after):
        return [
            {
                "accountIndex": accounts.index(f"TokenAccountOf{owner}")
                if owner == signer
                else 99,
                "mint": mint,
                "owner": owner,
                "uiTokenAmount": {
                    "amount": str(10**9 + (change if after else 0)),
                    "decimals": decimals,
                },
            }
            for owner, change in (usdc or {}).items()
        ]

    return {
        "digest": digest,
        "when": when,
        "addresses": set(changes),
        "owners": {*(usdc or {})},
        "raw": {
            "meta": {
                "err": err,
                "fee": fee,
                "preBalances": [10**12 for _ in changes],
                "postBalances": [10**12 + change for change in changes.values()],
                "preTokenBalances": balances(after=False),
                "postTokenBalances": balances(after=True),
            },
            "transaction": {
                "message": {
                    "accountKeys": [
                        {"pubkey": key, "signer": key in (signer, payer)}
                        for key in changes
                    ],
                    "instructions": [{"programId": program} for program in programs],
                }
            },
        },
    }


class FakeSolana:
    """Answers the methods the integration uses."""

    def __init__(self):
        self.balance = 3_000_000_000
        self.usdc = []  # one amount per account
        self.stakes = []
        self.transactions = []  # newest first
        self.failing = set()
        self.unlimited = 0  # searches that would take long
        self.limited = 0  # answer this many requests for transactions with 429
        self.calls = []

    async def handle(self, method, url, data):
        from pytest_homeassistant_custom_component.test_util.aiohttp import (
            AiohttpClientMockResponse,
        )

        request = data if isinstance(data, dict) else json.loads(data)
        name, params = request["method"], request["params"]
        self.calls.append(name)
        if name == "getTransaction" and self.limited:
            self.limited -= 1
            return AiohttpClientMockResponse(method, url, status=429, json={})
        if name in self.failing:
            body = {"error": {"code": -32005, "message": "Node is behind"}}
        else:
            body = {"result": getattr(self, name)(*params)}
        return AiohttpClientMockResponse(method, url, json=body)

    def getBalance(self, address, options):
        assert (address, options) == (SOL_ME, {"commitment": "finalized"})
        return {"value": self.balance}

    def getTokenAccountsByOwner(self, address, mint, options):
        assert (address, mint) == (SOL_ME, {"mint": SOL_USDC})
        return {
            "value": [
                {
                    "account": {
                        "data": {
                            "parsed": {"info": {"tokenAmount": {"amount": amount}}}
                        }
                    }
                }
                for amount in self.usdc
            ]
        }

    def getEpochInfo(self, options):
        return {"epoch": 100}

    def getProgramAccounts(self, program, options):
        assert options["filters"][1] == {"memcmp": {"offset": 44, "bytes": SOL_ME}}
        return [
            {
                "account": {
                    "lamports": lamports,
                    "data": {
                        "parsed": {
                            "info": {
                                "stake": epochs
                                and {
                                    "delegation": {
                                        "activationEpoch": str(epochs[0]),
                                        "deactivationEpoch": str(epochs[1]),
                                    }
                                }
                            }
                        }
                    },
                }
            }
            for lamports, epochs in self.stakes
        ]

    # A slot takes a second here.
    def getSlot(self, options):
        return int(dt_util.utcnow().timestamp())

    def getBlocksWithLimit(self, slot, limit, options):
        return [slot + 1]

    def getBlock(self, slot, options):
        assert options["transactionDetails"] == "signatures"
        return {"signatures": [f"OLD{slot}", "OTHER"]}

    def getSignaturesForAddress(self, account, options):
        assert options["commitment"] == "finalized"
        found = [
            {
                "signature": t["digest"],
                "slot": t["when"],
                "blockTime": t["when"],
                "err": t["raw"]["meta"]["err"],
            }
            for t in self.transactions
            if (
                account in t["addresses"]
                if account == SOL_ME
                else account == token_account(SOL_ME) and SOL_ME in t["owners"]
            )
        ]
        if until := options.get("until"):
            # Of any account, as on the real network.
            found = [f for f in found if f["slot"] > int(until.removeprefix("OLD"))]
        else:
            self.unlimited += 1
        start = 0
        if "before" in options:
            start = 1 + [f["signature"] for f in found].index(options["before"])
        return found[start : start + options["limit"]]

    def getTransaction(self, digest, options):
        assert options["maxSupportedTransactionVersion"] == 1
        return next(t["raw"] for t in self.transactions if t["digest"] == digest)


class FakePrice:
    """Answers price requests."""

    def __init__(self):
        self.eur = 0.02
        self.sui = 0.5
        self.age = 60
        self.status = 200
        self.body = None
        self.requests = 0

    async def handle(self, method, url, data):
        from pytest_homeassistant_custom_component.test_util.aiohttp import (
            AiohttpClientMockResponse,
        )

        self.requests += 1
        body = self.body or {
            "iota": {
                "eur": self.eur,
                "eur_24h_change": -1.45,
                "usd": 0.025,
                "usd_24h_change": -1.53,
                "last_updated_at": int(dt_util.utcnow().timestamp()) - self.age,
            },
            "sui": {
                "eur": self.sui,
                "eur_24h_change": 2.5,
                "usd": 0.6,
                "last_updated_at": int(dt_util.utcnow().timestamp()) - self.age,
            },
            "usd-coin": {
                "eur": 0.9,
                "usd": 1,
                "last_updated_at": int(dt_util.utcnow().timestamp()) - self.age,
            },
            "ripple": {
                "eur": 2,
                "usd": 2.2,
                "last_updated_at": int(dt_util.utcnow().timestamp()) - self.age,
            },
            "solana": {
                "eur": 100,
                "usd": 110,
                "last_updated_at": int(dt_util.utcnow().timestamp()) - self.age,
            },
            "ripple-usd": {
                "eur": 0.9,
                "usd": 1,
                "last_updated_at": int(dt_util.utcnow().timestamp()) - self.age,
            },
        }
        return AiohttpClientMockResponse(method, url, status=self.status, json=body)


@pytest.fixture
def freezer(freezer):
    """Start at noon, so that no test moves the clock past the end of the day."""
    freezer.move_to(datetime.now(UTC).replace(hour=12, minute=0, second=0))
    return freezer


@pytest.fixture(autouse=True)
def price(aioclient_mock):
    """Fake price service."""
    fake = FakePrice()
    aioclient_mock.get(re.compile(re.escape(PRICE_URL)), side_effect=fake.handle)
    return fake


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Load custom_components."""


@pytest.fixture
def node(aioclient_mock):
    """Fake node at the default URL."""
    fake = FakeNode()
    aioclient_mock.post(NETWORKS["iota"].node_url, side_effect=fake.handle)
    return fake


@pytest.fixture
async def entry(hass):
    """Wallet entry, not yet set up."""
    await hass.config.async_set_time_zone("UTC")
    entry = MockConfigEntry(
        domain=DOMAIN, title="Wallet", unique_id=ME, data={"address": ME}
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def sui(aioclient_mock):
    """Fake Sui service at the default URL."""
    fake = FakeSui()
    aioclient_mock.post(NETWORKS["sui"].node_url, side_effect=fake.handle)
    return fake


@pytest.fixture
async def sui_entry(hass):
    """Sui wallet entry with the same address, not yet set up."""
    await hass.config.async_set_time_zone("UTC")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Sui wallet",
        unique_id=f"sui_{ME}",
        data={"network": "sui", "address": ME},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def xrp(aioclient_mock):
    """Fake XRP Ledger server at the default URL."""
    fake = FakeXrp()
    aioclient_mock.post(NETWORKS["xrp"].node_url, side_effect=fake.handle)
    return fake


@pytest.fixture
async def xrp_entry(hass):
    """XRP Ledger wallet entry, not yet set up."""
    await hass.config.async_set_time_zone("UTC")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="XRP wallet",
        unique_id=f"xrp_{XRP_ME}",
        data={"network": "xrp", "address": XRP_ME},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def solana(aioclient_mock, monkeypatch):
    """Fake Solana node at the default URL, without waiting for its limits."""
    # Other tests may have used another clock.
    monkeypatch.setattr("custom_components.wallet2home.solana._calls", {})
    monkeypatch.setattr("custom_components.wallet2home.solana._transactions", {})
    monkeypatch.setattr("custom_components.wallet2home.solana._handled", {})
    monkeypatch.setattr("custom_components.wallet2home.solana._old_transactions", {})
    monkeypatch.setattr("custom_components.wallet2home.solana.CALLS_PERIOD", 0)
    monkeypatch.setattr("custom_components.wallet2home.solana._PAGE_LIFETIME", 0)
    fake = FakeSolana()
    aioclient_mock.post(NETWORKS["sol"].node_url, side_effect=fake.handle)
    return fake


@pytest.fixture
async def sol_entry(hass):
    """Solana wallet entry, not yet set up."""
    await hass.config.async_set_time_zone("UTC")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Solana wallet",
        unique_id=f"sol_{SOL_ME}",
        data={"network": "sol", "address": SOL_ME},
    )
    entry.add_to_hass(hass)
    return entry
