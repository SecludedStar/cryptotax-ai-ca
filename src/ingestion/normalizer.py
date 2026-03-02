"""Normalizes raw transaction dicts into NormalizedTransaction models."""

import hashlib
import logging
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from ..models import NormalizedTransaction, DataSource

logger = logging.getLogger(__name__)

_SOURCE_MAP = {
    "wealthsimple": DataSource.WEALTHSIMPLE,
    "coinbase": DataSource.COINBASE,
    "etherscan": DataSource.ETHERSCAN,
    "shakepay": DataSource.SHAKEPAY,
    "generic_csv": DataSource.GENERIC_CSV,
}


def _to_decimal(value) -> Decimal | None:
    if value is None:
        return None
    try:
        if isinstance(value, Decimal):
            return value
        s = str(value).strip().replace(",", "")
        if not s or s.lower() == "nan":
            return None
        return Decimal(s)
    except (InvalidOperation, ValueError):
        return None


def _to_datetime(value) -> datetime:
    if isinstance(value, datetime):
        if value.tzinfo is not None:
            # Convert to UTC, then strip tzinfo for naive storage
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value
    s = str(value).strip()
    for fmt in (
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S.%f",
        "%Y-%m-%dT%H:%M:%S.%f%z",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M:%S%z",
        "%Y-%m-%d",
        "%m/%d/%Y %H:%M:%S",
        "%m/%d/%Y",
        "%d/%m/%Y",
    ):
        try:
            dt = datetime.strptime(s, fmt)
            if dt.tzinfo is not None:
                dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
            return dt
        except ValueError:
            continue
    raise ValueError(f"Cannot parse timestamp: {s}")


def _generate_id(raw: dict, index: int) -> str:
    key_parts = [
        str(raw.get("timestamp", "")),
        str(raw.get("asset", "")),
        str(raw.get("amount", "")),
        str(raw.get("source", "")),
        str(raw.get("tx_hash", "")),
        str(index),
    ]
    return hashlib.sha256("|".join(key_parts).encode()).hexdigest()[:16]


def normalize_transactions(raw_transactions: list[dict]) -> list[NormalizedTransaction]:
    """Convert a list of raw transaction dicts into NormalizedTransaction models."""
    results = []
    for i, raw in enumerate(raw_transactions):
        try:
            source_str = str(raw.get("source", "generic_csv")).lower()
            source = _SOURCE_MAP.get(source_str, DataSource.GENERIC_CSV)

            txn = NormalizedTransaction(
                id=_generate_id(raw, i),
                timestamp=_to_datetime(raw.get("timestamp")),
                asset=str(raw.get("asset", "UNKNOWN")).upper().strip(),
                amount=_to_decimal(raw.get("amount")) or Decimal("0"),
                cost_cad=_to_decimal(raw.get("cost_cad")),
                fee_cad=_to_decimal(raw.get("fee_cad")),
                fee_asset=raw.get("fee_asset"),
                fee_amount=_to_decimal(raw.get("fee_amount")),
                counter_asset=raw.get("counter_asset"),
                counter_amount=_to_decimal(raw.get("counter_amount")),
                source=source,
                tx_hash=raw.get("tx_hash"),
                from_address=raw.get("from_address"),
                to_address=raw.get("to_address"),
                raw_type=raw.get("raw_type"),
                notes=raw.get("notes"),
            )
            results.append(txn)
        except (ValueError, TypeError) as e:
            logger.warning("Skipping malformed row %d: %s (data: %s)", i, e, raw.get("asset"))

    return results
