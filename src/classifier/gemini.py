"""Google Gemini implementation of the transaction classifier."""

import json
import re
import time
from typing import Callable, Optional

from google import genai
from google.genai import types
from google.genai.errors import ClientError

from ..models import (
    ClassificationResult,
    ConfidenceLevel,
    CRATreatment,
    NormalizedTransaction,
    TransactionCategory,
)
from .base import BaseClassifier
from .parsing import fallback_classification, parse_classification
from .prompts import (
    SYSTEM_PROMPT,
    build_batch_classification_prompt,
    build_classification_prompt,
    format_transaction_for_prompt,
)

_MIN_REQUEST_INTERVAL = 13.0
_MAX_RETRIES = 2


def _extract_retry_delay(error: ClientError) -> float:
    """Extract retry delay from 429 error message, or return a default."""
    msg = str(error)
    match = re.search(r"retry in (\d+(?:\.\d+)?)s", msg, re.IGNORECASE)
    if match:
        return float(match.group(1)) + 2.0  # Add buffer
    return 40.0  # Default wait


def _reorder_batch_results(
    raw_data: list[dict], expected_count: int
) -> list[dict] | None:
    """
    Reorder LLM batch results by transaction_number to fix misalignment.
    Returns None if transaction_numbers are missing or invalid,
    signalling the caller to fall back to individual classification.
    """
    numbered = {}
    for item in raw_data:
        num = item.get("transaction_number")
        if num is None:
            return None
        try:
            num = int(num)
        except (ValueError, TypeError):
            return None
        if num < 1 or num > expected_count:
            return None
        if num in numbered:
            return None
        numbered[num] = item

    if len(numbered) != expected_count:
        return None

    return [numbered[i] for i in range(1, expected_count + 1)]


class QuotaExhaustedError(Exception):
    """Raised when daily API quota is exhausted and retry won't help."""
    pass


class GeminiClassifier(BaseClassifier):
    """
    Transaction classifier using Google Gemini API (unified SDK).

    Handles free-tier limits gracefully:
    - 429 RPM errors: retries after the suggested delay
    - 429 RPD errors: raises QuotaExhaustedError so caller can fall back
    """

    def __init__(
        self,
        api_key: str,
        model_name: str = "gemini-2.5-flash",
        batch_size: int = 15,
    ):
        self._client = genai.Client(api_key=api_key)
        self._model_name = model_name
        self._batch_size = batch_size
        self._last_request_time = 0.0
        self._quota_exhausted = False

    def _rate_limit(self) -> None:
        """Enforce rate limiting between API calls."""
        elapsed = time.time() - self._last_request_time
        if elapsed < _MIN_REQUEST_INTERVAL:
            time.sleep(_MIN_REQUEST_INTERVAL - elapsed)
        self._last_request_time = time.time()

    def _generate(self, prompt: str) -> str:
        """Call the Gemini API with retry logic for 429 rate limits."""
        if self._quota_exhausted:
            raise QuotaExhaustedError("Daily quota already exhausted")

        for attempt in range(_MAX_RETRIES + 1):
            self._rate_limit()
            try:
                response = self._client.models.generate_content(
                    model=self._model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        response_mime_type="application/json",
                        temperature=0.1,
                    ),
                )
                return response.text
            except ClientError as e:
                if "429" in str(e):
                    msg = str(e).lower()
                    # Daily quota exhausted — no point retrying
                    if "per day" in msg or "rpd" in msg or "requests_per_day" in msg:
                        self._quota_exhausted = True
                        raise QuotaExhaustedError(
                            "Daily API quota exhausted (20 RPD free tier). "
                            "Remaining transactions will use rules-based classifier."
                        ) from e
                    # Per-minute rate limit — wait and retry
                    if attempt < _MAX_RETRIES:
                        delay = _extract_retry_delay(e)
                        time.sleep(delay)
                        continue
                raise

    def classify(
        self,
        transaction: NormalizedTransaction,
        known_wallets: set[str] | None = None,
    ) -> ClassificationResult:
        """Classify a single transaction."""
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
        """
        Classify transactions in batches to minimize API calls.
        With batch_size=15 and 20 RPD, we can classify ~300 transactions per day.
        On quota exhaustion, returns partial results (caller should fall back for rest).
        """
        results: list[ClassificationResult] = []
        total = len(transactions)

        for batch_start in range(0, total, self._batch_size):
            batch = transactions[batch_start : batch_start + self._batch_size]
            batch_strs = [format_transaction_for_prompt(t, known_wallets) for t in batch]

            prompt = build_batch_classification_prompt(batch_strs)

            use_individual = False

            try:
                response_text = self._generate(prompt)
                raw_list = json.loads(response_text)

                # Handle case where response is a single object instead of array
                if isinstance(raw_list, dict):
                    raw_list = [raw_list]

                # Strict count validation
                if len(raw_list) != len(batch):
                    use_individual = True
                else:
                    # Reorder by transaction_number to prevent misalignment
                    ordered = _reorder_batch_results(raw_list, len(batch))
                    if ordered is None:
                        use_individual = True
                    else:
                        for raw in ordered:
                            results.append(parse_classification(raw))

            except QuotaExhaustedError:
                # Return what we have — caller handles the rest
                break

            except (json.JSONDecodeError, KeyError, ValueError):
                use_individual = True

            if use_individual:
                # Classify this batch one-by-one for safety
                for txn in batch:
                    try:
                        result = self.classify(txn)
                        results.append(result)
                    except QuotaExhaustedError:
                        break
                    except Exception:
                        results.append(fallback_classification())

            if on_progress:
                on_progress(min(batch_start + self._batch_size, total), total)

        return results
