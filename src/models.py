"""Core data models for CryptoTax AI."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field


class TransactionCategory(str, Enum):
    BUY = "buy"
    SELL = "sell"
    SWAP = "swap"
    STAKING_REWARD = "staking_reward"
    AIRDROP = "airdrop"
    LP_DEPOSIT = "lp_deposit"
    LP_WITHDRAWAL = "lp_withdrawal"
    GAS_FEE = "gas_fee"
    TRANSFER = "transfer"
    MINING = "mining"
    FORK = "fork"
    PAYMENT_RECEIVED = "payment_received"
    PAYMENT_SENT = "payment_sent"
    NFT_PURCHASE = "nft_purchase"
    NFT_SALE = "nft_sale"
    UNKNOWN = "unknown"


class CRATreatment(str, Enum):
    """How the CRA treats this transaction for tax purposes."""
    CAPITAL_GAIN = "capital_gain"
    CAPITAL_LOSS = "capital_loss"
    INCOME = "income"
    NON_TAXABLE = "non_taxable"
    COST_BASE_ADJUSTMENT = "cost_base_adj"
    DEEMED_DISPOSITION = "deemed_disposition"


class ConfidenceLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ReviewStatus(str, Enum):
    AUTO_CLASSIFIED = "auto_classified"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    OVERRIDDEN = "overridden"


class DataSource(str, Enum):
    WEALTHSIMPLE = "wealthsimple"
    COINBASE = "coinbase"
    SHAKEPAY = "shakepay"
    ETHERSCAN = "etherscan"
    GENERIC_CSV = "generic_csv"


# ---------------------------------------------------------------------------
# Transaction Models
# ---------------------------------------------------------------------------

class NormalizedTransaction(BaseModel):
    """Common schema that all input sources normalize into."""
    id: str
    timestamp: datetime
    asset: str
    amount: Decimal
    cost_cad: Decimal | None = None
    fee_cad: Decimal | None = None
    fee_asset: str | None = None
    fee_amount: Decimal | None = None
    counter_asset: str | None = None
    counter_amount: Decimal | None = None
    source: DataSource
    tx_hash: str | None = None
    from_address: str | None = None
    to_address: str | None = None
    raw_type: str | None = None
    notes: str | None = None


class ClassificationResult(BaseModel):
    """AI classifier output for a single transaction."""
    category: TransactionCategory
    confidence: float = Field(ge=0.0, le=1.0)
    confidence_level: ConfidenceLevel
    reasoning: str
    cra_treatment: CRATreatment
    taxable: bool
    generates_acquisition: bool = False
    generates_disposition: bool = False


class ClassifiedTransaction(BaseModel):
    """A normalized transaction with its AI classification attached."""
    transaction: NormalizedTransaction
    classification: ClassificationResult
    review_status: ReviewStatus = ReviewStatus.AUTO_CLASSIFIED
    human_override_category: TransactionCategory | None = None
    human_notes: str | None = None
    override_timestamp: datetime | None = None

    @property
    def effective_category(self) -> TransactionCategory:
        if self.human_override_category is not None:
            return self.human_override_category
        return self.classification.category


# ---------------------------------------------------------------------------
# Tax Engine Models
# ---------------------------------------------------------------------------

class TaxLot(BaseModel):
    """Tracks the ACB pool for a single asset."""
    asset: str
    total_quantity: Decimal = Decimal("0")
    total_cost_cad: Decimal = Decimal("0")

    @property
    def acb_per_unit(self) -> Decimal:
        if self.total_quantity == 0:
            return Decimal("0")
        return self.total_cost_cad / self.total_quantity

    def add_acquisition(self, quantity: Decimal, cost_cad: Decimal) -> None:
        self.total_quantity += quantity
        self.total_cost_cad += cost_cad

    def calculate_disposition(self, quantity: Decimal, proceeds_cad: Decimal) -> TaxEvent:
        if quantity > self.total_quantity:
            raise ValueError(
                f"Cannot dispose {quantity} {self.asset} — only {self.total_quantity} held"
            )
        acb_of_disposed = self.acb_per_unit * quantity
        gain_loss = proceeds_cad - acb_of_disposed

        event = TaxEvent(
            asset=self.asset,
            quantity_disposed=quantity,
            proceeds_cad=proceeds_cad,
            acb_of_disposed=acb_of_disposed,
            gain_loss_cad=gain_loss,
            acb_per_unit_at_disposition=self.acb_per_unit,
        )

        self.total_quantity -= quantity
        self.total_cost_cad -= acb_of_disposed

        return event


class TaxEvent(BaseModel):
    """A single taxable disposition event."""
    asset: str
    quantity_disposed: Decimal
    proceeds_cad: Decimal
    acb_of_disposed: Decimal
    gain_loss_cad: Decimal
    acb_per_unit_at_disposition: Decimal
    is_superficial_loss: bool = False
    superficial_loss_denied: Decimal = Decimal("0")
    transaction_id: str | None = None
    timestamp: datetime | None = None


class TaxSummary(BaseModel):
    """Aggregate tax position for a reporting period."""
    tax_year: int = 0
    total_capital_gains: Decimal = Decimal("0")
    total_capital_losses: Decimal = Decimal("0")
    net_capital_gain: Decimal = Decimal("0")
    taxable_income_from_rewards: Decimal = Decimal("0")
    total_transactions: int = 0
    auto_classified_count: int = 0
    flagged_for_review_count: int = 0
    per_asset_summary: dict[str, AssetSummary] = Field(default_factory=dict)


class AssetSummary(BaseModel):
    """Per-asset breakdown of tax position."""
    asset: str
    total_acquired: Decimal = Decimal("0")
    total_disposed: Decimal = Decimal("0")
    total_gains: Decimal = Decimal("0")
    total_losses: Decimal = Decimal("0")
    current_holdings: Decimal = Decimal("0")
    current_acb: Decimal = Decimal("0")


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

class ValidationIssue(BaseModel):
    severity: str = Field(description="error, warning, or info")
    message: str
    transaction_id: str | None = None
    field: str | None = None


class ValidationReport(BaseModel):
    total_transactions: int
    valid_count: int
    issues: list[ValidationIssue] = Field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return any(i.severity == "error" for i in self.issues)
