"""Groq implementation of the transaction classifier (Llama 3.3 70B)."""

import json
import time
from typing import Callable, Optional

from groq import Groq, RateLimitError

from ..models import (
    ClassificationResult,
    NormalizedTransaction,
)
from .base import BaseClassifier
from .parsing import fallback_classification, parse_classification
from .prompts import (
    SYSTEM_PROMPT,
    build_classification_prompt,
    format_transaction_for_prompt,
)

_MIN_REQUEST_INTERVAL = 5.0
_MAX_RETRIES = 3


class GroqQuotaExhaustedError(Exception):
    """Raised when Groq daily quota (TPD or RPD) is exhausted."""


class GroqClassifier(BaseClassifier):
    """Transaction classifier using Groq API (Llama 3.3 70B Versatile)."""

    def __init__(
        self,
        api_key: str,
        model_name: str = "llama-3.3-70b-versatile",
    ):
        self._client = Groq(api_key=api_key)
        self._model_name = model_name
        self._last_request_time = 0.0
        self._quota_exhausted = False

    def _rate_limit(self) -> None:
        elapsed = time.time() - self._last_request_time
        if elapsed < _MIN_REQUEST_INTERVAL:
            time.sleep(_MIN_REQUEST_INTERVAL - elapsed)
        self._last_request_time = time.time()

    @staticmethod
    def _is_daily_limit(error: RateLimitError) -> bool:
        msg = str(error).lower()
        return any(kw in msg for kw in (
            "per day", "daily", "tokens_per_day", "requests_per_day",
            "tpd", "rpd", "limit has been reached",
        ))

    def _generate(self, prompt: str) -> str:
        if self._quota_exhausted:
            raise GroqQuotaExhaustedError("Daily quota already exhausted")

        for attempt in range(_MAX_RETRIES + 1):
            self._rate_limit()
            try:
                response = self._client.chat.completions.create(
                    model=self._model_name,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": prompt},
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.1,
                )
                return response.choices[0].message.content
            except RateLimitError as e:
                if self._is_daily_limit(e):
                    self._quota_exhausted = True
                    raise GroqQuotaExhaustedError(
                        f"Groq daily quota exhausted: {e}"
                    ) from e
                if attempt < _MAX_RETRIES:
                    time.sleep(5 * (2 ** attempt))
                    continue
                self._quota_exhausted = True
                raise GroqQuotaExhaustedError(
                    f"Groq rate limit after {_MAX_RETRIES} retries: {e}"
                ) from e

    def classify(
        self,
        transaction: NormalizedTransaction,
        known_wallets: set[str] | None = None,
    ) -> ClassificationResult:
        txn_str = format_transaction_for_prompt(transaction, known_wallets)
        prompt = build_classification_prompt(txn_str)

        try:
            raw = json.loads(self._generate(prompt))
            return parse_classification(raw)
        except (json.JSONDecodeError, KeyError, ValueError):
            return fallback_classification()

    def classify_batch(
        self,
        transactions: list[NormalizedTransaction],
        on_progress: Optional[Callable[[int, int], None]] = None,
        known_wallets: set[str] | None = None,
    ) -> list[ClassificationResult]:
        """Classify one at a time — batching caused LLM misalignment."""
        results: list[ClassificationResult] = []
        total = len(transactions)

        for i, txn in enumerate(transactions):
            try:
                result = self.classify(txn, known_wallets)
                results.append(result)
            except GroqQuotaExhaustedError:
                break
            except Exception:
                results.append(fallback_classification())

            if on_progress:
                on_progress(i + 1, total)

        return results
