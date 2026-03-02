"""Processing page — classifies transactions with progress indicator."""

import os
import streamlit as st

from ...classifier.groq_classifier import GroqClassifier, GroqQuotaExhaustedError
from ...classifier.gemini import GeminiClassifier
from ...classifier.mock import MockClassifier, classify_by_rules
from ...classifier.router import route_by_confidence
from ...pricing.enricher import enrich_with_prices
from ...models import (
    ClassificationResult,
    ConfidenceLevel,
    CRATreatment,
    NormalizedTransaction,
    TransactionCategory,
)
from ..components import page_header, ai_reasoning_box


def _get_cache_path() -> str:
    return os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))),
        "cache",
        "demo_classifications.json",
    )


def _is_self_transfer(
    txn: NormalizedTransaction, known_wallets: set[str]
) -> bool:
    if not known_wallets or not txn.from_address or not txn.to_address:
        return False
    return (
        txn.from_address.lower() in known_wallets
        and txn.to_address.lower() in known_wallets
    )


def _make_transfer_classification() -> ClassificationResult:
    return ClassificationResult(
        category=TransactionCategory.TRANSFER,
        confidence=1.0,
        confidence_level=ConfidenceLevel.HIGH,
        reasoning="Both sender and recipient are wallets you own — self-transfer, not taxable.",
        cra_treatment=CRATreatment.NON_TAXABLE,
        taxable=False,
        generates_acquisition=False,
        generates_disposition=False,
    )


def _init_classifier():
    """Pick the best available classifier: Groq > Gemini > Mock."""
    groq_key = os.getenv("GROQ_API_KEY", "")
    gemini_key = os.getenv("GEMINI_API_KEY", "")

    if groq_key:
        return GroqClassifier(api_key=groq_key), "groq"
    elif gemini_key:
        return GeminiClassifier(api_key=gemini_key), "gemini"
    else:
        return MockClassifier(cache_path=_get_cache_path()), "mock"


def render():
    page_header("Classifying Transactions", "AI is analyzing each transaction for CRA tax treatment")

    transactions = st.session_state.get("normalized_transactions", [])
    if not transactions:
        st.warning("No transactions loaded. Go to Upload first.")
        return

    if st.session_state.get("classified_transactions"):
        st.session_state["current_page"] = "dashboard"
        st.rerun()

    classifier, provider = _init_classifier()
    known_wallets = st.session_state.get("known_wallets", set())

    total = len(transactions)
    classified = []

    # Phase 0: Enrich transactions missing CAD prices (e.g. Etherscan on-chain data)
    missing_prices = sum(1 for t in transactions if t.cost_cad is None)
    if missing_prices > 0:
        price_status = st.empty()
        price_bar = st.progress(0)
        price_status.markdown(
            f"**Looking up historical CAD prices for {missing_prices} transactions...**"
        )

        def on_price_progress(current, price_total):
            if price_total > 0:
                price_bar.progress(min(current / price_total, 1.0))

        price_stats = enrich_with_prices(transactions, progress_callback=on_price_progress)

        price_bar.progress(1.0)
        enriched = price_stats["enriched"]
        skipped = price_stats["skipped"]
        if enriched > 0:
            price_status.markdown(
                f"**Price lookup complete** — enriched {enriched} transactions with CAD values"
            )
        if skipped > 0:
            st.caption(
                f"{skipped} transactions could not be priced (unknown token or no data available)"
            )

    # Phase 1: Deterministic self-transfer detection (no AI needed)
    needs_ai: list[NormalizedTransaction] = []
    self_transfer_indices: dict[int, ClassificationResult] = {}

    for i, txn in enumerate(transactions):
        if _is_self_transfer(txn, known_wallets):
            self_transfer_indices[i] = _make_transfer_classification()
        else:
            needs_ai.append(txn)

    # Phase 2: AI classification
    status_text = st.empty()
    progress_bar = st.progress(0)
    detail_text = st.empty()

    if self_transfer_indices:
        detail_text.caption(
            f"Auto-detected {len(self_transfer_indices)} self-transfers between your wallets"
        )

    status_text.markdown("**Running AI analysis...**")

    def on_progress(current, total_count):
        progress = min(current / total_count, 1.0)
        progress_bar.progress(progress)
        try:
            txn = needs_ai[current - 1]
            detail_text.caption(
                f"Analyzing {current} of {total_count} — "
                f"{txn.asset} {txn.raw_type or ''} ({txn.timestamp.strftime('%Y-%m-%d')})"
            )
        except (IndexError, TypeError):
            detail_text.caption(f"Analyzing transaction {current} of {total_count}...")

    ai_results = classifier.classify_batch(
        needs_ai, on_progress=on_progress, known_wallets=known_wallets
    )

    if len(ai_results) > len(needs_ai):
        ai_results = ai_results[: len(needs_ai)]

    ai_classified_count = len(ai_results)

    # Fill remaining with rules-based if quota exhausted
    if len(ai_results) < len(needs_ai):
        remaining = len(needs_ai) - len(ai_results)
        detail_text.caption(
            f"API limit reached — classifying remaining {remaining} with rules-based fallback"
        )
        for txn in needs_ai[len(ai_results):]:
            ai_results.append(classify_by_rules(txn))

    # Phase 3: Merge self-transfer + AI results in original order
    ai_idx = 0
    for i, txn in enumerate(transactions):
        if i in self_transfer_indices:
            result = self_transfer_indices[i]
        else:
            result = ai_results[ai_idx]
            ai_idx += 1
        ct = route_by_confidence(txn, result)
        classified.append(ct)

    progress_bar.progress(1.0)
    status_text.markdown("**Analysis complete**")
    detail_text.caption(f"Classified {total} transactions — {ai_classified_count} by AI")

    st.markdown("### Sample Classifications")

    shown = 0
    for ct in classified:
        if shown >= 3:
            break
        if ct.classification.confidence < 0.90 or ct.classification.category.value not in ("buy", "sell"):
            with st.expander(
                f"{ct.transaction.asset} — {ct.effective_category.value.replace('_', ' ').title()} "
                f"({ct.classification.confidence:.0%} confidence)"
            ):
                col1, col2 = st.columns(2)
                with col1:
                    st.markdown(f"**Asset:** {ct.transaction.asset}")
                    st.markdown(f"**Amount:** {ct.transaction.amount:,.6f}")
                    st.markdown(f"**Date:** {ct.transaction.timestamp.strftime('%Y-%m-%d')}")
                with col2:
                    st.markdown(f"**Category:** {ct.effective_category.value}")
                    st.markdown(f"**CRA Treatment:** {ct.classification.cra_treatment.value}")
                    st.markdown(f"**Taxable:** {'Yes' if ct.classification.taxable else 'No'}")
                ai_reasoning_box(
                    ct.classification.reasoning,
                    ct.classification.confidence,
                    ct.classification.confidence_level,
                )
            shown += 1

    st.session_state["classified_transactions"] = classified

    st.session_state["current_page"] = "dashboard"
    st.rerun()
