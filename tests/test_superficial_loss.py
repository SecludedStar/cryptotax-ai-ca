"""Tests for the CRA superficial loss rule detection."""

from datetime import datetime
from decimal import Decimal
import pytest

from src.models import (
    NormalizedTransaction,
    ClassificationResult,
    ClassifiedTransaction,
    TransactionCategory,
    ConfidenceLevel,
    CRATreatment,
    ReviewStatus,
    DataSource,
    TaxEvent,
)
from src.tax_engine.superficial_loss import detect_superficial_losses


def _make_classified(
    asset: str,
    amount: Decimal,
    cost_cad: Decimal,
    category: TransactionCategory,
    timestamp: datetime,
    tx_id: str = "test",
) -> ClassifiedTransaction:
    """Helper to create a ClassifiedTransaction for testing."""
    txn = NormalizedTransaction(
        id=tx_id,
        timestamp=timestamp,
        asset=asset,
        amount=amount,
        cost_cad=cost_cad,
        source=DataSource.GENERIC_CSV,
    )
    is_acq = category in (TransactionCategory.BUY, TransactionCategory.STAKING_REWARD)
    is_disp = category in (TransactionCategory.SELL,)
    cls = ClassificationResult(
        category=category,
        confidence=0.95,
        confidence_level=ConfidenceLevel.HIGH,
        reasoning="Test",
        cra_treatment=CRATreatment.CAPITAL_LOSS if category == TransactionCategory.SELL else CRATreatment.NON_TAXABLE,
        taxable=category == TransactionCategory.SELL,
        generates_acquisition=is_acq,
        generates_disposition=is_disp,
    )
    return ClassifiedTransaction(
        transaction=txn,
        classification=cls,
        review_status=ReviewStatus.AUTO_CLASSIFIED,
    )


class TestSuperficialLoss:
    def test_loss_with_rebuy_within_30_days(self):
        """Sell at loss, rebuy within 30 days → superficial loss."""
        sell = _make_classified(
            "ETH", Decimal("1"), Decimal("3000"), TransactionCategory.SELL,
            datetime(2024, 7, 1), "sell1",
        )
        rebuy = _make_classified(
            "ETH", Decimal("1"), Decimal("3200"), TransactionCategory.BUY,
            datetime(2024, 7, 15), "buy1",
        )
        classified = [sell, rebuy]

        event = TaxEvent(
            asset="ETH",
            quantity_disposed=Decimal("1"),
            proceeds_cad=Decimal("3000"),
            acb_of_disposed=Decimal("4000"),
            gain_loss_cad=Decimal("-1000"),
            acb_per_unit_at_disposition=Decimal("4000"),
            timestamp=datetime(2024, 7, 1),
        )

        events = detect_superficial_losses(classified, [event])
        assert events[0].is_superficial_loss is True
        assert events[0].superficial_loss_denied == Decimal("1000")

    def test_loss_without_rebuy(self):
        """Sell at loss, no rebuy → NOT superficial."""
        sell = _make_classified(
            "ETH", Decimal("1"), Decimal("3000"), TransactionCategory.SELL,
            datetime(2024, 7, 1), "sell1",
        )
        classified = [sell]

        event = TaxEvent(
            asset="ETH",
            quantity_disposed=Decimal("1"),
            proceeds_cad=Decimal("3000"),
            acb_of_disposed=Decimal("4000"),
            gain_loss_cad=Decimal("-1000"),
            acb_per_unit_at_disposition=Decimal("4000"),
            timestamp=datetime(2024, 7, 1),
        )

        events = detect_superficial_losses(classified, [event])
        assert events[0].is_superficial_loss is False

    def test_loss_with_rebuy_after_31_days(self):
        """Sell at loss, rebuy after 31 days → NOT superficial."""
        sell = _make_classified(
            "ETH", Decimal("1"), Decimal("3000"), TransactionCategory.SELL,
            datetime(2024, 7, 1), "sell1",
        )
        rebuy = _make_classified(
            "ETH", Decimal("1"), Decimal("3200"), TransactionCategory.BUY,
            datetime(2024, 8, 5), "buy1",  # 35 days later
        )
        classified = [sell, rebuy]

        event = TaxEvent(
            asset="ETH",
            quantity_disposed=Decimal("1"),
            proceeds_cad=Decimal("3000"),
            acb_of_disposed=Decimal("4000"),
            gain_loss_cad=Decimal("-1000"),
            acb_per_unit_at_disposition=Decimal("4000"),
            timestamp=datetime(2024, 7, 1),
        )

        events = detect_superficial_losses(classified, [event])
        assert events[0].is_superficial_loss is False

    def test_gain_not_flagged(self):
        """Gains are never superficial — only losses."""
        sell = _make_classified(
            "BTC", Decimal("1"), Decimal("60000"), TransactionCategory.SELL,
            datetime(2024, 7, 1), "sell1",
        )
        rebuy = _make_classified(
            "BTC", Decimal("1"), Decimal("55000"), TransactionCategory.BUY,
            datetime(2024, 7, 5), "buy1",
        )
        classified = [sell, rebuy]

        event = TaxEvent(
            asset="BTC",
            quantity_disposed=Decimal("1"),
            proceeds_cad=Decimal("60000"),
            acb_of_disposed=Decimal("50000"),
            gain_loss_cad=Decimal("10000"),  # This is a gain
            acb_per_unit_at_disposition=Decimal("50000"),
            timestamp=datetime(2024, 7, 1),
        )

        events = detect_superficial_losses(classified, [event])
        assert events[0].is_superficial_loss is False

    def test_different_asset_not_flagged(self):
        """Sell ETH at loss, buy BTC → NOT superficial (different asset)."""
        sell = _make_classified(
            "ETH", Decimal("1"), Decimal("3000"), TransactionCategory.SELL,
            datetime(2024, 7, 1), "sell1",
        )
        rebuy = _make_classified(
            "BTC", Decimal("0.05"), Decimal("3200"), TransactionCategory.BUY,
            datetime(2024, 7, 5), "buy1",
        )
        classified = [sell, rebuy]

        event = TaxEvent(
            asset="ETH",
            quantity_disposed=Decimal("1"),
            proceeds_cad=Decimal("3000"),
            acb_of_disposed=Decimal("4000"),
            gain_loss_cad=Decimal("-1000"),
            acb_per_unit_at_disposition=Decimal("4000"),
            timestamp=datetime(2024, 7, 1),
        )

        events = detect_superficial_losses(classified, [event])
        assert events[0].is_superficial_loss is False
