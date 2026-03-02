"""
Unit tests for the ACB (Adjusted Cost Base) calculator.
All expected values are hand-calculated to verify correctness.
"""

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
)
from src.tax_engine.acb import ACBCalculator


class TestACBCalculator:
    """Tests for CRA-compliant ACB calculations."""

    def test_simple_buy_and_sell(self):
        """Buy 1 BTC at $50K, sell at $60K → $10K gain."""
        calc = ACBCalculator()
        calc.record_acquisition("BTC", Decimal("1"), Decimal("50000"))
        event = calc.record_disposition("BTC", Decimal("1"), Decimal("60000"))

        assert event.gain_loss_cad == Decimal("10000")
        assert event.acb_per_unit_at_disposition == Decimal("50000")

    def test_weighted_average_acb(self):
        """
        Buy 2 BTC at $40K, then 1 BTC at $70K.
        ACB pool: $150K / 3 BTC = $50K per BTC.
        Sell 1 BTC at $60K → gain = $60K - $50K = $10K.
        """
        calc = ACBCalculator()
        calc.record_acquisition("BTC", Decimal("2"), Decimal("80000"))  # $40K each
        calc.record_acquisition("BTC", Decimal("1"), Decimal("70000"))

        lot = calc.get_lot("BTC")
        assert lot.total_quantity == Decimal("3")
        assert lot.total_cost_cad == Decimal("150000")
        assert lot.acb_per_unit == Decimal("50000")

        event = calc.record_disposition("BTC", Decimal("1"), Decimal("60000"))
        assert event.gain_loss_cad == Decimal("10000")
        assert event.acb_per_unit_at_disposition == Decimal("50000")

        # Pool should be updated: 2 BTC remaining, $100K ACB
        assert lot.total_quantity == Decimal("2")
        assert lot.total_cost_cad == Decimal("100000")

    def test_partial_sell(self):
        """Buy 10 ETH at $4K each ($40K total), sell 3 → ACB = $4K * 3 = $12K."""
        calc = ACBCalculator()
        calc.record_acquisition("ETH", Decimal("10"), Decimal("40000"))

        event = calc.record_disposition("ETH", Decimal("3"), Decimal("15000"))
        assert event.acb_of_disposed == Decimal("12000")
        assert event.gain_loss_cad == Decimal("3000")

        lot = calc.get_lot("ETH")
        assert lot.total_quantity == Decimal("7")
        assert lot.total_cost_cad == Decimal("28000")

    def test_capital_loss(self):
        """Buy 1 BTC at $60K, sell at $45K → $15K loss."""
        calc = ACBCalculator()
        calc.record_acquisition("BTC", Decimal("1"), Decimal("60000"))
        event = calc.record_disposition("BTC", Decimal("1"), Decimal("45000"))

        assert event.gain_loss_cad == Decimal("-15000")

    def test_multiple_assets_independent(self):
        """Each asset has its own ACB pool."""
        calc = ACBCalculator()
        calc.record_acquisition("BTC", Decimal("1"), Decimal("50000"))
        calc.record_acquisition("ETH", Decimal("10"), Decimal("40000"))

        btc_lot = calc.get_lot("BTC")
        eth_lot = calc.get_lot("ETH")

        assert btc_lot.acb_per_unit == Decimal("50000")
        assert eth_lot.acb_per_unit == Decimal("4000")

    def test_zero_cost_base_asset(self):
        """Fork tokens acquired at $0 cost — full proceeds are gain."""
        calc = ACBCalculator()
        calc.record_acquisition("BCH", Decimal("1"), Decimal("0"))
        event = calc.record_disposition("BCH", Decimal("1"), Decimal("500"))

        assert event.acb_of_disposed == Decimal("0")
        assert event.gain_loss_cad == Decimal("500")

    def test_multiple_buys_then_sell(self):
        """
        DCA scenario:
        Buy 0.1 BTC at $40K (cost $4K)
        Buy 0.1 BTC at $45K (cost $4.5K)
        Buy 0.1 BTC at $50K (cost $5K)
        Total: 0.3 BTC, $13.5K ACB → $45K per BTC

        Sell 0.2 BTC at $55K each (proceeds $11K)
        ACB of sold: $45K * 0.2 = $9K
        Gain: $11K - $9K = $2K
        """
        calc = ACBCalculator()
        calc.record_acquisition("BTC", Decimal("0.1"), Decimal("4000"))
        calc.record_acquisition("BTC", Decimal("0.1"), Decimal("4500"))
        calc.record_acquisition("BTC", Decimal("0.1"), Decimal("5000"))

        lot = calc.get_lot("BTC")
        assert lot.total_quantity == Decimal("0.3")
        assert lot.total_cost_cad == Decimal("13500")
        assert lot.acb_per_unit == Decimal("45000")

        event = calc.record_disposition("BTC", Decimal("0.2"), Decimal("11000"))
        assert event.acb_of_disposed == Decimal("9000")
        assert event.gain_loss_cad == Decimal("2000")

    def test_sell_everything(self):
        """Sell all holdings — pool should be empty after."""
        calc = ACBCalculator()
        calc.record_acquisition("ETH", Decimal("5"), Decimal("20000"))
        calc.record_disposition("ETH", Decimal("5"), Decimal("25000"))

        lot = calc.get_lot("ETH")
        assert lot.total_quantity == Decimal("0")
        assert lot.total_cost_cad == Decimal("0")

    def test_sell_more_than_held(self):
        """Edge case: disposition > holdings (data gap). Should not crash."""
        calc = ACBCalculator()
        calc.record_acquisition("SOL", Decimal("10"), Decimal("2000"))
        # Trying to sell 15 when only 10 held
        event = calc.record_disposition("SOL", Decimal("15"), Decimal("3000"))
        # Should sell what's available (10) or handle gracefully
        assert event is not None
        assert event.quantity_disposed <= Decimal("15")

    def test_case_insensitive_assets(self):
        """Asset symbols should be case-insensitive (BTC == btc)."""
        calc = ACBCalculator()
        calc.record_acquisition("btc", Decimal("1"), Decimal("50000"))
        calc.record_acquisition("BTC", Decimal("1"), Decimal("60000"))

        lot = calc.get_lot("Btc")
        assert lot.total_quantity == Decimal("2")
        assert lot.total_cost_cad == Decimal("110000")

    def test_staking_reward_adds_to_pool(self):
        """Staking rewards increase both quantity and cost base at FMV."""
        calc = ACBCalculator()
        calc.record_acquisition("ETH", Decimal("10"), Decimal("40000"))  # Buy 10 ETH
        calc.record_acquisition("ETH", Decimal("0.1"), Decimal("400"))   # Staking reward

        lot = calc.get_lot("ETH")
        assert lot.total_quantity == Decimal("10.1")
        assert lot.total_cost_cad == Decimal("40400")
        # ACB per unit slightly less than $4K due to staking reward
        assert lot.acb_per_unit == Decimal("40400") / Decimal("10.1")

    def test_multiple_sells_reduce_pool_correctly(self):
        """
        Buy 10 ETH at $3K each ($30K total).
        Sell 2 at $4K ($8K proceeds) → gain = $8K - $6K = $2K, pool = 8 ETH, $24K
        Sell 3 at $2.5K ($7.5K proceeds) → gain = $7.5K - $9K = -$1.5K, pool = 5 ETH, $15K
        """
        calc = ACBCalculator()
        calc.record_acquisition("ETH", Decimal("10"), Decimal("30000"))

        e1 = calc.record_disposition("ETH", Decimal("2"), Decimal("8000"))
        assert e1.gain_loss_cad == Decimal("2000")

        lot = calc.get_lot("ETH")
        assert lot.total_quantity == Decimal("8")
        assert lot.total_cost_cad == Decimal("24000")

        e2 = calc.record_disposition("ETH", Decimal("3"), Decimal("7500"))
        assert e2.gain_loss_cad == Decimal("-1500")

        assert lot.total_quantity == Decimal("5")
        assert lot.total_cost_cad == Decimal("15000")

    def test_sell_with_no_holdings(self):
        """Selling with zero holdings — data gap edge case."""
        calc = ACBCalculator()
        event = calc.record_disposition("DOGE", Decimal("100"), Decimal("50"))
        # Full proceeds as gain if no cost base
        assert event.gain_loss_cad == Decimal("50")
        assert event.acb_of_disposed == Decimal("0")


class TestProcessClassifiedTransactions:
    """Tests for the full classified transaction processing pipeline."""

    def _make_classified(
        self,
        asset: str,
        amount: Decimal,
        cost_cad: Decimal,
        category: TransactionCategory,
        timestamp: datetime,
        tx_id: str = "test",
        counter_asset: str = None,
        counter_amount: Decimal = None,
        is_taxable: bool = False,
    ) -> ClassifiedTransaction:
        txn = NormalizedTransaction(
            id=tx_id,
            timestamp=timestamp,
            asset=asset,
            amount=amount,
            cost_cad=cost_cad,
            source=DataSource.GENERIC_CSV,
            counter_asset=counter_asset,
            counter_amount=counter_amount,
        )
        is_acq = category in (
            TransactionCategory.BUY,
            TransactionCategory.STAKING_REWARD,
            TransactionCategory.AIRDROP,
            TransactionCategory.MINING,
            TransactionCategory.FORK,
            TransactionCategory.PAYMENT_RECEIVED,
        )
        is_disp = category in (
            TransactionCategory.SELL,
            TransactionCategory.PAYMENT_SENT,
            TransactionCategory.NFT_PURCHASE,
            TransactionCategory.NFT_SALE,
        )
        if category == TransactionCategory.SWAP:
            is_acq = True
            is_disp = True

        treatment = CRATreatment.NON_TAXABLE
        if category == TransactionCategory.SELL:
            treatment = CRATreatment.CAPITAL_GAIN
        elif category == TransactionCategory.SWAP:
            treatment = CRATreatment.DEEMED_DISPOSITION
        elif category in (TransactionCategory.STAKING_REWARD, TransactionCategory.MINING):
            treatment = CRATreatment.INCOME

        cls = ClassificationResult(
            category=category,
            confidence=0.95,
            confidence_level=ConfidenceLevel.HIGH,
            reasoning="Test classification",
            cra_treatment=treatment,
            taxable=is_disp or is_taxable,
            generates_acquisition=is_acq,
            generates_disposition=is_disp,
        )
        return ClassifiedTransaction(
            transaction=txn,
            classification=cls,
            review_status=ReviewStatus.AUTO_CLASSIFIED,
        )

    def test_buy_then_sell_pipeline(self):
        """Process buy + sell through the full pipeline."""
        calc = ACBCalculator()
        classified = [
            self._make_classified(
                "BTC", Decimal("1"), Decimal("50000"),
                TransactionCategory.BUY, datetime(2024, 1, 1), "buy1",
            ),
            self._make_classified(
                "BTC", Decimal("1"), Decimal("60000"),
                TransactionCategory.SELL, datetime(2024, 6, 1), "sell1",
            ),
        ]
        events = calc.process_classified_transactions(classified)
        assert len(events) == 1
        assert events[0].gain_loss_cad == Decimal("10000")

    def test_swap_creates_disposition_and_acquisition(self):
        """Swap should dispose old asset and acquire new one."""
        calc = ACBCalculator()
        classified = [
            self._make_classified(
                "ETH", Decimal("10"), Decimal("30000"),
                TransactionCategory.BUY, datetime(2024, 1, 1), "buy1",
            ),
            self._make_classified(
                "ETH", Decimal("2"), Decimal("8000"),
                TransactionCategory.SWAP, datetime(2024, 6, 1), "swap1",
                counter_asset="USDC", counter_amount=Decimal("8000"),
            ),
        ]
        events = calc.process_classified_transactions(classified)
        assert len(events) == 1
        # Sold 2 ETH (ACB $6K) for $8K → $2K gain
        assert events[0].gain_loss_cad == Decimal("2000")
        assert events[0].asset == "ETH"

        # USDC should be acquired with $8K cost base
        usdc_lot = calc.get_lot("USDC")
        assert usdc_lot.total_quantity == Decimal("8000")
        assert usdc_lot.total_cost_cad == Decimal("8000")

    def test_staking_rewards_then_sell(self):
        """
        Staking rewards add to pool at FMV.
        Buy 10 ETH at $3K each ($30K).
        Receive 0.5 ETH staking reward worth $1.5K.
        Pool: 10.5 ETH, $31.5K, ACB/unit = $3K.
        Sell 5 ETH at $4K ($20K) → gain = $20K - $15K = $5K.
        """
        calc = ACBCalculator()
        classified = [
            self._make_classified(
                "ETH", Decimal("10"), Decimal("30000"),
                TransactionCategory.BUY, datetime(2024, 1, 1), "buy1",
            ),
            self._make_classified(
                "ETH", Decimal("0.5"), Decimal("1500"),
                TransactionCategory.STAKING_REWARD, datetime(2024, 3, 1), "stake1",
                is_taxable=True,
            ),
            self._make_classified(
                "ETH", Decimal("5"), Decimal("20000"),
                TransactionCategory.SELL, datetime(2024, 6, 1), "sell1",
            ),
        ]
        events = calc.process_classified_transactions(classified)
        assert len(events) == 1

        lot = calc.get_lot("ETH")
        # Before sell: 10.5 ETH at $31.5K → $3K/ETH
        # Sell 5 ETH: ACB of disposed = $3K * 5 = $15K
        # Gain = $20K - $15K = $5K
        assert events[0].gain_loss_cad == Decimal("5000")
        assert lot.total_quantity == Decimal("5.5")

    def test_fork_zero_cost_then_sell(self):
        """Fork tokens have $0 cost base. Full proceeds = gain."""
        calc = ACBCalculator()
        classified = [
            self._make_classified(
                "BCH", Decimal("1"), Decimal("0"),
                TransactionCategory.FORK, datetime(2024, 1, 1), "fork1",
            ),
            self._make_classified(
                "BCH", Decimal("1"), Decimal("500"),
                TransactionCategory.SELL, datetime(2024, 6, 1), "sell1",
            ),
        ]
        events = calc.process_classified_transactions(classified)
        assert len(events) == 1
        assert events[0].gain_loss_cad == Decimal("500")
        assert events[0].acb_of_disposed == Decimal("0")

    def test_transfer_does_not_affect_pool(self):
        """Transfers between own wallets shouldn't change ACB pool."""
        calc = ACBCalculator()
        classified = [
            self._make_classified(
                "BTC", Decimal("1"), Decimal("50000"),
                TransactionCategory.BUY, datetime(2024, 1, 1), "buy1",
            ),
            self._make_classified(
                "BTC", Decimal("1"), Decimal("0"),
                TransactionCategory.TRANSFER, datetime(2024, 3, 1), "transfer1",
            ),
        ]
        events = calc.process_classified_transactions(classified)
        # Transfers generate no tax events
        assert len(events) == 0
        lot = calc.get_lot("BTC")
        assert lot.total_quantity == Decimal("1")
        assert lot.total_cost_cad == Decimal("50000")

    def test_chronological_sorting(self):
        """Transactions should be processed in chronological order regardless of input order."""
        calc = ACBCalculator()
        # Provide sell before buy — should still work because of sorting
        classified = [
            self._make_classified(
                "BTC", Decimal("0.5"), Decimal("30000"),
                TransactionCategory.SELL, datetime(2024, 6, 1), "sell1",
            ),
            self._make_classified(
                "BTC", Decimal("1"), Decimal("50000"),
                TransactionCategory.BUY, datetime(2024, 1, 1), "buy1",
            ),
        ]
        events = calc.process_classified_transactions(classified)
        assert len(events) == 1
        # Buy first at $50K/BTC, then sell 0.5 for $30K
        # ACB of 0.5 = $25K, gain = $30K - $25K = $5K
        assert events[0].gain_loss_cad == Decimal("5000")

    def test_payment_sent_is_disposition(self):
        """Sending crypto as payment is a deemed disposition."""
        calc = ACBCalculator()
        classified = [
            self._make_classified(
                "ETH", Decimal("10"), Decimal("30000"),
                TransactionCategory.BUY, datetime(2024, 1, 1), "buy1",
            ),
            self._make_classified(
                "ETH", Decimal("1"), Decimal("4000"),
                TransactionCategory.PAYMENT_SENT, datetime(2024, 6, 1), "pay1",
            ),
        ]
        events = calc.process_classified_transactions(classified)
        assert len(events) == 1
        # ACB per unit = $3K, proceeds (FMV) = $4K → gain = $1K
        assert events[0].gain_loss_cad == Decimal("1000")

    def test_gas_fee_increases_acb(self):
        """Gas fees should be added to the asset's cost base."""
        calc = ACBCalculator()
        classified = [
            self._make_classified(
                "ETH", Decimal("1"), Decimal("3000"),
                TransactionCategory.BUY, datetime(2024, 1, 1), "buy1",
            ),
            self._make_classified(
                "ETH", Decimal("0.001"), Decimal("5"),
                TransactionCategory.GAS_FEE, datetime(2024, 2, 1), "gas1",
            ),
            self._make_classified(
                "ETH", Decimal("1"), Decimal("4000"),
                TransactionCategory.SELL, datetime(2024, 6, 1), "sell1",
            ),
        ]
        events = calc.process_classified_transactions(classified)
        assert len(events) == 1
        # ACB = $3000 + $5 gas = $3005. Gain = $4000 - $3005 = $995
        assert events[0].gain_loss_cad == Decimal("995")

    def test_gas_fee_zero_cost_ignored(self):
        """Gas fees with zero CAD value should not affect ACB."""
        calc = ACBCalculator()
        classified = [
            self._make_classified(
                "ETH", Decimal("1"), Decimal("3000"),
                TransactionCategory.BUY, datetime(2024, 1, 1), "buy1",
            ),
            self._make_classified(
                "ETH", Decimal("0.001"), Decimal("0"),
                TransactionCategory.GAS_FEE, datetime(2024, 2, 1), "gas1",
            ),
            self._make_classified(
                "ETH", Decimal("1"), Decimal("4000"),
                TransactionCategory.SELL, datetime(2024, 6, 1), "sell1",
            ),
        ]
        events = calc.process_classified_transactions(classified)
        assert len(events) == 1
        # ACB = $3000, no gas added. Gain = $4000 - $3000 = $1000
        assert events[0].gain_loss_cad == Decimal("1000")
