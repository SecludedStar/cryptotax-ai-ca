"""Fetch Ethereum transaction history from Etherscan API."""

import re
import time
from datetime import datetime, timezone
from decimal import Decimal

import requests

BASE_URL = "https://api.etherscan.io/v2/api"
PAGE_LIMIT = 10000
RATE_LIMIT_DELAY = 0.25
RETRY_DELAY = 2
MAX_RETRIES = 1

_ETH_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")


class EtherscanError(Exception):
    """Raised when the Etherscan API returns an error."""


def _validate_address(address: str) -> None:
    if not _ETH_ADDRESS_RE.match(address):
        raise ValueError(
            f"Invalid Ethereum address: {address}. "
            "Expected 0x followed by 40 hex characters."
        )


def _build_params(
    action: str,
    address: str,
    api_key: str | None,
    start_block: int = 0,
    end_block: int = 99999999,
    page: int = 1,
    offset: int = PAGE_LIMIT,
) -> dict:
    params: dict = {
        "chainid": 1,  # Ethereum mainnet
        "module": "account",
        "action": action,
        "address": address,
        "startblock": start_block,
        "endblock": end_block,
        "page": page,
        "offset": offset,
        "sort": "asc",
    }
    if api_key is not None:
        params["apikey"] = api_key
    return params


def _request_with_retry(params: dict) -> list[dict]:
    last_exception: Exception | None = None

    for attempt in range(MAX_RETRIES + 1):
        try:
            time.sleep(RATE_LIMIT_DELAY)
            resp = requests.get(BASE_URL, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()

            if data.get("status") == "0":
                message = data.get("message", "Unknown error")
                result = data.get("result", "")
                if message == "No transactions found" or result == []:
                    return []
                raise EtherscanError(
                    f"Etherscan API error: {message} — {result}"
                )

            return data.get("result", [])

        except (requests.RequestException, ConnectionError) as exc:
            last_exception = exc
            if attempt < MAX_RETRIES:
                time.sleep(RETRY_DELAY)

    raise ConnectionError(
        f"Failed to fetch from Etherscan after {MAX_RETRIES + 1} attempts: "
        f"{last_exception}"
    ) from last_exception


def _fetch_paginated(
    action: str, address: str, api_key: str | None
) -> list[dict]:
    all_results: list[dict] = []
    page = 1

    while True:
        params = _build_params(action, address, api_key, page=page)
        batch = _request_with_retry(params)
        all_results.extend(batch)
        if len(batch) < PAGE_LIMIT:
            break
        page += 1

    return all_results


def _unix_to_iso(ts: str) -> str:
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()


def _wei_to_eth(wei: str) -> Decimal:
    return Decimal(wei) / Decimal(10**18)


def _token_amount(raw_value: str, decimals: str) -> Decimal:
    d = int(decimals) if decimals else 18
    return Decimal(raw_value) / Decimal(10**d)


def _gas_fee(tx: dict) -> Decimal:
    gas_used = Decimal(tx.get("gasUsed", "0"))
    gas_price = Decimal(tx.get("gasPrice", "0"))
    return gas_used * gas_price / Decimal(10**18)


def _normalize_normal_tx(tx: dict, address: str) -> dict:
    addr_lower = address.lower()
    from_addr = tx.get("from", "").lower()
    to_addr = tx.get("to", "").lower()

    if from_addr == addr_lower:
        raw_type = "send"
    else:
        raw_type = "receive"

    is_sender = from_addr == addr_lower
    fee = _gas_fee(tx) if is_sender else Decimal(0)

    return {
        "timestamp": _unix_to_iso(tx["timeStamp"]),
        "raw_type": raw_type,
        "asset": "ETH",
        "amount": _wei_to_eth(tx.get("value", "0")),
        "cost_cad": None,
        "fee_cad": None,
        "fee_asset": "ETH" if is_sender else None,
        "fee_amount": fee if is_sender else None,
        "counter_asset": None,
        "counter_amount": None,
        "source": "etherscan",
        "tx_hash": tx.get("hash", ""),
        "from_address": tx.get("from", ""),
        "to_address": tx.get("to", ""),
        "notes": tx.get("functionName", "") or None,
    }


def _normalize_internal_tx(tx: dict, address: str) -> dict:
    addr_lower = address.lower()
    from_addr = tx.get("from", "").lower()

    if from_addr == addr_lower:
        raw_type = "internal_send"
    else:
        raw_type = "internal_receive"

    return {
        "timestamp": _unix_to_iso(tx["timeStamp"]),
        "raw_type": raw_type,
        "asset": "ETH",
        "amount": _wei_to_eth(tx.get("value", "0")),
        "cost_cad": None,
        "fee_cad": None,
        "fee_asset": None,
        "fee_amount": None,
        "counter_asset": None,
        "counter_amount": None,
        "source": "etherscan",
        "tx_hash": tx.get("hash", ""),
        "from_address": tx.get("from", ""),
        "to_address": tx.get("to", ""),
        "notes": tx.get("contractAddress", "") or None,
    }


def _normalize_erc20_tx(tx: dict, address: str) -> dict:
    addr_lower = address.lower()
    from_addr = tx.get("from", "").lower()

    if from_addr == addr_lower:
        raw_type = "token_send"
    else:
        raw_type = "token_receive"

    symbol = tx.get("tokenSymbol", "UNKNOWN")
    decimals = tx.get("tokenDecimal", "18")
    contract = tx.get("contractAddress", "")

    notes_parts = []
    if tx.get("functionName"):
        notes_parts.append(tx["functionName"])
    if contract:
        notes_parts.append(f"contract:{contract}")

    return {
        "timestamp": _unix_to_iso(tx["timeStamp"]),
        "raw_type": raw_type,
        "asset": symbol,
        "amount": _token_amount(tx.get("value", "0"), decimals),
        "cost_cad": None,
        "fee_cad": None,
        "fee_asset": None,
        "fee_amount": None,
        "counter_asset": None,
        "counter_amount": None,
        "source": "etherscan",
        "tx_hash": tx.get("hash", ""),
        "from_address": tx.get("from", ""),
        "to_address": tx.get("to", ""),
        "notes": "; ".join(notes_parts) if notes_parts else None,
    }


def _dedup_key(tx: dict) -> str:
    log_index = tx.get("notes", "") or ""
    return f"{tx['tx_hash']}:{tx['raw_type']}:{log_index}"


def _fetch_normal_transactions(
    address: str, api_key: str | None
) -> list[dict]:
    raw_txns = _fetch_paginated("txlist", address, api_key)
    return [_normalize_normal_tx(tx, address) for tx in raw_txns]


def _fetch_internal_transactions(
    address: str, api_key: str | None
) -> list[dict]:
    raw_txns = _fetch_paginated("txlistinternal", address, api_key)
    return [_normalize_internal_tx(tx, address) for tx in raw_txns]


def _fetch_erc20_transfers(
    address: str, api_key: str | None
) -> list[dict]:
    raw_txns = _fetch_paginated("tokentx", address, api_key)
    return [_normalize_erc20_tx(tx, address) for tx in raw_txns]


def fetch_ethereum_transactions(
    address: str, api_key: str | None = None
) -> list[dict]:
    """Fetch all Ethereum transactions for an address via Etherscan.

    Retrieves normal ETH transfers, internal transactions, and ERC-20 token
    transfers. Results are merged, deduplicated, and sorted by timestamp.

    Args:
        address: Ethereum address (0x + 40 hex characters).
        api_key: Optional Etherscan API key for higher rate limits.

    Returns:
        List of normalized transaction dicts sorted by timestamp.

    Raises:
        ValueError: If the address format is invalid.
        EtherscanError: If the Etherscan API returns an error.
        ConnectionError: If the network request fails after retries.
    """
    _validate_address(address)

    normal = _fetch_normal_transactions(address, api_key)
    internal = _fetch_internal_transactions(address, api_key)
    erc20 = _fetch_erc20_transfers(address, api_key)

    merged = normal + internal + erc20

    seen: set[str] = set()
    deduped: list[dict] = []
    for tx in merged:
        key = _dedup_key(tx)
        if key not in seen:
            seen.add(key)
            deduped.append(tx)

    deduped.sort(key=lambda tx: tx["timestamp"])
    return deduped
