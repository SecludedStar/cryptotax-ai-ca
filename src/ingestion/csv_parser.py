"""
CSV parsers for crypto exchange exports.

Each parser reads a pandas DataFrame and returns a list of raw dicts
with a common schema ready for normalization.
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

import pandas as pd


RAW_DICT_KEYS = (
    "timestamp",
    "raw_type",
    "asset",
    "amount",
    "cost_cad",
    "fee_cad",
    "counter_asset",
    "counter_amount",
    "source",
    "tx_hash",
    "notes",
)


def _clean_str(value: Any) -> str | None:
    """Return a stripped string, or None for missing/NaN values."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    s = str(value).strip()
    return s if s else None


def _clean_numeric(value: Any) -> float | None:
    """Return a float, or None for missing/NaN values."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    try:
        return float(str(value).strip().replace(",", ""))
    except (ValueError, TypeError):
        return None


def _safe_get(row: dict, key: str) -> Any:
    """Get a value from a dict, returning None if the key is missing."""
    return row.get(key)


def _build_raw_dict(**kwargs: Any) -> dict:
    """Build a raw dict ensuring all expected keys are present."""
    result: dict = {}
    for key in RAW_DICT_KEYS:
        result[key] = kwargs.get(key)
    return result


# ---------------------------------------------------------------------------
# Wealthsimple
# ---------------------------------------------------------------------------

def parse_wealthsimple(df: pd.DataFrame) -> list[dict]:
    """Parse a Wealthsimple Crypto CSV export into raw transaction dicts."""
    df.columns = df.columns.str.strip()
    records: list[dict] = []

    for _, row in df.iterrows():
        row_dict = row.to_dict()

        records.append(_build_raw_dict(
            timestamp=_clean_str(_safe_get(row_dict, "Date")),
            raw_type=_clean_str(_safe_get(row_dict, "Transaction Type")),
            asset=_clean_str(_safe_get(row_dict, "Asset")),
            amount=_clean_numeric(_safe_get(row_dict, "Quantity")),
            cost_cad=_clean_numeric(
                _safe_get(row_dict, "Amount (CAD)")
                or _safe_get(row_dict, "Amount")
            ),
            fee_cad=_clean_numeric(_safe_get(row_dict, "Fee (CAD)")),
            counter_asset=None,
            counter_amount=None,
            source="wealthsimple",
            tx_hash=_clean_str(_safe_get(row_dict, "Transaction Hash")),
            notes=_clean_str(_safe_get(row_dict, "Notes")),
        ))

    return records


# ---------------------------------------------------------------------------
# Coinbase
# ---------------------------------------------------------------------------

def _skip_coinbase_header_rows(file_bytes: bytes) -> pd.DataFrame:
    """Coinbase CSVs often have informational rows before the real header.

    We detect the actual header by looking for a row that contains
    'Timestamp' as the first meaningful field.
    """
    lines = file_bytes.decode("utf-8-sig").splitlines()

    header_idx = 0
    for i, line in enumerate(lines):
        stripped = line.strip()
        if stripped.lower().startswith("timestamp"):
            header_idx = i
            break

    csv_text = "\n".join(lines[header_idx:])
    return pd.read_csv(BytesIO(csv_text.encode("utf-8")))


def parse_coinbase(df: pd.DataFrame) -> list[dict]:
    """Parse a Coinbase CSV export into raw transaction dicts."""
    df.columns = df.columns.str.strip()
    records: list[dict] = []

    for _, row in df.iterrows():
        row_dict = row.to_dict()

        subtotal = _clean_numeric(_safe_get(row_dict, "Subtotal"))
        total = _clean_numeric(_safe_get(row_dict, "Total (inclusive of fees and/or spread)"))
        fees = _clean_numeric(_safe_get(row_dict, "Fees and/or Spread"))

        # Coinbase reports in the user's local currency; we treat it as CAD
        # if the Spot Price Currency is CAD, otherwise store the raw value
        # and let the normalizer handle currency conversion.
        cost_cad = total if total is not None else subtotal

        records.append(_build_raw_dict(
            timestamp=_clean_str(_safe_get(row_dict, "Timestamp")),
            raw_type=_clean_str(_safe_get(row_dict, "Transaction Type")),
            asset=_clean_str(_safe_get(row_dict, "Asset")),
            amount=_clean_numeric(_safe_get(row_dict, "Quantity Transacted")),
            cost_cad=cost_cad,
            fee_cad=fees,
            counter_asset=None,
            counter_amount=None,
            source="coinbase",
            tx_hash=None,
            notes=_clean_str(_safe_get(row_dict, "Notes")),
        ))

    return records


# ---------------------------------------------------------------------------
# Shakepay
# ---------------------------------------------------------------------------

def parse_shakepay(df: pd.DataFrame) -> list[dict]:
    """Parse a Shakepay CSV export into raw transaction dicts.

    Shakepay uses a debit/credit format with columns:
    Transaction Type, Date, Amount Debited, Debit Currency,
    Amount Credited, Credit Currency, Buy / Sell Rate, Direction,
    Spot Rate, Source / Destination, Blockchain Transaction ID
    """
    df.columns = df.columns.str.strip()
    records: list[dict] = []

    for _, row in df.iterrows():
        row_dict = row.to_dict()

        txn_type = _clean_str(_safe_get(row_dict, "Transaction Type"))
        debit_amt = _clean_numeric(_safe_get(row_dict, "Amount Debited"))
        debit_cur = _clean_str(_safe_get(row_dict, "Debit Currency"))
        credit_amt = _clean_numeric(_safe_get(row_dict, "Amount Credited"))
        credit_cur = _clean_str(_safe_get(row_dict, "Credit Currency"))

        # Determine asset, amount, and CAD value from debit/credit pairs
        asset = None
        amount = None
        cost_cad = None
        raw_type = txn_type
        counter_asset = None
        counter_amount = None

        if txn_type and ("purchase" in txn_type.lower() or "sale" in txn_type.lower()):
            # Buy or sell — determine direction by which side is CAD
            if debit_cur == "CAD":
                # Spending CAD → buying crypto
                asset = credit_cur
                amount = credit_amt
                cost_cad = debit_amt
                raw_type = "Buy"
            else:
                # Receiving CAD → selling crypto
                asset = debit_cur
                amount = debit_amt
                cost_cad = credit_amt
                raw_type = "Sell"
        elif txn_type and "cashout" in txn_type.lower():
            # Withdrawal to external wallet
            asset = debit_cur
            amount = debit_amt
            raw_type = "Withdrawal"
        elif txn_type and "funding" in txn_type.lower():
            # CAD deposit — skip or record as non-crypto
            continue
        else:
            # Catch-all: pick the crypto side
            if credit_cur and credit_cur != "CAD":
                asset = credit_cur
                amount = credit_amt
                cost_cad = debit_amt if debit_cur == "CAD" else None
                raw_type = "Deposit"
            elif debit_cur and debit_cur != "CAD":
                asset = debit_cur
                amount = debit_amt
                cost_cad = credit_amt if credit_cur == "CAD" else None
                raw_type = "Withdrawal"
            else:
                continue  # Pure fiat transaction, skip

        records.append(_build_raw_dict(
            timestamp=_clean_str(_safe_get(row_dict, "Date")),
            raw_type=raw_type,
            asset=asset,
            amount=amount,
            cost_cad=cost_cad,
            fee_cad=None,  # Shakepay doesn't export fees separately
            counter_asset=counter_asset,
            counter_amount=counter_amount,
            source="shakepay",
            tx_hash=_clean_str(_safe_get(row_dict, "Blockchain Transaction ID")),
            notes=_clean_str(_safe_get(row_dict, "Source / Destination")),
        ))

    return records


# ---------------------------------------------------------------------------
# Generic CSV
# ---------------------------------------------------------------------------

_DEFAULT_COLUMN_MAPPING: dict[str, str] = {
    "timestamp": "timestamp",
    "raw_type": "type",
    "asset": "asset",
    "amount": "amount",
    "cost_cad": "cost_cad",
    "fee_cad": "fee_cad",
    "counter_asset": "counter_asset",
    "counter_amount": "counter_amount",
    "tx_hash": "tx_hash",
    "notes": "notes",
}


def parse_generic(
    df: pd.DataFrame,
    column_mapping: dict | None = None,
) -> list[dict]:
    """Parse any CSV with a configurable column mapping.

    ``column_mapping`` maps raw-dict keys to DataFrame column names.
    Missing columns produce None values rather than errors.
    """
    mapping = {**_DEFAULT_COLUMN_MAPPING, **(column_mapping or {})}
    df.columns = df.columns.str.strip()
    records: list[dict] = []

    # Build a reverse lookup: raw-dict key → actual column name (if it exists)
    available_columns = set(df.columns)
    resolved: dict[str, str | None] = {}
    for raw_key, col_name in mapping.items():
        resolved[raw_key] = col_name if col_name in available_columns else None

    numeric_fields = {"amount", "cost_cad", "fee_cad", "counter_amount"}

    for _, row in df.iterrows():
        row_dict = row.to_dict()
        kwargs: dict[str, Any] = {"source": "generic_csv"}

        for raw_key in RAW_DICT_KEYS:
            if raw_key == "source":
                continue
            col = resolved.get(raw_key)
            if col is None:
                kwargs[raw_key] = None
            elif raw_key in numeric_fields:
                kwargs[raw_key] = _clean_numeric(row_dict.get(col))
            else:
                kwargs[raw_key] = _clean_str(row_dict.get(col))

        records.append(_build_raw_dict(**kwargs))

    return records


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

_PARSERS: dict[str, str] = {
    "wealthsimple": "wealthsimple",
    "coinbase": "coinbase",
    "shakepay": "shakepay",
    "generic": "generic",
}


def parse_csv(
    file_content: bytes,
    source: str,
    column_mapping: dict | None = None,
) -> list[dict]:
    """Read raw CSV bytes and dispatch to the appropriate exchange parser.

    Parameters
    ----------
    file_content:
        Raw bytes of the uploaded CSV file.
    source:
        One of ``"wealthsimple"``, ``"coinbase"``, or ``"generic"``.
    column_mapping:
        Optional mapping for the generic parser (ignored for named sources).
    """
    source = source.strip().lower()

    if source == "coinbase":
        df = _skip_coinbase_header_rows(file_content)
        return parse_coinbase(df)

    if source == "wealthsimple":
        df = pd.read_csv(BytesIO(file_content))
        return parse_wealthsimple(df)

    if source == "shakepay":
        df = pd.read_csv(BytesIO(file_content))
        return parse_shakepay(df)

    if source == "generic":
        df = pd.read_csv(BytesIO(file_content), on_bad_lines="warn")
        return parse_generic(df, column_mapping=column_mapping)

    raise ValueError(
        f"Unknown source {source!r}. Expected one of: wealthsimple, coinbase, shakepay, generic"
    )
