"""
Data quality validation for normalized transactions.
Catches duplicates, missing fields, suspicious values before classification.
"""

from decimal import Decimal
from collections import Counter

from ..models import NormalizedTransaction, ValidationIssue, ValidationReport


def validate_transactions(transactions: list[NormalizedTransaction]) -> ValidationReport:
    """Run all validation checks and return a report."""
    issues: list[ValidationIssue] = []

    issues.extend(_check_duplicates(transactions))
    for txn in transactions:
        issues.extend(_check_single(txn))

    valid_count = len(transactions) - sum(
        1 for i in issues if i.severity == "error"
    )

    return ValidationReport(
        total_transactions=len(transactions),
        valid_count=valid_count,
        issues=issues,
    )


def _check_duplicates(transactions: list[NormalizedTransaction]) -> list[ValidationIssue]:
    """Detect duplicate transactions by tx_hash + asset + amount."""
    issues = []
    seen: Counter[str] = Counter()

    for txn in transactions:
        key = f"{txn.tx_hash}:{txn.asset}:{txn.amount}"
        seen[key] += 1

    for key, count in seen.items():
        if count > 1 and not key.startswith("None:"):
            issues.append(ValidationIssue(
                severity="warning",
                message=f"Possible duplicate: {count} transactions with same hash/asset/amount ({key})",
            ))

    return issues


def _check_single(txn: NormalizedTransaction) -> list[ValidationIssue]:
    """Validate a single transaction for data quality."""
    issues = []

    if not txn.asset or txn.asset == "UNKNOWN":
        issues.append(ValidationIssue(
            severity="error",
            message="Missing asset symbol",
            transaction_id=txn.id,
            field="asset",
        ))

    if txn.amount == Decimal("0"):
        issues.append(ValidationIssue(
            severity="warning",
            message="Transaction amount is zero",
            transaction_id=txn.id,
            field="amount",
        ))

    if txn.amount < Decimal("0"):
        issues.append(ValidationIssue(
            severity="warning",
            message=f"Negative amount: {txn.amount}",
            transaction_id=txn.id,
            field="amount",
        ))

    if txn.cost_cad is not None and txn.cost_cad < Decimal("0"):
        issues.append(ValidationIssue(
            severity="warning",
            message=f"Negative CAD cost: {txn.cost_cad}",
            transaction_id=txn.id,
            field="cost_cad",
        ))

    # Flag suspiciously large transactions
    if txn.cost_cad is not None and txn.cost_cad > Decimal("10000000"):
        issues.append(ValidationIssue(
            severity="warning",
            message=f"Unusually large transaction: ${txn.cost_cad:,.2f} CAD",
            transaction_id=txn.id,
            field="cost_cad",
        ))

    return issues
