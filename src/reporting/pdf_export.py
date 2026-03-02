"""Generate CRA Schedule 3 compatible PDF tax report."""

from io import BytesIO
from decimal import Decimal

from fpdf import FPDF

from ..models import TaxSummary, TaxEvent


# Color constants (RGB tuples)
_DARK = (26, 26, 46)       # #1a1a2e
_WHITE = (255, 255, 255)
_LIGHT_GRAY = (245, 245, 247)  # #f5f5f7
_BORDER = (229, 229, 229)  # #e5e5e5
_GREEN = (0, 133, 77)      # #00854d
_RED = (220, 53, 69)       # #dc3545
_TEXT = (68, 68, 68)


def generate_tax_report_pdf(summary: TaxSummary, events: list[TaxEvent] | None = None) -> bytes:
    """Generate a polished PDF tax report and return as bytes."""
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # --- Dark Header Bar ---
    pdf.set_fill_color(*_DARK)
    pdf.set_text_color(*_WHITE)
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 14, "  CryptoTax AI - Tax Report", new_x="LMARGIN", new_y="NEXT", fill=True)
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 8, f"  CRA Schedule 3 - Capital Gains and Losses | Tax Year {summary.tax_year}", new_x="LMARGIN", new_y="NEXT", fill=True)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(6)

    # --- Summary Section ---
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, "Summary", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)

    _add_summary_row(pdf, "Total Capital Gains:", f"${summary.total_capital_gains:,.2f}", color=_GREEN)
    _add_summary_row(pdf, "Total Capital Losses:", f"${summary.total_capital_losses:,.2f}", color=_RED)
    net_color = _GREEN if summary.net_capital_gain >= 0 else _RED
    _add_summary_row(pdf, "Net Capital Gain/(Loss):", f"${summary.net_capital_gain:,.2f}", color=net_color)
    if summary.taxable_income_from_rewards > Decimal("0"):
        _add_summary_row(
            pdf, "Income (Staking/Mining/Airdrops):",
            f"${summary.taxable_income_from_rewards:,.2f}"
        )
    pdf.ln(2)
    _add_summary_row(pdf, "Total Transactions:", str(summary.total_transactions))
    _add_summary_row(pdf, "Auto-Classified (AI):", str(summary.auto_classified_count))
    _add_summary_row(pdf, "Flagged for Review:", str(summary.flagged_for_review_count))
    pdf.ln(6)

    # --- Disposition Details ---
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, "Disposition Details", new_x="LMARGIN", new_y="NEXT")

    report_events = events or []

    if report_events:
        col_widths = [25, 20, 25, 30, 30, 30, 20]
        headers = ["Date", "Asset", "Quantity", "Proceeds", "ACB", "Gain/Loss", "Superf."]

        # Table header with dark background
        pdf.set_fill_color(*_DARK)
        pdf.set_text_color(*_WHITE)
        pdf.set_font("Helvetica", "B", 8)
        for w, h in zip(col_widths, headers):
            pdf.cell(w, 7, h, border=1, fill=True)
        pdf.ln()

        # Table rows with alternating shading
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "", 8)
        for i, event in enumerate(report_events):
            # Alternate row background
            if i % 2 == 1:
                pdf.set_fill_color(*_LIGHT_GRAY)
                fill = True
            else:
                pdf.set_fill_color(*_WHITE)
                fill = True

            date_str = event.timestamp.strftime("%Y-%m-%d") if event.timestamp else "-"
            pdf.cell(col_widths[0], 6, date_str, border=1, fill=fill)
            pdf.cell(col_widths[1], 6, event.asset, border=1, fill=fill)
            pdf.cell(col_widths[2], 6, f"{event.quantity_disposed:,.4f}", border=1, fill=fill)
            pdf.cell(col_widths[3], 6, f"${event.proceeds_cad:,.2f}", border=1, fill=fill)
            pdf.cell(col_widths[4], 6, f"${event.acb_of_disposed:,.2f}", border=1, fill=fill)

            # Color gain/loss
            gl = float(event.gain_loss_cad)
            if gl >= 0:
                pdf.set_text_color(*_GREEN)
            else:
                pdf.set_text_color(*_RED)
            pdf.cell(col_widths[5], 6, f"${event.gain_loss_cad:,.2f}", border=1, fill=fill)
            pdf.set_text_color(0, 0, 0)

            pdf.cell(col_widths[6], 6, "Yes" if event.is_superficial_loss else "No", border=1, fill=fill)
            pdf.ln()
    else:
        pdf.set_font("Helvetica", "", 10)
        pdf.cell(0, 8, "No dispositions to report.", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(6)

    # --- Per-Asset Summary ---
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 10, "Per-Asset Summary", new_x="LMARGIN", new_y="NEXT")

    if summary.per_asset_summary:
        asset_cols = [25, 30, 30, 30, 30, 30]
        asset_headers = ["Asset", "Acquired", "Disposed", "Gains", "Losses", "Holdings"]

        # Header row
        pdf.set_fill_color(*_DARK)
        pdf.set_text_color(*_WHITE)
        pdf.set_font("Helvetica", "B", 8)
        for w, h in zip(asset_cols, asset_headers):
            pdf.cell(w, 7, h, border=1, fill=True)
        pdf.ln()

        # Data rows
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "", 8)
        for i, (asset, data) in enumerate(sorted(summary.per_asset_summary.items())):
            if i % 2 == 1:
                pdf.set_fill_color(*_LIGHT_GRAY)
            else:
                pdf.set_fill_color(*_WHITE)

            pdf.cell(asset_cols[0], 6, asset, border=1, fill=True)
            pdf.cell(asset_cols[1], 6, f"{data.total_acquired:,.4f}", border=1, fill=True)
            pdf.cell(asset_cols[2], 6, f"{data.total_disposed:,.4f}", border=1, fill=True)

            pdf.set_text_color(*_GREEN)
            pdf.cell(asset_cols[3], 6, f"${data.total_gains:,.2f}", border=1, fill=True)
            pdf.set_text_color(*_RED)
            pdf.cell(asset_cols[4], 6, f"${data.total_losses:,.2f}", border=1, fill=True)
            pdf.set_text_color(0, 0, 0)

            pdf.cell(asset_cols[5], 6, f"{data.current_holdings:,.4f}", border=1, fill=True)
            pdf.ln()

    # --- Footer ---
    pdf.ln(10)
    pdf.set_draw_color(*_BORDER)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(*_TEXT)
    pdf.cell(
        0, 5,
        "AI classifications auto-approved above 90% confidence. Tax calculations are deterministic.",
        new_x="LMARGIN", new_y="NEXT",
    )
    pdf.cell(
        0, 5,
        "Generated by CryptoTax AI. This report is for informational purposes. Consult a tax professional before filing.",
        new_x="LMARGIN", new_y="NEXT",
    )

    return bytes(pdf.output())


def _add_summary_row(pdf: FPDF, label: str, value: str, color: tuple = (0, 0, 0)) -> None:
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(0, 0, 0)
    pdf.cell(80, 7, label)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_text_color(*color)
    pdf.cell(60, 7, value, new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
