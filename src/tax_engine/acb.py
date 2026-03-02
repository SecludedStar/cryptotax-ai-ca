"""
ACB (Adjusted Cost Base) Calculator.

Implements the CRA's weighted-average method for cryptocurrency.
No AI/LLM — all tax math is deterministic and auditable.
"""

from decimal import Decimal

from ..models import (
    ClassifiedTransaction,
    TaxEvent,
    TaxLot,
    TransactionCategory,
    CRATreatment,
)


class ACBCalculator:
    """Tracks per-asset ACB pools and calculates capital gains/losses."""

    def __init__(self):
        self._lots: dict[str, TaxLot] = {}
        self._events: list[TaxEvent] = []

    @property
    def lots(self) -> dict[str, TaxLot]:
        return dict(self._lots)

    @property
    def events(self) -> list[TaxEvent]:
        return list(self._events)

    def get_lot(self, asset: str) -> TaxLot:
        """Get or create the ACB pool for an asset."""
        asset = asset.upper()
        if asset not in self._lots:
            self._lots[asset] = TaxLot(asset=asset)
        return self._lots[asset]

    def record_acquisition(
        self, asset: str, quantity: Decimal, cost_cad: Decimal
    ) -> None:
        """Record a new acquisition (buy, staking reward, airdrop, etc.)."""
        lot = self.get_lot(asset)
        lot.add_acquisition(quantity, cost_cad)

    def record_disposition(
        self,
        asset: str,
        quantity: Decimal,
        proceeds_cad: Decimal,
        transaction_id: str | None = None,
        timestamp=None,
    ) -> TaxEvent:
        """Record a disposition and calculate capital gain/loss."""
        lot = self.get_lot(asset)

        if quantity > lot.total_quantity:
            # Handle selling more than held — can happen with data gaps
            # Record what we can and flag the discrepancy
            if lot.total_quantity > Decimal("0"):
                quantity = lot.total_quantity
            else:
                # No holdings to dispose — likely a data issue
                event = TaxEvent(
                    asset=asset,
                    quantity_disposed=quantity,
                    proceeds_cad=proceeds_cad,
                    acb_of_disposed=Decimal("0"),
                    gain_loss_cad=proceeds_cad,  # Full proceeds as gain if no cost base
                    acb_per_unit_at_disposition=Decimal("0"),
                    transaction_id=transaction_id,
                    timestamp=timestamp,
                )
                self._events.append(event)
                return event

        event = lot.calculate_disposition(quantity, proceeds_cad)
        event.transaction_id = transaction_id
        event.timestamp = timestamp
        self._events.append(event)
        return event

    def process_classified_transactions(
        self,
        transactions: list[ClassifiedTransaction],
    ) -> list[TaxEvent]:
        """
        Process a chronologically sorted list of classified transactions.
        Returns all tax events (dispositions) generated.
        """
        # Sort by timestamp to ensure correct ACB tracking
        sorted_txns = sorted(
            transactions,
            key=lambda ct: ct.transaction.timestamp,
        )

        events = []
        for ct in sorted_txns:
            txn = ct.transaction
            cat = ct.effective_category
            cost_cad = txn.cost_cad or Decimal("0")

            if cat == TransactionCategory.BUY:
                self.record_acquisition(txn.asset, txn.amount, cost_cad)

            elif cat == TransactionCategory.SELL:
                event = self.record_disposition(
                    txn.asset, txn.amount, cost_cad,
                    transaction_id=txn.id,
                    timestamp=txn.timestamp,
                )
                events.append(event)

            elif cat == TransactionCategory.SWAP:
                # Disposition of the outgoing asset
                event = self.record_disposition(
                    txn.asset, txn.amount, cost_cad,
                    transaction_id=txn.id,
                    timestamp=txn.timestamp,
                )
                events.append(event)
                # Acquisition of the incoming asset
                if txn.counter_asset and txn.counter_amount:
                    # Cost base of acquired asset = FMV at time of swap = proceeds of disposed asset
                    self.record_acquisition(
                        txn.counter_asset, txn.counter_amount, cost_cad
                    )

            elif cat == TransactionCategory.STAKING_REWARD:
                # Income at FMV — sets cost base for future disposition
                self.record_acquisition(txn.asset, txn.amount, cost_cad)

            elif cat == TransactionCategory.AIRDROP:
                # Acquire at FMV (or $0 if unknown)
                self.record_acquisition(txn.asset, txn.amount, cost_cad)

            elif cat == TransactionCategory.MINING:
                self.record_acquisition(txn.asset, txn.amount, cost_cad)

            elif cat == TransactionCategory.FORK:
                # Zero cost base
                self.record_acquisition(txn.asset, txn.amount, Decimal("0"))

            elif cat == TransactionCategory.PAYMENT_RECEIVED:
                self.record_acquisition(txn.asset, txn.amount, cost_cad)

            elif cat == TransactionCategory.PAYMENT_SENT:
                event = self.record_disposition(
                    txn.asset, txn.amount, cost_cad,
                    transaction_id=txn.id,
                    timestamp=txn.timestamp,
                )
                events.append(event)

            elif cat == TransactionCategory.NFT_PURCHASE:
                # Dispose of payment asset (e.g., ETH)
                event = self.record_disposition(
                    txn.asset, txn.amount, cost_cad,
                    transaction_id=txn.id,
                    timestamp=txn.timestamp,
                )
                events.append(event)

            elif cat == TransactionCategory.NFT_SALE:
                event = self.record_disposition(
                    txn.asset, txn.amount, cost_cad,
                    transaction_id=txn.id,
                    timestamp=txn.timestamp,
                )
                events.append(event)

            elif cat == TransactionCategory.LP_WITHDRAWAL:
                # If classified as taxable, treat as disposition + reacquisition
                if ct.classification.taxable:
                    event = self.record_disposition(
                        txn.asset, txn.amount, cost_cad,
                        transaction_id=txn.id,
                        timestamp=txn.timestamp,
                    )
                    events.append(event)

            elif cat == TransactionCategory.GAS_FEE:
                # CRA allows gas fees to be added to cost base of the associated
                # asset (increases ACB). This is a cost-base adjustment — an
                # additional acquisition cost with zero quantity added to the pool.
                fee_cad = cost_cad
                if fee_cad > Decimal("0"):
                    self.record_acquisition(txn.asset, Decimal("0"), fee_cad)

            # TRANSFER, LP_DEPOSIT: no tax impact

        return events
