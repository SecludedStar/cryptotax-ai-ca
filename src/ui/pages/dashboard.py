"""Dashboard page — summary metrics, charts, and transaction table."""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from decimal import Decimal

from ...tax_engine.acb import ACBCalculator
from ...tax_engine.superficial_loss import detect_superficial_losses
from ...tax_engine.summary import compute_tax_summary
from ...models import ReviewStatus, ConfidenceLevel
from ..components import page_header, gain_loss_display
from ..theme import COLORS, PLOTLY_LAYOUT


def _ensure_acb_calculated(classified):
    """Run ACB calculations once and cache events + lots (year-independent)."""
    if "tax_events" not in st.session_state:
        acb = ACBCalculator()
        events = acb.process_classified_transactions(classified)
        events = detect_superficial_losses(classified, events)
        st.session_state["tax_events"] = events
        st.session_state["acb_lots"] = acb.lots


def _get_available_years(classified) -> list[int]:
    """Extract sorted list of unique tax years from transaction data."""
    years = sorted({ct.transaction.timestamp.year for ct in classified}, reverse=True)
    return years


def _get_summary(classified, tax_year: int):
    """Get or recompute the tax summary for a specific year."""
    cache_key = f"tax_summary_{tax_year}"
    if cache_key not in st.session_state:
        events = st.session_state["tax_events"]
        lots = st.session_state["acb_lots"]
        summary = compute_tax_summary(classified, events, lots, tax_year=tax_year)
        st.session_state[cache_key] = summary
    return st.session_state[cache_key]


def render():
    classified = st.session_state.get("classified_transactions", [])
    if not classified:
        st.warning("No classified transactions. Go to Upload first.")
        return

    # Run ACB calculations once (covers all years for correct cumulative tracking)
    _ensure_acb_calculated(classified)

    # Tax year selector
    available_years = _get_available_years(classified)
    default_year = st.session_state.get("active_tax_year")
    if default_year and default_year in available_years:
        default_idx = available_years.index(default_year)
    else:
        default_idx = 0

    if len(available_years) > 1:
        col_title, col_year = st.columns([3, 1])
        with col_year:
            selected_year = st.selectbox(
                "Tax Year",
                options=available_years,
                index=default_idx,
                key="dashboard_tax_year",
            )
    else:
        selected_year = available_years[0] if available_years else 0

    summary = _get_summary(classified, selected_year)

    # Also store for report page to pick up
    st.session_state["tax_summary"] = summary
    st.session_state["active_tax_year"] = selected_year

    page_header("Tax Dashboard", f"{summary.tax_year} Canadian Crypto Tax Summary")

    # --- Metric Cards ---
    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.metric("Total Transactions", summary.total_transactions)
    with col2:
        auto_rate = (
            summary.auto_classified_count / summary.total_transactions * 100
            if summary.total_transactions > 0
            else 0
        )
        st.metric("Auto-Classified", f"{auto_rate:.0f}%")
    with col3:
        st.metric("Capital Gains", f"${summary.total_capital_gains:,.2f}")
    with col4:
        st.metric("Capital Losses", f"${summary.total_capital_losses:,.2f}")
    with col5:
        net = summary.net_capital_gain
        delta_color = "normal" if net >= 0 else "inverse"
        st.metric("Net Position", f"${net:,.2f}", delta_color=delta_color)

    if summary.taxable_income_from_rewards > 0:
        st.info(
            f"Staking/mining/airdrop income: **${summary.taxable_income_from_rewards:,.2f}** "
            f"(taxable as regular income)"
        )

    st.markdown("---")

    # --- Charts Row ---
    col_chart1, col_chart2 = st.columns(2)

    with col_chart1:
        st.markdown("### Classification Confidence")
        _render_confidence_chart(classified)

    with col_chart2:
        st.markdown("### Gains & Losses by Asset")
        _render_asset_chart(summary)

    st.markdown("---")

    # --- Oversell Warnings (filtered to selected year) ---
    all_events = st.session_state.get("tax_events", [])
    year_events = [
        e for e in all_events
        if e.timestamp and e.timestamp.year == selected_year
    ]
    oversold = [e for e in year_events if e.acb_per_unit_at_disposition == Decimal("0") and e.acb_of_disposed == Decimal("0")]
    if oversold:
        st.markdown("### ⚠ Data Discrepancies")
        for event in oversold:
            qty = f"{event.quantity_disposed:,.6f}"
            st.warning(
                f"**{event.asset}**: Disposition of {qty} units with no recorded holdings. "
                f"This may indicate missing buy transactions or data from a different period. "
                f"Full proceeds treated as capital gain."
            )
        st.markdown("---")

    # --- Superficial Losses ---
    superficial = [e for e in year_events if e.is_superficial_loss]
    if superficial:
        st.markdown("### ⚠ Superficial Losses Detected")
        for event in superficial:
            loss_amt = f"{abs(event.gain_loss_cad):,.2f}"
            denied_amt = f"{event.superficial_loss_denied:,.2f}"
            st.warning(
                f"**{event.asset}**: Loss of \\${loss_amt} denied — "
                f"identical property acquired within 30 days. "
                f"Denied amount (\\${denied_amt}) added to ACB of repurchased units."
            )
        st.markdown("---")

    # --- Classification Quality Metrics ---
    overridden = [ct for ct in classified if ct.review_status == ReviewStatus.OVERRIDDEN]
    auto_count = sum(1 for ct in classified if ct.review_status == ReviewStatus.AUTO_CLASSIFIED)
    approved = sum(1 for ct in classified if ct.review_status == ReviewStatus.APPROVED)
    pending = sum(1 for ct in classified if ct.review_status == ReviewStatus.PENDING_REVIEW)

    if auto_count + approved + len(overridden) > 0:
        total_decided = auto_count + approved + len(overridden)
        agreement_rate = (auto_count + approved) / total_decided * 100 if total_decided > 0 else 0
        st.markdown("### Classification Quality")
        col_q1, col_q2, col_q3, col_q4 = st.columns(4)
        with col_q1:
            st.metric("Auto-Classified", auto_count)
        with col_q2:
            st.metric("Human Approved", approved)
        with col_q3:
            st.metric("Overridden", len(overridden))
        with col_q4:
            st.metric("AI Agreement", f"{agreement_rate:.1f}%")

        if overridden:
            with st.expander(f"View {len(overridden)} override(s)"):
                for ct in overridden:
                    orig = ct.classification.category.value.replace("_", " ").title()
                    new = ct.effective_category.value.replace("_", " ").title()
                    note = f" — *{ct.human_notes}*" if ct.human_notes else ""
                    st.markdown(f"- **{ct.transaction.asset}**: {orig} -> {new}{note}")
        st.markdown("---")

    # --- Transaction Table ---
    st.markdown("### All Transactions")
    _render_transaction_table(classified)

    # --- Navigation ---
    review_count = summary.flagged_for_review_count
    col_a, col_b = st.columns(2)
    with col_a:
        if review_count > 0:
            if st.button(
                f"Review {review_count} Flagged Transactions",
                type="primary",
                width="stretch",
            ):
                st.session_state["current_page"] = "review"
                st.rerun()
    with col_b:
        if st.button("Generate Report", width="stretch"):
            st.session_state["current_page"] = "report"
            st.rerun()


def _render_confidence_chart(classified):
    """Plotly histogram of confidence scores."""
    confidences = [ct.classification.confidence for ct in classified]

    fig = go.Figure()
    fig.add_trace(go.Histogram(
        x=confidences,
        nbinsx=20,
        marker_color=COLORS["accent"],
        opacity=0.8,
    ))
    fig.add_vline(x=0.90, line_dash="dash", line_color=COLORS["gain"],
                  annotation_text="Auto-classify threshold",
                  annotation_font_size=14)
    fig.add_vline(x=0.60, line_dash="dash", line_color=COLORS["warning"],
                  annotation_text="Review threshold",
                  annotation_font_size=14)
    fig.update_layout(
        **PLOTLY_LAYOUT,
        xaxis_title="Confidence Score",
        yaxis_title="Count",
        showlegend=False,
        height=300,
    )
    st.plotly_chart(fig, width="stretch")


def _render_asset_chart(summary):
    """Plotly bar chart of gains/losses per asset."""
    assets = []
    gains = []
    losses = []
    for asset, data in sorted(summary.per_asset_summary.items()):
        if data.total_gains > 0 or data.total_losses > 0:
            assets.append(asset)
            gains.append(float(data.total_gains))
            losses.append(-float(data.total_losses))

    if not assets:
        st.caption("No capital gains or losses to display")
        return

    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="Gains", x=assets, y=gains,
        marker_color=COLORS["gain"],
    ))
    fig.add_trace(go.Bar(
        name="Losses", x=assets, y=losses,
        marker_color=COLORS["loss"],
    ))
    fig.update_layout(**PLOTLY_LAYOUT)
    fig.update_layout(
        barmode="relative",
        yaxis_title="CAD ($)",
        showlegend=True,
        legend=dict(font=dict(size=14), orientation="h", y=1.1),
        height=300,
    )
    st.plotly_chart(fig, width="stretch")


def _render_transaction_table(classified):
    """Render the full transaction table with color coding."""
    rows = []
    for ct in classified:
        txn = ct.transaction
        conf = ct.classification.confidence
        status_icon = {
            ReviewStatus.AUTO_CLASSIFIED: "○",
            ReviewStatus.PENDING_REVIEW: "◉",
            ReviewStatus.APPROVED: "✅",
            ReviewStatus.OVERRIDDEN: "✏️",
        }.get(ct.review_status, "❓")

        # Show override clearly: "Airdrop → Staking Reward"
        ai_category = ct.classification.category.value.replace("_", " ").title()
        if ct.human_override_category:
            final_category = ct.human_override_category.value.replace("_", " ").title()
            type_display = f"{ai_category} → {final_category}"
        else:
            type_display = ai_category

        rows.append({
            "Status": status_icon,
            "Date": txn.timestamp.strftime("%Y-%m-%d"),
            "Asset": txn.asset,
            "Type": type_display,
            "Amount": f"{txn.amount:,.6f}",
            "CAD": f"${txn.cost_cad:,.2f}" if txn.cost_cad else "—",
            "Confidence": f"{conf:.0%}",
            "Taxable": "Yes" if ct.classification.taxable else "No",
            "CRA Treatment": ct.classification.cra_treatment.value.replace("_", " ").title(),
        })

    df = pd.DataFrame(rows)
    st.dataframe(df, width="stretch", hide_index=True, height=400)
