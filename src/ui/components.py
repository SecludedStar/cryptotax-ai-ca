"""Reusable UI components for the CryptoTax AI dashboard."""

import streamlit as st
from ..models import ConfidenceLevel


def confidence_badge(confidence: float, level: ConfidenceLevel) -> str:
    """Return HTML for a styled confidence badge."""
    css_class = {
        ConfidenceLevel.HIGH: "confidence-high",
        ConfidenceLevel.MEDIUM: "confidence-medium",
        ConfidenceLevel.LOW: "confidence-low",
    }.get(level, "confidence-low")
    return f'<span class="{css_class}">{confidence:.0%}</span>'


def gain_loss_display(value, prefix: str = "$") -> str:
    """Return colored HTML for a gain/loss value."""
    val = float(value)
    if val > 0:
        return f'<span class="gain">+{prefix}{val:,.2f}</span>'
    elif val < 0:
        return f'<span class="loss">-{prefix}{abs(val):,.2f}</span>'
    return f'<span class="neutral">{prefix}{val:,.2f}</span>'


def ai_reasoning_box(reasoning: str, confidence: float, level: ConfidenceLevel) -> None:
    """Display AI reasoning in a styled box."""
    badge = confidence_badge(confidence, level)
    st.markdown(f"""
    <div class="ai-reasoning">
        <div class="label">AI Reasoning {badge}</div>
        {reasoning}
    </div>
    """, unsafe_allow_html=True)


def category_tag(category: str) -> str:
    """Return HTML for a category tag."""
    display = category.replace("_", " ").title()
    return f'<span class="category-tag">{display}</span>'


def page_header(title: str, subtitle: str = "") -> None:
    """Render a styled page header."""
    st.markdown(f"## {title}")
    if subtitle:
        st.caption(subtitle)
    st.markdown("---")
