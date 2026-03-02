"""
CRA Superficial Loss Rule Detection.

Rule: A capital loss is denied if you (or an affiliated person) acquire
the same property within 30 calendar days BEFORE or AFTER the disposition.

The denied loss is added to the ACB of the repurchased property.

Reference: ITA 54 "superficial loss", CRA folio S4-F8-C1.
"""

from datetime import timedelta
from decimal import Decimal

from ..models import ClassifiedTransaction, TaxEvent, TransactionCategory


# All categories that count as "acquiring" a property
_ACQUISITION_CATEGORIES = {
    TransactionCategory.BUY,
    TransactionCategory.STAKING_REWARD,
    TransactionCategory.AIRDROP,
    TransactionCategory.MINING,
    TransactionCategory.FORK,
    TransactionCategory.PAYMENT_RECEIVED,
}


def detect_superficial_losses(
    classified: list[ClassifiedTransaction],
    tax_events: list[TaxEvent],
) -> list[TaxEvent]:
    """
    Check all loss events against the superficial loss rule.
    Returns the same events list with superficial loss flags updated.

    The 61-day window: 30 days before the sale + day of sale + 30 days after.

    When a superficial loss is detected:
    - The loss is denied (cannot offset capital gains)
    - The denied amount is recorded on the event for reporting
    - In practice, the denied loss is added to the ACB of the
      repurchased property (handled by the ACB engine if needed)
    """
    # Build a lookup of all acquisitions with the asset they acquired
    acquisition_records: list[tuple[str, ClassifiedTransaction]] = []
    for ct in classified:
        cat = ct.effective_category
        if cat in _ACQUISITION_CATEGORIES:
            acquisition_records.append((ct.transaction.asset.upper(), ct))
        elif cat == TransactionCategory.SWAP and ct.transaction.counter_asset:
            # For swaps, the acquired asset is the counter_asset
            acquisition_records.append(
                (ct.transaction.counter_asset.upper(), ct)
            )

    for event in tax_events:
        if event.gain_loss_cad >= Decimal("0"):
            continue  # Only check losses — gains are never superficial

        if event.timestamp is None:
            continue

        window_start = event.timestamp - timedelta(days=30)
        window_end = event.timestamp + timedelta(days=30)
        event_asset = event.asset.upper()

        for acq_asset, acq_ct in acquisition_records:
            if acq_asset != event_asset:
                continue

            acq_time = acq_ct.transaction.timestamp

            # Must be within the 61-day window
            if not (window_start <= acq_time <= window_end):
                continue

            # Don't match the disposition against itself
            # (use transaction_id to avoid false matches on same-timestamp trades)
            if (
                event.transaction_id
                and event.transaction_id == acq_ct.transaction.id
            ):
                continue

            # Superficial loss detected
            event.is_superficial_loss = True
            event.superficial_loss_denied = abs(event.gain_loss_cad)
            break

    return tax_events
