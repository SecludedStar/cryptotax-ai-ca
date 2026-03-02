"""Abstract base class for LLM-powered transaction classifiers."""

from abc import ABC, abstractmethod
from typing import Callable, Optional

from ..models import NormalizedTransaction, ClassificationResult


class BaseClassifier(ABC):
    """
    Model-agnostic interface for transaction classification.
    Swap providers by implementing this interface — Gemini, Claude, GPT, or any LLM.
    """

    @abstractmethod
    def classify(
        self,
        transaction: NormalizedTransaction,
        known_wallets: set[str] | None = None,
    ) -> ClassificationResult:
        """Classify a single transaction with reasoning and confidence."""
        ...

    def classify_batch(
        self,
        transactions: list[NormalizedTransaction],
        on_progress: Optional[Callable[[int, int], None]] = None,
        known_wallets: set[str] | None = None,
    ) -> list[ClassificationResult]:
        """
        Classify multiple transactions. Default: sequential single calls.
        Override for batched API calls or parallelism.
        """
        results = []
        total = len(transactions)
        for i, txn in enumerate(transactions):
            result = self.classify(txn, known_wallets)
            results.append(result)
            if on_progress:
                on_progress(i + 1, total)
        return results
