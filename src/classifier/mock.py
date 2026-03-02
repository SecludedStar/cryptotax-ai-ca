"""Mock classifier using pre-cached results or rules-based fallback."""

import json
from pathlib import Path
from typing import Callable, Optional

from ..models import (
    ClassificationResult,
    ConfidenceLevel,
    CRATreatment,
    NormalizedTransaction,
    TransactionCategory,
)
from .base import BaseClassifier
from .parsing import confidence_to_level


# Rules-based fallback for common transaction types
_RULES_MAP: dict[str, dict] = {
    "buy": {
        "category": "buy",
        "confidence": 0.98,
        "reasoning": "Standard purchase on exchange. Adds to adjusted cost base pool.",
        "cra_treatment": "non_taxable",
        "taxable": False,
        "generates_acquisition": True,
        "generates_disposition": False,
    },
    "sell": {
        "category": "sell",
        "confidence": 0.97,
        "reasoning": "Standard sale on exchange. Triggers capital gain/loss calculation based on ACB.",
        "cra_treatment": "capital_gain",
        "taxable": True,
        "generates_acquisition": False,
        "generates_disposition": True,
    },
    "send": {
        "category": "transfer",
        "confidence": 0.75,
        "reasoning": "Outgoing transfer — likely to own wallet or exchange, but could be a gift or payment. Flagged for review.",
        "cra_treatment": "non_taxable",
        "taxable": False,
        "generates_acquisition": False,
        "generates_disposition": False,
    },
    "receive": {
        "category": "transfer",
        "confidence": 0.70,
        "reasoning": "Incoming transfer — could be from own wallet, a purchase, gift, or airdrop. Context needed.",
        "cra_treatment": "non_taxable",
        "taxable": False,
        "generates_acquisition": False,
        "generates_disposition": False,
    },
    "swap": {
        "category": "swap",
        "confidence": 0.95,
        "reasoning": "Token swap is a deemed disposition under CRA rules. The original asset is disposed, and the new asset is acquired at FMV.",
        "cra_treatment": "deemed_disposition",
        "taxable": True,
        "generates_acquisition": True,
        "generates_disposition": True,
    },
    "staking_reward": {
        "category": "staking_reward",
        "confidence": 0.96,
        "reasoning": "Staking reward received. CRA treats as income at fair market value at time of receipt. Sets cost base for future disposition.",
        "cra_treatment": "income",
        "taxable": True,
        "generates_acquisition": True,
        "generates_disposition": False,
    },
    "airdrop": {
        "category": "airdrop",
        "confidence": 0.65,
        "reasoning": "Airdrop received. Tax treatment depends on whether it was solicited (income) or unsolicited (may be zero cost base). Flagged for human review.",
        "cra_treatment": "income",
        "taxable": True,
        "generates_acquisition": True,
        "generates_disposition": False,
    },
    "gas_fee": {
        "category": "gas_fee",
        "confidence": 0.93,
        "reasoning": "Network gas fee. Can be added to cost base of associated transaction or treated as a deductible expense.",
        "cra_treatment": "cost_base_adj",
        "taxable": False,
        "generates_acquisition": False,
        "generates_disposition": False,
    },
    "transfer": {
        "category": "transfer",
        "confidence": 0.92,
        "reasoning": "Transfer between own wallets. Non-taxable event — no change in beneficial ownership.",
        "cra_treatment": "non_taxable",
        "taxable": False,
        "generates_acquisition": False,
        "generates_disposition": False,
    },
    "deposit": {
        "category": "transfer",
        "confidence": 0.90,
        "reasoning": "Deposit/transfer in from external wallet or exchange. Non-taxable — no change in beneficial ownership.",
        "cra_treatment": "non_taxable",
        "taxable": False,
        "generates_acquisition": False,
        "generates_disposition": False,
    },
    "withdrawal": {
        "category": "transfer",
        "confidence": 0.90,
        "reasoning": "Withdrawal/transfer out to external wallet or exchange. Non-taxable — no change in beneficial ownership.",
        "cra_treatment": "non_taxable",
        "taxable": False,
        "generates_acquisition": False,
        "generates_disposition": False,
    },
    "earnings": {
        "category": "staking_reward",
        "confidence": 0.94,
        "reasoning": "Interest/earnings from platform lending or earn program. CRA treats as income at fair market value at time of receipt.",
        "cra_treatment": "income",
        "taxable": True,
        "generates_acquisition": True,
        "generates_disposition": False,
    },
    "staking": {
        "category": "staking_reward",
        "confidence": 0.96,
        "reasoning": "Staking reward received. CRA treats as income at fair market value at time of receipt. Sets cost base for future disposition.",
        "cra_treatment": "income",
        "taxable": True,
        "generates_acquisition": True,
        "generates_disposition": False,
    },
    "lp_deposit": {
        "category": "lp_deposit",
        "confidence": 0.82,
        "reasoning": "Liquidity pool deposit. Generally treated as non-taxable since assets are still under your control, but treatment can vary. Review recommended.",
        "cra_treatment": "non_taxable",
        "taxable": False,
        "generates_acquisition": False,
        "generates_disposition": False,
    },
    "lp_withdrawal": {
        "category": "lp_withdrawal",
        "confidence": 0.71,
        "reasoning": "Liquidity pool withdrawal. If the withdrawn value differs from the deposited value due to impermanent loss or gain, this may trigger a taxable event. Requires careful analysis.",
        "cra_treatment": "capital_gain",
        "taxable": True,
        "generates_acquisition": True,
        "generates_disposition": True,
    },
    "nft_purchase": {
        "category": "nft_purchase",
        "confidence": 0.88,
        "reasoning": "NFT purchased with crypto. The payment asset (e.g., ETH) is disposed — triggering capital gain/loss. The NFT is acquired at cost.",
        "cra_treatment": "deemed_disposition",
        "taxable": True,
        "generates_acquisition": True,
        "generates_disposition": True,
    },
    "fork": {
        "category": "fork",
        "confidence": 0.85,
        "reasoning": "Fork token received. CRA guidance suggests zero cost base until disposed. Not a taxable event at receipt.",
        "cra_treatment": "non_taxable",
        "taxable": False,
        "generates_acquisition": True,
        "generates_disposition": False,
    },
    "mining": {
        "category": "mining",
        "confidence": 0.94,
        "reasoning": "Mining reward. CRA treats as business income or income at fair market value.",
        "cra_treatment": "income",
        "taxable": True,
        "generates_acquisition": True,
        "generates_disposition": False,
    },
}


def classify_by_rules(txn: NormalizedTransaction) -> ClassificationResult:
    """Classify using rules-based matching on raw_type."""
    raw_type = (txn.raw_type or "").lower().strip()

    # Try exact match first
    if raw_type in _RULES_MAP:
        data = _RULES_MAP[raw_type]
    # Try partial matching
    elif any(key in raw_type for key in ("buy", "purchase")):
        data = _RULES_MAP["buy"]
    elif any(key in raw_type for key in ("sell", "sale")):
        data = _RULES_MAP["sell"]
    elif "swap" in raw_type or "trade" in raw_type or "convert" in raw_type:
        data = _RULES_MAP["swap"]
    elif "stak" in raw_type or "reward" in raw_type:
        data = _RULES_MAP["staking_reward"]
    elif "airdrop" in raw_type or "drop" in raw_type:
        data = _RULES_MAP["airdrop"]
    elif "gas" in raw_type or "fee" in raw_type:
        data = _RULES_MAP["gas_fee"]
    elif raw_type in ("transfer in", "transfer out", "transfer", "deposit", "withdrawal"):
        data = _RULES_MAP.get(raw_type, _RULES_MAP["transfer"])
    elif "deposit" in raw_type or "transfer in" in raw_type:
        data = _RULES_MAP["deposit"]
    elif "withdraw" in raw_type or "transfer out" in raw_type:
        data = _RULES_MAP["withdrawal"]
    elif "earn" in raw_type or "interest" in raw_type or "lending" in raw_type:
        data = _RULES_MAP["earnings"]
    elif "lp" in raw_type and "deposit" in raw_type:
        data = _RULES_MAP["lp_deposit"]
    elif "lp" in raw_type and ("withdraw" in raw_type or "removal" in raw_type):
        data = _RULES_MAP["lp_withdrawal"]
    elif "nft" in raw_type and ("buy" in raw_type or "purchase" in raw_type or "mint" in raw_type):
        data = _RULES_MAP["nft_purchase"]
    elif "fork" in raw_type:
        data = _RULES_MAP["fork"]
    elif "min" in raw_type:
        data = _RULES_MAP["mining"]
    elif "token_send" in raw_type or "send" in raw_type:
        data = _RULES_MAP["send"]
    elif "token_receive" in raw_type or "receive" in raw_type or "internal_receive" in raw_type:
        data = _RULES_MAP["receive"]
    else:
        data = {
            "category": "unknown",
            "confidence": 0.30,
            "reasoning": f"Unknown transaction type: '{raw_type}'. Cannot classify with confidence. Human review required.",
            "cra_treatment": "non_taxable",
            "taxable": False,
            "generates_acquisition": False,
            "generates_disposition": False,
        }

    confidence = data["confidence"]

    return ClassificationResult(
        category=TransactionCategory(data["category"]),
        confidence=confidence,
        confidence_level=confidence_to_level(confidence),
        reasoning=data["reasoning"],
        cra_treatment=CRATreatment(data["cra_treatment"]),
        taxable=data["taxable"],
        generates_acquisition=data["generates_acquisition"],
        generates_disposition=data["generates_disposition"],
    )


class MockClassifier(BaseClassifier):
    """
    Classifier that uses pre-cached results or rules-based fallback.
    Perfect for demo videos (instant) and development (no API cost).
    """

    def __init__(self, cache_path: Optional[str] = None):
        self._cache: dict[str, dict] = {}
        if cache_path:
            path = Path(cache_path)
            if path.exists():
                with open(path) as f:
                    self._cache = json.load(f)

    def classify(
        self,
        transaction: NormalizedTransaction,
        known_wallets: set[str] | None = None,
    ) -> ClassificationResult:
        """Check cache first, then fall back to rules-based classification."""
        cache_key = transaction.id
        if cache_key in self._cache:
            return _parse_cached(self._cache[cache_key])
        return classify_by_rules(transaction)

    def classify_batch(
        self,
        transactions: list[NormalizedTransaction],
        on_progress: Optional[Callable[[int, int], None]] = None,
        known_wallets: set[str] | None = None,
    ) -> list[ClassificationResult]:
        results = []
        total = len(transactions)
        for i, txn in enumerate(transactions):
            results.append(self.classify(txn, known_wallets))
            if on_progress:
                on_progress(i + 1, total)
        return results

    def save_cache(self, cache_path: str, classified: list) -> None:
        """Save classification results to cache for future use."""
        cache = {}
        for ct in classified:
            cache[ct.transaction.id] = ct.classification.model_dump(mode="json")
        with open(cache_path, "w") as f:
            json.dump(cache, f, indent=2, default=str)


def _parse_cached(data: dict) -> ClassificationResult:
    """Parse a cached classification dict."""
    confidence = float(data.get("confidence", 0.5))

    return ClassificationResult(
        category=TransactionCategory(data["category"]),
        confidence=confidence,
        confidence_level=confidence_to_level(confidence),
        reasoning=data.get("reasoning", "Loaded from cache"),
        cra_treatment=CRATreatment(data.get("cra_treatment", "non_taxable")),
        taxable=data.get("taxable", False),
        generates_acquisition=data.get("generates_acquisition", False),
        generates_disposition=data.get("generates_disposition", False),
    )
