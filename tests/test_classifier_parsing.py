"""Tests for the shared classifier parsing utilities."""

import pytest

from src.models import (
    ClassificationResult,
    ConfidenceLevel,
    CRATreatment,
    TransactionCategory,
)
from src.classifier.parsing import (
    confidence_to_level,
    parse_classification,
    fallback_classification,
)


class TestConfidenceToLevel:
    def test_high_confidence(self):
        assert confidence_to_level(0.95) == ConfidenceLevel.HIGH
        assert confidence_to_level(0.90) == ConfidenceLevel.HIGH
        assert confidence_to_level(1.0) == ConfidenceLevel.HIGH

    def test_medium_confidence(self):
        assert confidence_to_level(0.89) == ConfidenceLevel.MEDIUM
        assert confidence_to_level(0.60) == ConfidenceLevel.MEDIUM
        assert confidence_to_level(0.75) == ConfidenceLevel.MEDIUM

    def test_low_confidence(self):
        assert confidence_to_level(0.59) == ConfidenceLevel.LOW
        assert confidence_to_level(0.0) == ConfidenceLevel.LOW
        assert confidence_to_level(0.30) == ConfidenceLevel.LOW


class TestParseClassification:
    def test_parse_valid_buy(self):
        raw = {
            "category": "buy",
            "confidence": 0.95,
            "reasoning": "Direct CAD purchase of BTC",
            "cra_treatment": "non_taxable",
            "taxable": False,
            "generates_acquisition": True,
            "generates_disposition": False,
        }
        result = parse_classification(raw)
        assert result.category == TransactionCategory.BUY
        assert result.confidence == 0.95
        assert result.confidence_level == ConfidenceLevel.HIGH
        assert result.cra_treatment == CRATreatment.NON_TAXABLE
        assert result.generates_acquisition is True
        assert result.generates_disposition is False

    def test_parse_valid_sell(self):
        raw = {
            "category": "sell",
            "confidence": 0.88,
            "reasoning": "Sold ETH for CAD",
            "cra_treatment": "capital_gain",
            "taxable": True,
            "generates_acquisition": False,
            "generates_disposition": True,
        }
        result = parse_classification(raw)
        assert result.category == TransactionCategory.SELL
        assert result.confidence_level == ConfidenceLevel.MEDIUM
        assert result.taxable is True

    def test_defaults_for_missing_fields(self):
        raw = {}
        result = parse_classification(raw)
        assert result.category == TransactionCategory.UNKNOWN
        assert result.confidence == 0.5
        assert result.reasoning == "No reasoning provided"
        assert result.cra_treatment == CRATreatment.NON_TAXABLE
        assert result.taxable is False
        assert result.generates_acquisition is False
        assert result.generates_disposition is False

    def test_confidence_coerced_to_float(self):
        raw = {"category": "buy", "confidence": "0.85"}
        result = parse_classification(raw)
        assert result.confidence == 0.85

    def test_invalid_category_raises(self):
        raw = {"category": "not_a_real_category"}
        with pytest.raises(ValueError):
            parse_classification(raw)


class TestFallbackClassification:
    def test_returns_unknown_with_zero_confidence(self):
        result = fallback_classification()
        assert result.category == TransactionCategory.UNKNOWN
        assert result.confidence == 0.0
        assert result.confidence_level == ConfidenceLevel.LOW
        assert result.taxable is False
        assert result.cra_treatment == CRATreatment.NON_TAXABLE

    def test_returns_new_instance_each_call(self):
        a = fallback_classification()
        b = fallback_classification()
        assert a is not b
