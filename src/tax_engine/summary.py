"""
Tax summary computation — aggregates all events into a final tax position.
"""

from decimal import Decimal
from collections import defaultdict

from ..models import (
    AssetSummary,
    ClassifiedTransaction,
    ReviewStatus,
    TaxEvent,
    TaxLot,
    TaxSummary,
    TransactionCategory,
    CRATreatment,
)


def compute_tax_summary(
    classified: list[ClassifiedTransaction],
    events: list[TaxEvent],
    lots: dict[str, TaxLot],
    tax_year: int | None = None,
) -> TaxSummary:
    """Compute the aggregate tax summary from classification results and tax events.

    Parameters
    ----------
    tax_year:
        If provided, only include events and transactions from this year in
        the summary.  ACB lots are NOT filtered — they reflect the full
        cumulative position (needed for correct ACB tracking).  If None,
        auto-detects from the latest transaction year.
    """
    if tax_year is not None:
        classified = [
            ct for ct in classified
            if ct.transaction.timestamp.year == tax_year
        ]
        events = [
            e for e in events
            if e.timestamp and e.timestamp.year == tax_year
        ]

    total_gains = Decimal("0")
    total_losses = Decimal("0")
    income_from_rewards = Decimal("0")

    for event in events:
        if event.is_superficial_loss:
            continue  # Denied losses don't count
        if event.gain_loss_cad > Decimal("0"):
            total_gains += event.gain_loss_cad
        else:
            total_losses += abs(event.gain_loss_cad)

    # Calculate income from staking/mining/airdrops
    for ct in classified:
        if ct.classification.cra_treatment == CRATreatment.INCOME:
            cost = ct.transaction.cost_cad or Decimal("0")
            income_from_rewards += cost

    # Per-asset breakdown
    asset_summaries: dict[str, AssetSummary] = {}
    asset_acquisitions: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    asset_dispositions: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    asset_gains: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
    asset_losses: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))

    for ct in classified:
        asset = ct.transaction.asset.upper()
        if ct.classification.generates_acquisition:
            asset_acquisitions[asset] += ct.transaction.amount
        if ct.classification.generates_disposition:
            asset_dispositions[asset] += ct.transaction.amount

    for event in events:
        asset = event.asset.upper()
        if event.gain_loss_cad > Decimal("0"):
            asset_gains[asset] += event.gain_loss_cad
        elif event.gain_loss_cad < Decimal("0"):
            asset_losses[asset] += abs(event.gain_loss_cad)

    all_assets = set(asset_acquisitions) | set(asset_dispositions) | set(lots)
    for asset in all_assets:
        lot = lots.get(asset)
        asset_summaries[asset] = AssetSummary(
            asset=asset,
            total_acquired=asset_acquisitions.get(asset, Decimal("0")),
            total_disposed=asset_dispositions.get(asset, Decimal("0")),
            total_gains=asset_gains.get(asset, Decimal("0")),
            total_losses=asset_losses.get(asset, Decimal("0")),
            current_holdings=lot.total_quantity if lot else Decimal("0"),
            current_acb=lot.total_cost_cad if lot else Decimal("0"),
        )

    auto_count = sum(
        1 for ct in classified if ct.review_status == ReviewStatus.AUTO_CLASSIFIED
    )
    review_count = sum(
        1 for ct in classified if ct.review_status == ReviewStatus.PENDING_REVIEW
    )

    if tax_year is None:
        tax_year = max(
            (ct.transaction.timestamp.year for ct in classified),
            default=0,
        )

    return TaxSummary(
        tax_year=tax_year,
        total_capital_gains=total_gains,
        total_capital_losses=total_losses,
        net_capital_gain=total_gains - total_losses,
        taxable_income_from_rewards=income_from_rewards,
        total_transactions=len(classified),
        auto_classified_count=auto_count,
        flagged_for_review_count=review_count,
        per_asset_summary=asset_summaries,
    )
