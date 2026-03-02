"""Human review page — browse ALL AI classifications grouped by confidence tier."""

import streamlit as st
from datetime import datetime
from decimal import Decimal

from ...models import (
    ClassifiedTransaction,
    ConfidenceLevel,
    ReviewStatus,
    TransactionCategory,
)
from ...classifier.router import (
    get_review_queue,
    get_auto_classified,
    classification_stats,
    HIGH_CONFIDENCE_THRESHOLD,
    LOW_CONFIDENCE_THRESHOLD,
)
from ..components import page_header, ai_reasoning_box
from ..theme import COLORS


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _tier_transactions(classified: list[ClassifiedTransaction]):
    """Split all transactions into three confidence tiers."""
    high, medium, low = [], [], []
    for ct in classified:
        conf = ct.classification.confidence
        if conf >= HIGH_CONFIDENCE_THRESHOLD:
            high.append(ct)
        elif conf >= LOW_CONFIDENCE_THRESHOLD:
            medium.append(ct)
        else:
            low.append(ct)
    # Sort each tier: lowest confidence first (most interesting at top)
    high.sort(key=lambda c: c.classification.confidence)
    medium.sort(key=lambda c: c.classification.confidence)
    low.sort(key=lambda c: c.classification.confidence)
    return high, medium, low


def _status_icon(ct: ClassifiedTransaction) -> str:
    return {
        ReviewStatus.AUTO_CLASSIFIED: "○",
        ReviewStatus.PENDING_REVIEW: "◉",
        ReviewStatus.APPROVED: "✅",
        ReviewStatus.OVERRIDDEN: "✏️",
    }.get(ct.review_status, "⬜")


def _status_label(ct: ClassifiedTransaction) -> str:
    return {
        ReviewStatus.AUTO_CLASSIFIED: "Auto-classified",
        ReviewStatus.PENDING_REVIEW: "Pending review",
        ReviewStatus.APPROVED: "Approved",
        ReviewStatus.OVERRIDDEN: "Overridden",
    }.get(ct.review_status, "Unknown")


# ---------------------------------------------------------------------------
# Tax impact preview
# ---------------------------------------------------------------------------

_DISPOSITION_CATEGORIES = {
    TransactionCategory.SELL,
    TransactionCategory.SWAP,
    TransactionCategory.PAYMENT_SENT,
    TransactionCategory.NFT_PURCHASE,
    TransactionCategory.NFT_SALE,
}

_ACQUISITION_CATEGORIES = {
    TransactionCategory.BUY,
    TransactionCategory.STAKING_REWARD,
    TransactionCategory.AIRDROP,
    TransactionCategory.MINING,
    TransactionCategory.FORK,
    TransactionCategory.PAYMENT_RECEIVED,
}


def _show_tax_impact_preview(ct: ClassifiedTransaction, new_category: TransactionCategory):
    """Show estimated tax impact when overriding a classification."""
    txn = ct.transaction
    old_category = ct.classification.category
    cost_cad = txn.cost_cad or Decimal("0")
    lots = st.session_state.get("acb_lots", {})

    if new_category == old_category:
        return  # No change

    messages = []

    # Check if changing TO a disposition category
    if new_category in _DISPOSITION_CATEGORIES and old_category not in _DISPOSITION_CATEGORIES:
        lot = lots.get(txn.asset.upper())
        if lot and lot.total_quantity > Decimal("0"):
            acb_per_unit = lot.acb_per_unit
            acb_of_disposed = acb_per_unit * txn.amount
            estimated_gl = cost_cad - acb_of_disposed
            if estimated_gl >= 0:
                messages.append(
                    f'<span style="color:{COLORS["gain"]}; font-weight:600;">'
                    f'Estimated capital gain: +${float(estimated_gl):,.2f}</span>'
                )
            else:
                messages.append(
                    f'<span style="color:{COLORS["loss"]}; font-weight:600;">'
                    f'Estimated capital loss: -${float(abs(estimated_gl)):,.2f}</span>'
                )
        else:
            messages.append(
                f'No {txn.asset} holdings on record — would generate '
                f'${float(cost_cad):,.2f} gain (full proceeds, zero cost base)'
            )

    # Check if changing FROM a disposition category
    elif new_category not in _DISPOSITION_CATEGORIES and old_category in _DISPOSITION_CATEGORIES:
        messages.append("Removes a taxable disposition — capital gain/loss would be eliminated")

    # Check if changing TO an income category
    if new_category in (TransactionCategory.STAKING_REWARD, TransactionCategory.MINING, TransactionCategory.AIRDROP):
        if cost_cad > Decimal("0"):
            messages.append(
                f'Would add ${float(cost_cad):,.2f} as taxable income '
                f'(100% inclusion rate)'
            )

    # Check if changing TO a transfer (non-taxable)
    if new_category == TransactionCategory.TRANSFER:
        messages.append("Non-taxable — no ACB or capital gains impact")

    if messages:
        impact_html = "<br>".join(messages)
        st.markdown(
            f'<div style="background:#f8f9fa; border:1px solid #e5e5e5; border-left:3px solid {COLORS["warning"]}; '
            f'border-radius:8px; padding:10px 14px; margin:6px 0; font-size:0.88rem;">'
            f'<strong>Tax Impact Preview:</strong><br>{impact_html}</div>',
            unsafe_allow_html=True,
        )


# ---------------------------------------------------------------------------
# Transaction card (reused across all tiers)
# ---------------------------------------------------------------------------

def _render_transaction_card(
    ct: ClassifiedTransaction,
    idx: int,
    tier_prefix: str,
    category_options: list[str],
):
    """Render a single transaction as an expander with details + actions."""
    txn = ct.transaction
    cls = ct.classification
    icon = _status_icon(ct)
    is_reviewed = ct.review_status in (ReviewStatus.APPROVED, ReviewStatus.OVERRIDDEN)

    # Show override target in label: "✏️ ETH — Airdrop (70%) → Staking Reward — Overridden"
    override_arrow = ""
    if ct.human_override_category and ct.review_status == ReviewStatus.OVERRIDDEN:
        override_arrow = f" → {ct.human_override_category.value.replace('_', ' ').title()}"

    label = (
        f"{icon} {txn.asset} — "
        f"{cls.category.value.replace('_', ' ').title()} "
        f"({cls.confidence:.0%}){override_arrow} — "
        f"{_status_label(ct)}"
    )

    with st.expander(label, expanded=False):
        # Transaction details
        col_l, col_r = st.columns(2)
        with col_l:
            st.markdown(f"**Date:** {txn.timestamp.strftime('%Y-%m-%d %H:%M')}")
            st.markdown(f"**Asset:** {txn.asset}")
            st.markdown(f"**Amount:** {txn.amount:,.6f}")
            if txn.cost_cad:
                st.markdown(f"**CAD Value:** ${txn.cost_cad:,.2f}")
        with col_r:
            st.markdown(f"**Source:** {txn.source.value}")
            if txn.raw_type:
                st.markdown(f"**Original Type:** {txn.raw_type}")
            if txn.tx_hash:
                st.markdown(f"**TX Hash:** `{txn.tx_hash[:16]}...`")
            if txn.notes:
                st.markdown(f"**Notes:** {txn.notes}")

        # AI reasoning
        ai_reasoning_box(cls.reasoning, cls.confidence, cls.confidence_level)

        st.markdown(
            f"**AI Classification:** {cls.category.value.replace('_', ' ').title()} → "
            f"{cls.cra_treatment.value.replace('_', ' ').title()}"
        )

        # Action buttons
        key_suffix = f"{tier_prefix}_{idx}"
        col_approve, col_override = st.columns(2)
        with col_approve:
            btn_label = "Approve" if not is_reviewed else "Re-approve"
            btn_type = "primary" if not is_reviewed else "secondary"
            if st.button(btn_label, key=f"approve_{key_suffix}", width="stretch", type=btn_type):
                ct.review_status = ReviewStatus.APPROVED
                ct.human_override_category = None
                st.rerun()

        with col_override:
            # Default to current override if already overridden, else blank
            current_override = ct.human_override_category.value if ct.human_override_category else ""
            default_idx = ([""] + category_options).index(current_override) if current_override in category_options else 0

            override = st.selectbox(
                "Override category",
                options=[""] + category_options,
                index=default_idx,
                key=f"override_{key_suffix}",
                format_func=lambda x: "Select to override..." if x == "" else x.replace("_", " ").title(),
            )
            if override:
                new_cat = TransactionCategory(override)

                # Show tax impact preview
                _show_tax_impact_preview(ct, new_cat)

                # Override reason (audit trail)
                notes = st.text_input(
                    "Reason for override (optional)",
                    value=ct.human_notes or "",
                    key=f"notes_{key_suffix}",
                    placeholder="e.g., This is actually a staking reward from Lido",
                )

                # Confirm button — user clicks when ready (no auto-rerun)
                if st.button(
                    f"Confirm Override → {override.replace('_', ' ').title()}",
                    key=f"confirm_{key_suffix}",
                    type="primary",
                    width="stretch",
                ):
                    ct.review_status = ReviewStatus.OVERRIDDEN
                    ct.human_override_category = new_cat
                    ct.human_notes = notes if notes else None
                    ct.override_timestamp = datetime.now()
                    # Clear cached tax results so dashboard recalculates
                    for stale_key in ("tax_summary", "tax_events", "acb_lots"):
                        st.session_state.pop(stale_key, None)
                    # Clear year-specific summary caches (tax_summary_YYYY)
                    for k in [k for k in st.session_state if k.startswith("tax_summary_")]:
                        st.session_state.pop(k, None)
                    st.rerun()


# ---------------------------------------------------------------------------
# Tier section renderer
# ---------------------------------------------------------------------------

def _render_tier(
    title: str,
    emoji: str,
    description: str,
    transactions: list[ClassifiedTransaction],
    tier_prefix: str,
    category_options: list[str],
    default_expanded: bool = False,
):
    """Render one confidence tier section."""
    count = len(transactions)
    if count == 0:
        return

    reviewed = sum(
        1 for ct in transactions
        if ct.review_status in (ReviewStatus.APPROVED, ReviewStatus.OVERRIDDEN)
    )

    st.markdown(f"### {emoji} {title} ({count})")
    st.caption(description)

    # Batch approve for this tier
    pending_in_tier = [
        ct for ct in transactions
        if ct.review_status in (ReviewStatus.PENDING_REVIEW, ReviewStatus.AUTO_CLASSIFIED)
    ]
    if pending_in_tier:
        col_batch, col_info = st.columns([1, 2])
        with col_batch:
            if st.button(
                f"Approve All {len(pending_in_tier)}",
                key=f"batch_{tier_prefix}",
                width="stretch",
            ):
                for ct in pending_in_tier:
                    ct.review_status = ReviewStatus.APPROVED
                    ct.human_override_category = None
                st.rerun()
        with col_info:
            if reviewed > 0:
                st.markdown(f"*{reviewed}/{count} already reviewed*")

    for i, ct in enumerate(transactions):
        _render_transaction_card(ct, i, tier_prefix, category_options)

    st.markdown("---")


# ---------------------------------------------------------------------------
# Main render
# ---------------------------------------------------------------------------

def render():
    page_header(
        "Review AI Classifications",
        "All transactions grouped by confidence — inspect reasoning, approve, or override any classification",
    )

    classified = st.session_state.get("classified_transactions", [])
    if not classified:
        st.warning("No classified transactions. Go to Upload first.")
        return

    # Split into tiers
    high, medium, low = _tier_transactions(classified)

    # Stats bar
    stats = classification_stats(classified)
    reviewed_count = sum(
        1 for ct in classified
        if ct.review_status in (ReviewStatus.APPROVED, ReviewStatus.OVERRIDDEN)
    )

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Transactions", stats["total"])
    with col2:
        st.metric(
            "High Confidence",
            len(high),
            help=f"≥{HIGH_CONFIDENCE_THRESHOLD:.0%} — auto-classified, review optional",
        )
    with col3:
        st.metric(
            "Needs Review",
            len(medium) + len(low),
            help=f"<{HIGH_CONFIDENCE_THRESHOLD:.0%} — AI recommends you review these",
        )
    with col4:
        st.metric("Reviewed by You", reviewed_count)

    st.markdown("---")

    category_options = [c.value for c in TransactionCategory if c != TransactionCategory.UNKNOWN]

    # ---------- Low confidence (needs attention) ----------
    _render_tier(
        title="Needs Attention",
        emoji="🔴",
        description=f"Confidence below {LOW_CONFIDENCE_THRESHOLD:.0%} — AI is uncertain. Review strongly recommended.",
        transactions=low,
        tier_prefix="low",
        category_options=category_options,
        default_expanded=True,
    )

    # ---------- Medium confidence (recommended review) ----------
    _render_tier(
        title="Recommended Review",
        emoji="🟡",
        description=f"Confidence {LOW_CONFIDENCE_THRESHOLD:.0%}–{HIGH_CONFIDENCE_THRESHOLD:.0%} — AI is fairly sure but suggests a quick look.",
        transactions=medium,
        tier_prefix="med",
        category_options=category_options,
        default_expanded=True,
    )

    # ---------- High confidence (auto-classified) ----------
    _render_tier(
        title="Auto-Classified (High Confidence)",
        emoji="🟢",
        description=f"Confidence ≥{HIGH_CONFIDENCE_THRESHOLD:.0%} — AI is confident. No review needed, but you can inspect any transaction.",
        transactions=high,
        tier_prefix="high",
        category_options=category_options,
        default_expanded=False,
    )

    # ---------- Global batch approve ----------
    all_pending = [
        ct for ct in classified
        if ct.review_status in (ReviewStatus.PENDING_REVIEW, ReviewStatus.AUTO_CLASSIFIED)
    ]
    if all_pending:
        st.markdown("### Batch Actions")
        if st.button(
            f"Approve All {len(all_pending)} Remaining",
            width="stretch",
        ):
            for ct in all_pending:
                ct.review_status = ReviewStatus.APPROVED
                ct.human_override_category = None
            st.rerun()

    # Navigation
    st.markdown("---")
    col_a, col_b = st.columns(2)
    with col_a:
        if st.button("Back to Dashboard", width="stretch"):
            if "tax_summary" in st.session_state:
                del st.session_state["tax_summary"]
            st.session_state["current_page"] = "dashboard"
            st.rerun()
    with col_b:
        if st.button("Generate Report", width="stretch"):
            if "tax_summary" in st.session_state:
                del st.session_state["tax_summary"]
            st.session_state["current_page"] = "report"
            st.rerun()
