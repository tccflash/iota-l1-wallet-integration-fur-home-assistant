"""The supported networks."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Final

from .client import Coin, WalletClient, normalize_address
from .const import CONF_NETWORK
from .iota import IOTA_COIN, IotaClient
from .solana import (
    SOL_COIN,
    USDC_COIN as SOLANA_USDC_COIN,
    SolanaClient,
    normalize_address as normalize_solana_address,
)
from .sui import SUI_COIN, USDC_COIN, SuiClient
from .xrp import (
    RLUSD_COIN,
    XRP_COIN,
    XrpClient,
    normalize_address as normalize_xrp_address,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Network:
    """What differs between the networks."""

    key: str  # also the suffix of names and the "currency"
    name: str
    native: Coin
    token: Coin | None = None  # a stablecoin that is accepted as well
    node_url: str
    tx_url: str
    address_url: str
    client: type[WalletClient]
    normalize_address: Callable[[str], str] = normalize_address
    has_names: bool = True
    has_staking: bool = True

    @property
    def coin(self) -> str:
        """Return the symbol of the native coin."""
        return self.native.symbol

    @property
    def coins(self) -> dict[str, Coin]:
        """Return all coins the wallet can be paid with, by symbol."""
        return {c.symbol: c for c in (self.native, self.token) if c}

    def wallet_id(self, address: str) -> str:
        """Return a unique ID: the same address can exist on every network."""
        # Wallets added before there was a choice are known by the address alone.
        return address if self is IOTA else f"{self.key}_{address}"

    def explorer_url(self, digest: str) -> str:
        """Return the page that shows a transaction."""
        return self.tx_url.format(digest=digest)


IOTA: Final = Network(
    key="iota",
    name="IOTA",
    native=IOTA_COIN,
    node_url="https://api.mainnet.iota.cafe",
    tx_url="https://explorer.iota.org/txblock/{digest}",
    address_url="https://explorer.iota.org/address/{address}",
    client=IotaClient,
)
SUI: Final = Network(
    key="sui",
    name="Sui",
    native=SUI_COIN,
    token=USDC_COIN,
    node_url="https://graphql.mainnet.sui.io/graphql",
    tx_url="https://suiscan.xyz/mainnet/tx/{digest}",
    address_url="https://suiscan.xyz/mainnet/account/{address}",
    client=SuiClient,
)
XRP: Final = Network(
    key="xrp",
    name="XRP Ledger",
    native=XRP_COIN,
    token=RLUSD_COIN,
    node_url="https://xrplcluster.com",
    tx_url="https://livenet.xrpl.org/transactions/{digest}",
    address_url="https://livenet.xrpl.org/accounts/{address}",
    client=XrpClient,
    normalize_address=normalize_xrp_address,
    has_names=False,
    has_staking=False,
)
SOLANA: Final = Network(
    key="sol",
    name="Solana",
    native=SOL_COIN,
    token=SOLANA_USDC_COIN,
    node_url="https://api.mainnet.solana.com",
    tx_url="https://explorer.solana.com/tx/{digest}",
    address_url="https://explorer.solana.com/address/{address}",
    client=SolanaClient,
    normalize_address=normalize_solana_address,
    has_names=False,
)
NETWORKS: Final = {network.key: network for network in (IOTA, SUI, XRP, SOLANA)}
# USDC exists on several networks at the same price.
PRICE_IDS: Final = tuple(
    dict.fromkeys(
        coin.price_id
        for network in NETWORKS.values()
        for coin in network.coins.values()
    )
)


def network_of(data: Mapping[str, Any]) -> Network:
    """Return the network of a config entry. Older entries do not name it."""
    return NETWORKS[data.get(CONF_NETWORK, IOTA.key)]
