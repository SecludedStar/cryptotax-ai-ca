"""Tests for the ingestion layer: CSV parsing and normalization."""

from datetime import datetime
from decimal import Decimal

import pytest

from src.ingestion.csv_parser import parse_csv
from src.ingestion.normalizer import normalize_transactions, _to_datetime, _to_decimal
from src.models import DataSource


# ---------------------------------------------------------------------------
# Normalizer unit tests
# ---------------------------------------------------------------------------

class TestToDecimal:
    def test_valid_number(self):
        assert _to_decimal("123.45") == Decimal("123.45")

    def test_commas_stripped(self):
        assert _to_decimal("1,234.56") == Decimal("1234.56")

    def test_none_returns_none(self):
        assert _to_decimal(None) is None

    def test_empty_string_returns_none(self):
        assert _to_decimal("") is None

    def test_nan_returns_none(self):
        assert _to_decimal("nan") is None

    def test_already_decimal(self):
        d = Decimal("99.99")
        assert _to_decimal(d) is d

    def test_invalid_string_returns_none(self):
        assert _to_decimal("not-a-number") is None


class TestToDatetime:
    def test_iso_format(self):
        dt = _to_datetime("2024-07-15T10:30:00")
        assert dt == datetime(2024, 7, 15, 10, 30, 0)

    def test_date_only(self):
        dt = _to_datetime("2024-07-15")
        assert dt == datetime(2024, 7, 15)

    def test_space_separated(self):
        dt = _to_datetime("2024-07-15 10:30:00")
        assert dt == datetime(2024, 7, 15, 10, 30, 0)

    def test_us_format(self):
        dt = _to_datetime("07/15/2024 10:30:00")
        assert dt == datetime(2024, 7, 15, 10, 30, 0)

    def test_timezone_converted_to_utc(self):
        # UTC+5 at 15:00 → UTC 10:00
        dt = _to_datetime("2024-07-15T15:00:00+05:00")
        assert dt == datetime(2024, 7, 15, 10, 0, 0)
        assert dt.tzinfo is None  # Stored as naive UTC

    def test_already_datetime(self):
        original = datetime(2024, 7, 15, 10, 30)
        dt = _to_datetime(original)
        assert dt == original

    def test_invalid_format_raises(self):
        with pytest.raises(ValueError, match="Cannot parse timestamp"):
            _to_datetime("not-a-date")


class TestNormalizeTransactions:
    def test_basic_normalization(self):
        raw = [{
            "timestamp": "2024-07-15T10:00:00",
            "asset": "btc",
            "amount": "1.5",
            "cost_cad": "75000.00",
            "source": "wealthsimple",
            "raw_type": "Buy",
        }]
        result = normalize_transactions(raw)
        assert len(result) == 1
        txn = result[0]
        assert txn.asset == "BTC"
        assert txn.amount == Decimal("1.5")
        assert txn.cost_cad == Decimal("75000.00")
        assert txn.source == DataSource.WEALTHSIMPLE

    def test_malformed_row_skipped(self):
        raw = [
            {"timestamp": "not-a-date", "asset": "BTC", "amount": "1", "source": "generic_csv"},
            {"timestamp": "2024-01-01", "asset": "ETH", "amount": "10", "source": "generic_csv"},
        ]
        result = normalize_transactions(raw)
        assert len(result) == 1
        assert result[0].asset == "ETH"

    def test_missing_amount_defaults_to_zero(self):
        raw = [{
            "timestamp": "2024-01-01",
            "asset": "BTC",
            "amount": None,
            "source": "generic_csv",
        }]
        result = normalize_transactions(raw)
        assert result[0].amount == Decimal("0")

    def test_unique_ids_generated(self):
        raw = [
            {"timestamp": "2024-01-01", "asset": "BTC", "amount": "1", "source": "generic_csv"},
            {"timestamp": "2024-01-02", "asset": "BTC", "amount": "1", "source": "generic_csv"},
        ]
        result = normalize_transactions(raw)
        assert result[0].id != result[1].id

    def test_shakepay_source_mapped(self):
        raw = [{
            "timestamp": "2024-01-01",
            "asset": "BTC",
            "amount": "0.01",
            "source": "shakepay",
        }]
        result = normalize_transactions(raw)
        assert result[0].source == DataSource.SHAKEPAY

    def test_unknown_source_defaults_to_generic(self):
        raw = [{
            "timestamp": "2024-01-01",
            "asset": "BTC",
            "amount": "1",
            "source": "some_unknown_exchange",
        }]
        result = normalize_transactions(raw)
        assert result[0].source == DataSource.GENERIC_CSV


# ---------------------------------------------------------------------------
# CSV parser integration tests
# ---------------------------------------------------------------------------

class TestParseCSV:
    def test_wealthsimple_csv(self):
        csv_content = (
            b"Date,Transaction Type,Asset,Quantity,Amount (CAD),Fee (CAD)\n"
            b"2024-07-15,Buy,BTC,0.5,25000.00,10.00\n"
            b"2024-07-20,Sell,BTC,0.25,15000.00,5.00\n"
        )
        records = parse_csv(csv_content, source="wealthsimple")
        assert len(records) == 2
        assert records[0]["asset"] == "BTC"
        assert records[0]["raw_type"] == "Buy"
        assert records[0]["amount"] == 0.5
        assert records[0]["cost_cad"] == 25000.0
        assert records[0]["source"] == "wealthsimple"

    def test_generic_csv(self):
        csv_content = (
            b"timestamp,type,asset,amount,cost_cad\n"
            b"2024-01-01,buy,ETH,10,30000\n"
        )
        records = parse_csv(csv_content, source="generic")
        assert len(records) == 1
        assert records[0]["asset"] == "ETH"
        assert records[0]["amount"] == 10.0

    def test_unknown_source_raises(self):
        with pytest.raises(ValueError, match="Unknown source"):
            parse_csv(b"a,b,c\n1,2,3\n", source="binance")

    def test_full_pipeline_wealthsimple(self):
        """End-to-end: parse CSV → normalize → verify output."""
        csv_content = (
            b"Date,Transaction Type,Asset,Quantity,Amount (CAD),Fee (CAD)\n"
            b"2024-07-15,Buy,ETH,2.0,6000.00,5.00\n"
        )
        raw = parse_csv(csv_content, source="wealthsimple")
        normalized = normalize_transactions(raw)
        assert len(normalized) == 1
        txn = normalized[0]
        assert txn.asset == "ETH"
        assert txn.amount == Decimal("2")
        assert txn.cost_cad == Decimal("6000")
        assert txn.source == DataSource.WEALTHSIMPLE
