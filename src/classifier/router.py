"""
Confidence-based routing: decides whether a classification is auto-approved,
flagged for human review, or escalated.
"""

from ..models import (
    ClassificationResult,
    ClassifiedTransaction,
    ConfidenceLevel,
    NormalizedTransaction,
    ReviewStatus,
)

HIGH_CONFIDENCE_THRESHOLD = 0.90
LOW_CONFIDENCE_THRESHOLD = 0.60


def route_by_confidence(
    transaction: NormalizedTransaction,
    classification: ClassificationResult,
) -> ClassifiedTransaction:
    """Wrap a classification with the appropriate review status based on confidence."""
    if classification.confidence >= HIGH_CONFIDENCE_THRESHOLD:
        review_status = ReviewStatus.AUTO_CLASSIFIED
    else:
        review_status = ReviewStatus.PENDING_REVIEW

    return ClassifiedTransaction(
        transaction=transaction,
        classification=classification,
        review_status=review_status,
    )


def get_review_queue(
    classified: list[ClassifiedTransaction],
) -> list[ClassifiedTransaction]:
    """Return transactions that need human review, sorted by confidence (lowest first)."""
    return sorted(
        [c for c in classified if c.review_status == ReviewStatus.PENDING_REVIEW],
        key=lambda c: c.classification.confidence,
    )


def get_auto_classified(
    classified: list[ClassifiedTransaction],
) -> list[ClassifiedTransaction]:
    """Return transactions that were auto-classified with high confidence."""
    return [c for c in classified if c.review_status == ReviewStatus.AUTO_CLASSIFIED]


def classification_stats(classified: list[ClassifiedTransaction]) -> dict:
    """Summary statistics for classification results."""
    total = len(classified)
    if total == 0:
        return {"total": 0, "auto_classified": 0, "needs_review": 0, "auto_rate": 0.0}

    auto = sum(1 for c in classified if c.review_status == ReviewStatus.AUTO_CLASSIFIED)
    review = sum(1 for c in classified if c.review_status == ReviewStatus.PENDING_REVIEW)

    return {
        "total": total,
        "auto_classified": auto,
        "needs_review": review,
        "auto_rate": auto / total,
        "avg_confidence": sum(c.classification.confidence for c in classified) / total,
    }
