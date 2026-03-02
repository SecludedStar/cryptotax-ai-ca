"""Report page — tax summary and CRA Schedule 3 export."""

import streamlit as st
import pandas as pd
from decimal import Decimal

from ...tax_engine.acb import ACBCalculator
from ...tax_engine.superficial_loss import detect_superficial_losses
from ...tax_engine.summary import compute_tax_summary
from ...reporting.pdf_export import generate_tax_report_pdf
from ...models import ReviewStatus
from ..components import page_header
from ..theme import COLORS


def render():
    page_header("Tax Report", "CRA Schedule 3 — Capital Gains & Losses Summary")

    classified = st.session_state.get("classified_transactions", [])
    if not classified:
        st.warning("No classified transactions. Go to Upload first.")
        return

    # Ensure ACB is calculated
    if "tax_events" not in st.session_state:
        acb = ACBCalculator()
        events = acb.process_classified_transactions(classified)
        events = detect_superficial_losses(classified, events)
        st.session_state["tax_events"] = events
        st.session_state["acb_lots"] = acb.lots

    all_events = st.session_state.get("tax_events", [])
    lots = st.session_state.get("acb_lots", {})

    # --- Tax Year Selector ---
    available_years = sorted(
        {ct.transaction.timestamp.year for ct in classified}, reverse=True
    )
    default_year = st.session_state.get("active_tax_year", available_years[0] if available_years else 0)
    if default_year in available_years:
        default_idx = available_years.index(default_year)
    else:
        default_idx = 0

    if len(available_years) > 1:
        selected_year = st.selectbox(
            "Tax Year",
            options=available_years,
            index=default_idx,
            key="report_tax_year",
        )
    else:
        selected_year = available_years[0] if available_years else 0

    # Keep dashboard in sync
    st.session_state["active_tax_year"] = selected_year

    summary = compute_tax_summary(classified, all_events, lots, tax_year=selected_year)

    # Filter events to selected year for the report
    events = [
        e for e in all_events
        if e.timestamp and e.timestamp.year == selected_year
    ]

    # --- Report Header (Wealthsimple-style dark bar) ---
    st.markdown(f"""
    <div class="ws-section-header">
        CRA Schedule 3 — Capital Gains (or Losses)
    </div>
    <div class="ws-section-body" style="padding:12px 20px;">
        <strong>Tax Year:</strong> {summary.tax_year} &nbsp; | &nbsp; <strong>Taxpayer:</strong> [Your Name]
    </div>
    """, unsafe_allow_html=True)
    st.markdown("")

    # --- Summary Box ---
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown(f"""
        <div class="ws-summary-card">
            <div class="label">Total Capital Gains</div>
            <div class="value" style="color:{COLORS['gain']};">
                ${summary.total_capital_gains:,.2f}
            </div>
        </div>
        """, unsafe_allow_html=True)
    with col2:
        st.markdown(f"""
        <div class="ws-summary-card">
            <div class="label">Total Capital Losses</div>
            <div class="value" style="color:{COLORS['loss']};">
                ${summary.total_capital_losses:,.2f}
            </div>
        </div>
        """, unsafe_allow_html=True)
    with col3:
        net_color = COLORS["gain"] if summary.net_capital_gain >= 0 else COLORS["loss"]
        st.markdown(f"""
        <div class="ws-summary-card">
            <div class="label">Net Capital Gain/(Loss)</div>
            <div class="value" style="color:{net_color};">
                ${summary.net_capital_gain:,.2f}
            </div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("")

    if summary.taxable_income_from_rewards > 0:
        st.markdown(f"""
        <div class="ws-income-card">
            <div class="label">Income from Staking/Mining/Airdrops (Report on T1 as Income)</div>
            <div class="value">${summary.taxable_income_from_rewards:,.2f}</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("---")

    # --- Overrides Applied (filtered to selected tax year) ---
    overridden = [
        ct for ct in classified
        if ct.review_status == ReviewStatus.OVERRIDDEN
        and ct.human_override_category
        and ct.transaction.timestamp.year == selected_year
    ]
    if overridden:
        st.markdown("### Human Overrides Applied")
        override_rows = []
        for ct in overridden:
            txn = ct.transaction
            ai_cat = ct.classification.category.value.replace("_", " ").title()
            final_cat = ct.human_override_category.value.replace("_", " ").title()
            override_rows.append({
                "Date": txn.timestamp.strftime("%Y-%m-%d"),
                "Asset": txn.asset,
                "Amount": f"{txn.amount:,.6f}",
                "AI Classification": ai_cat,
                "→ Final (Human)": final_cat,
                "Reason": ct.human_notes or "—",
            })
        st.dataframe(
            pd.DataFrame(override_rows),
            width="stretch",
            hide_index=True,
        )
        st.markdown("---")

    # --- Disposition Details ---
    st.markdown("### Disposition Details")
    if events:
        rows = []
        for event in events:
            gl = float(event.gain_loss_cad)
            if gl >= 0:
                gl_display = f'<span style="color:{COLORS["gain"]}; font-weight:600;">+${gl:,.2f}</span>'
            else:
                gl_display = f'<span style="color:{COLORS["loss"]}; font-weight:600;">-${abs(gl):,.2f}</span>'
            rows.append({
                "Date": event.timestamp.strftime("%Y-%m-%d") if event.timestamp else "—",
                "Asset": event.asset,
                "Quantity": f"{event.quantity_disposed:,.8f}",
                "Proceeds (CAD)": f"${event.proceeds_cad:,.2f}",
                "ACB (CAD)": f"${event.acb_of_disposed:,.2f}",
                "Gain/(Loss)": gl_display,
                "Superficial": "Yes" if event.is_superficial_loss else "No",
            })
        df = pd.DataFrame(rows)
        st.markdown(
            df.to_html(escape=False, index=False),
            unsafe_allow_html=True,
        )
    else:
        st.caption("No dispositions to report.")

    st.markdown("---")

    # --- Holdings Summary ---
    st.markdown("### Current Holdings (End of Period)")
    if lots:
        holdings_rows = []
        for asset, lot in sorted(lots.items()):
            if lot.total_quantity > Decimal("0"):
                holdings_rows.append({
                    "Asset": asset,
                    "Quantity": f"{lot.total_quantity:,.6f}",
                    "Total ACB (CAD)": f"${lot.total_cost_cad:,.2f}",
                    "ACB/Unit (CAD)": f"${lot.acb_per_unit:,.2f}",
                })
        if holdings_rows:
            st.dataframe(
                pd.DataFrame(holdings_rows),
                width="stretch",
                hide_index=True,
            )
    else:
        st.caption("No holdings to display.")

    st.markdown("---")

    # --- Export Options ---
    st.markdown("### Export")

    # PDF Report
    pdf_bytes = generate_tax_report_pdf(summary, events=events)
    st.download_button(
        "Download PDF Report (CRA Schedule 3)",
        data=pdf_bytes,
        file_name=f"cryptotax_report_{summary.tax_year}.pdf",
        mime="application/pdf",
        width="stretch",
        type="primary",
    )

    # Filter classified transactions to selected year for CSV export
    year_classified = [
        ct for ct in classified
        if ct.transaction.timestamp.year == selected_year
    ]

    col_a, col_b = st.columns(2)
    with col_a:
        # Export transactions as CSV (filtered to selected tax year)
        if year_classified:
            csv_rows = []
            for ct in year_classified:
                txn = ct.transaction
                row = {
                    "Date": txn.timestamp.isoformat(),
                    "Asset": txn.asset,
                    "Amount": f"{txn.amount:.8f}",
                    "CAD Value": f"{txn.cost_cad:.2f}" if txn.cost_cad else "",
                    "AI Category": ct.classification.category.value,
                    "Final Category": ct.effective_category.value,
                    "CRA Treatment": ct.classification.cra_treatment.value,
                    "Taxable": ct.classification.taxable,
                    "Confidence": f"{ct.classification.confidence:.2f}",
                    "Review Status": ct.review_status.value,
                    "AI Reasoning": ct.classification.reasoning,
                    "Override Reason": ct.human_notes or "",
                    "Override Time": ct.override_timestamp.isoformat() if ct.override_timestamp else "",
                }
                csv_rows.append(row)
            csv_df = pd.DataFrame(csv_rows)
            csv_data = csv_df.to_csv(index=False)
            st.download_button(
                "Download Classified Transactions (CSV)",
                data=csv_data,
                file_name=f"cryptotax_classified_{summary.tax_year}.csv",
                mime="text/csv",
                width="stretch",
            )

    with col_b:
        # Export tax events
        if events:
            event_rows = []
            for event in events:
                event_rows.append({
                    "Date": event.timestamp.isoformat() if event.timestamp else "",
                    "Asset": event.asset,
                    "Quantity Disposed": f"{event.quantity_disposed:.8f}",
                    "Proceeds CAD": f"{event.proceeds_cad:.2f}",
                    "ACB of Disposed": f"{event.acb_of_disposed:.2f}",
                    "Capital Gain/Loss": f"{event.gain_loss_cad:.2f}",
                    "Superficial Loss": event.is_superficial_loss,
                })
            events_df = pd.DataFrame(event_rows)
            events_csv = events_df.to_csv(index=False)
            st.download_button(
                "Download Tax Events (CSV)",
                data=events_csv,
                file_name=f"cryptotax_schedule3_{summary.tax_year}.csv",
                mime="text/csv",
                width="stretch",
            )

    st.markdown("---")
    if st.button("Back to Dashboard", width="stretch"):
        st.session_state["current_page"] = "dashboard"
        st.rerun()
