"""Shared parsing utilities for LLM classifier responses."""

from ..models import (
    ClassificationResult,
    ConfidenceLevel,
    CRATreatment,
    TransactionCategory,
)


def confidence_to_level(confidence: float) -> ConfidenceLevel:
    if confidence >= 0.90:
        return ConfidenceLevel.HIGH
    elif confidence >= 0.60:
        return ConfidenceLevel.MEDIUM
    return ConfidenceLevel.LOW


def parse_classification(raw: dict) -> ClassificationResult:
    """Parse a raw JSON dict from an LLM into a ClassificationResult."""
    category = TransactionCategory(raw.get("category", "unknown"))
    confidence = float(raw.get("confidence", 0.5))

    return ClassificationResult(
        category=category,
        confidence=confidence,
        confidence_level=confidence_to_level(confidence),
        reasoning=raw.get("reasoning", "No reasoning provided"),
        cra_treatment=CRATreatment(raw.get("cra_treatment", "non_taxable")),
        taxable=bool(raw.get("taxable", False)),
        generates_acquisition=bool(raw.get("generates_acquisition", False)),
        generates_disposition=bool(raw.get("generates_disposition", False)),
    )


def fallback_classification() -> ClassificationResult:
    """Return a safe UNKNOWN classification when the LLM response is unparseable."""
    return ClassificationResult(
        category=TransactionCategory.UNKNOWN,
        confidence=0.0,
        confidence_level=ConfidenceLevel.LOW,
        reasoning="Classification failed — could not parse AI response",
        cra_treatment=CRATreatment.NON_TAXABLE,
        taxable=False,
        generates_acquisition=False,
        generates_disposition=False,
    )
