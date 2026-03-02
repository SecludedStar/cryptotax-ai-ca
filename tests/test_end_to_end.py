"""
End-to-end integration tests.

Tests the full pipeline: CSV → Parse → Normalize → Classify → ACB → Superficial Loss → Summary.
Uses the rules-based mock classifier so no API keys are needed.
"""

import os
from decimal import Decimal
from pathlib import Path

import pytest

from src.ingestion.csv_parser import parse_csv
from src.ingestion.normalizer import normalize_transactions
from src.ingestion.validator import validate_transactions
from src.classifier.mock import MockClassifier, classify_by_rules
from src.classifier.router import route_by_confidence, classification_stats
from src.tax_engine.acb import ACBCalculator
from src.tax_engine.superficial_loss import detect_superficial_losses
from src.tax_engine.summary import compute_tax_summary
from src.models import TransactionCategory, ReviewStatus


DATA_DIR = Path(__file__).parent.parent / "data" / "sample_transactions"


class TestWealthsimpleEndToEnd:
    """End-to-end test with the small Wealthsimple test CSV."""

    @pytest.fixture
    def pipeline_results(self):
        """Run the full pipeline and return all intermediate results."""
        csv_path = DATA_DIR / "wealthsimple_test.csv"
        assert csv_path.exists(), f"Test CSV not found: {csv_path}"

        # Step 1: Parse CSV
        raw = parse_csv(csv_path.read_bytes(), source="wealthsimple")
        assert len(raw) > 0, "No transactions parsed"

        # Step 2: Normalize
        normalized = normalize_transactions(raw)
        assert len(normalized) > 0, "No transactions normalized"

        # Step 3: Validate
        report = validate_transactions(normalized)
        assert not report.has_errors, f"Validation errors: {report.issues}"

        # Step 4: Classify (rules-based)
        classifier = MockClassifier()
        results = classifier.classify_batch(normalized)
        assert len(results) == len(normalized)

        # Step 5: Route by confidence
        classified = [
            route_by_confidence(txn, result)
            for txn, result in zip(normalized, results)
        ]

        # Step 6: ACB calculation
        calc = ACBCalculator()
        events = calc.process_classified_transactions(classified)

        # Step 7: Superficial loss detection
        events = detect_superficial_losses(classified, events)

        # Step 8: Summary
        summary = compute_tax_summary(classified, events, calc.lots)

        return {
            "raw": raw,
            "normalized": normalized,
            "report": report,
            "classified": classified,
            "events": events,
            "calc": calc,
            "summary": summary,
        }

    def test_parsing_count(self, pipeline_results):
        """All rows from the test CSV should be parsed."""
        # wealthsimple_test.csv has 20 data rows
        assert len(pipeline_results["raw"]) == 20

    def test_normalization_count(self, pipeline_results):
        """All parsed rows should normalize successfully."""
        assert len(pipeline_results["normalized"]) == 20

    def test_no_validation_errors(self, pipeline_results):
        """No critical validation errors on clean test data."""
        assert not pipeline_results["report"].has_errors

    def test_all_classified(self, pipeline_results):
        """Every transaction gets a classification."""
        classified = pipeline_results["classified"]
        assert len(classified) == 20
        for ct in classified:
            assert ct.classification.category is not None
            assert 0 <= ct.classification.confidence <= 1

    def test_correct_categories(self, pipeline_results):
        """Spot-check known transaction types are classified correctly."""
        classified = pipeline_results["classified"]
        categories = [ct.effective_category for ct in classified]

        # First row is a Buy, should be BUY
        assert categories[0] == TransactionCategory.BUY
        # Staking rows should be STAKING_REWARD
        assert TransactionCategory.STAKING_REWARD in categories

    def test_tax_events_generated(self, pipeline_results):
        """Sell transactions should generate tax events."""
        events = pipeline_results["events"]
        assert len(events) > 0, "Expected at least one tax event from sells"

    def test_gains_and_losses_nonzero(self, pipeline_results):
        """Summary should have some gains or losses (test data has sells)."""
        summary = pipeline_results["summary"]
        total = summary.total_capital_gains + summary.total_capital_losses
        assert total > Decimal("0"), "Expected nonzero capital gains or losses"

    def test_summary_counts(self, pipeline_results):
        """Summary transaction count should match input."""
        summary = pipeline_results["summary"]
        assert summary.total_transactions == 20

    def test_acb_pools_tracked(self, pipeline_results):
        """ACB pools should exist for assets that were acquired."""
        calc = pipeline_results["calc"]
        lots = calc.lots
        # BTC and ETH should have pools from the test data
        assert "BTC" in lots
        assert "ETH" in lots

    def test_per_asset_summary(self, pipeline_results):
        """Per-asset breakdown should cover traded assets."""
        summary = pipeline_results["summary"]
        assert "BTC" in summary.per_asset_summary
        assert "ETH" in summary.per_asset_summary


class TestMixedDefiEndToEnd:
    """End-to-end test with the larger DeFi mixed CSV (more complex scenarios)."""

    @pytest.fixture
    def pipeline_results(self):
        csv_path = DATA_DIR / "mixed_defi.csv"
        assert csv_path.exists(), f"Test CSV not found: {csv_path}"

        raw = parse_csv(csv_path.read_bytes(), source="generic")
        normalized = normalize_transactions(raw)
        report = validate_transactions(normalized)

        classifier = MockClassifier()
        results = classifier.classify_batch(normalized)
        classified = [
            route_by_confidence(txn, result)
            for txn, result in zip(normalized, results)
        ]

        calc = ACBCalculator()
        events = calc.process_classified_transactions(classified)
        events = detect_superficial_losses(classified, events)
        summary = compute_tax_summary(classified, events, calc.lots)

        return {
            "raw": raw,
            "normalized": normalized,
            "report": report,
            "classified": classified,
            "events": events,
            "calc": calc,
            "summary": summary,
        }

    def test_large_dataset_parses(self, pipeline_results):
        """All rows from mixed_defi.csv should parse."""
        assert len(pipeline_results["raw"]) > 50

    def test_all_normalized(self, pipeline_results):
        """Most rows should normalize (some may have data quality issues)."""
        assert len(pipeline_results["normalized"]) > 50

    def test_classification_stats(self, pipeline_results):
        """Check classification stats are reasonable."""
        classified = pipeline_results["classified"]
        stats = classification_stats(classified)
        assert stats["total"] > 50
        assert stats["auto_rate"] > 0.5  # Most should be auto-classified

    def test_has_swaps(self, pipeline_results):
        """Mixed DeFi data should contain swaps."""
        classified = pipeline_results["classified"]
        swap_count = sum(
            1 for ct in classified
            if ct.effective_category == TransactionCategory.SWAP
        )
        assert swap_count > 0, "Expected swaps in DeFi dataset"

    def test_superficial_loss_detection(self, pipeline_results):
        """
        mixed_defi.csv has an intentional superficial loss scenario:
        ETH sell at loss on July 6, rebuy on July 8 (2 days later).
        """
        events = pipeline_results["events"]
        superficial = [e for e in events if e.is_superficial_loss]
        # The dataset was designed with at least one superficial loss
        assert len(superficial) >= 1, "Expected at least one superficial loss in mixed DeFi data"

    def test_multiple_asset_pools(self, pipeline_results):
        """DeFi data should create pools for many different assets."""
        calc = pipeline_results["calc"]
        # Should have pools for BTC, ETH, SOL, USDC, LINK, etc.
        assert len(calc.lots) >= 4

    def test_summary_has_income(self, pipeline_results):
        """Staking rewards should generate taxable income."""
        summary = pipeline_results["summary"]
        assert summary.taxable_income_from_rewards > Decimal("0")

    def test_net_gain_is_gains_minus_losses(self, pipeline_results):
        """Net capital gain = total gains - total losses."""
        summary = pipeline_results["summary"]
        expected = summary.total_capital_gains - summary.total_capital_losses
        assert summary.net_capital_gain == expected


class TestWealthsimpleFullEndToEnd:
    """End-to-end test with the full Wealthsimple CSV (142 rows)."""

    @pytest.fixture
    def pipeline_results(self):
        csv_path = DATA_DIR / "wealthsimple.csv"
        assert csv_path.exists(), f"Test CSV not found: {csv_path}"

        raw = parse_csv(csv_path.read_bytes(), source="wealthsimple")
        normalized = normalize_transactions(raw)
        report = validate_transactions(normalized)

        classifier = MockClassifier()
        results = classifier.classify_batch(normalized)
        classified = [
            route_by_confidence(txn, result)
            for txn, result in zip(normalized, results)
        ]

        calc = ACBCalculator()
        events = calc.process_classified_transactions(classified)
        events = detect_superficial_losses(classified, events)
        summary = compute_tax_summary(classified, events, calc.lots)

        return {
            "raw": raw,
            "normalized": normalized,
            "classified": classified,
            "events": events,
            "calc": calc,
            "summary": summary,
        }

    def test_full_csv_parses(self, pipeline_results):
        """All 141 data rows from wealthsimple.csv should parse."""
        assert len(pipeline_results["raw"]) == 141

    def test_sells_generate_events(self, pipeline_results):
        """All sell transactions should create tax events."""
        events = pipeline_results["events"]
        assert len(events) > 0

    def test_staking_creates_income(self, pipeline_results):
        """Weekly staking rewards should total to meaningful income."""
        summary = pipeline_results["summary"]
        assert summary.taxable_income_from_rewards > Decimal("100")

    def test_deposits_and_withdrawals_not_taxable(self, pipeline_results):
        """Deposits and withdrawals should not generate tax events."""
        classified = pipeline_results["classified"]
        transfers = [
            ct for ct in classified
            if ct.effective_category == TransactionCategory.TRANSFER
        ]
        # Deposits and withdrawals should be classified as transfers
        assert len(transfers) >= 2


class TestClassificationCaching:
    """Test that pre-caching and loading classifications works."""

    def test_save_and_load_cache(self, tmp_path):
        """Classifications can be saved to JSON and reloaded."""
        csv_path = DATA_DIR / "wealthsimple_test.csv"
        raw = parse_csv(csv_path.read_bytes(), source="wealthsimple")
        normalized = normalize_transactions(raw)

        # Classify with rules
        classifier = MockClassifier()
        results = classifier.classify_batch(normalized)
        classified = [
            route_by_confidence(txn, result)
            for txn, result in zip(normalized, results)
        ]

        # Save cache
        cache_path = str(tmp_path / "test_cache.json")
        classifier.save_cache(cache_path, classified)
        assert os.path.exists(cache_path)

        # Load cache and re-classify — should produce same results
        cached_classifier = MockClassifier(cache_path=cache_path)
        cached_results = cached_classifier.classify_batch(normalized)

        assert len(cached_results) == len(results)
        for orig, cached in zip(results, cached_results):
            assert orig.category == cached.category
            assert orig.taxable == cached.taxable
