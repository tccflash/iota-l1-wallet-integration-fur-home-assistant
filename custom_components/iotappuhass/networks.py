"""The supported networks."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Final

from .client import WalletClient
from .const import CONF_NETWORK
from .iota import IotaClient
from .sui import SuiClient


@dataclass(frozen=True, slots=True, kw_only=True)
class Network:
    """What differs between the networks."""

    key: str  # also the suffix of names, the ID at CoinGecko and the "currency"
    name: str
    coin: str
    node_url: str
    tx_url: str
    client: type[WalletClient]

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
    coin="IOTA",
    node_url="https://api.mainnet.iota.cafe",
    tx_url="https://explorer.iota.org/txblock/{digest}",
    client=IotaClient,
)
SUI: Final = Network(
    key="sui",
    name="Sui",
    coin="SUI",
    node_url="https://graphql.mainnet.sui.io/graphql",
    tx_url="https://suiscan.xyz/mainnet/tx/{digest}",
    client=SuiClient,
)
NETWORKS: Final = {network.key: network for network in (IOTA, SUI)}


def network_of(data: Mapping[str, Any]) -> Network:
    """Return the network of a config entry. Older entries do not name it."""
    return NETWORKS[data.get(CONF_NETWORK, IOTA.key)]
