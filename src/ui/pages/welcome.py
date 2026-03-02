"""Welcome page — first impression and AI-human boundary framing."""

import streamlit as st

from ..components import page_header
from ..theme import COLORS


def render():
    # Hero section
    st.markdown(
        """
        <div style="text-align:center; padding: 20px 0 10px 0;">
            <h1 style="font-size:2.4rem; font-weight:700; color:#1a1a2e; margin-bottom:8px;">
                CryptoTax AI
            </h1>
            <p style="font-size:1.15rem; color:#6c757d; max-width:700px; margin:0 auto; line-height:1.6;">
                AI classifies your crypto transactions.<br>
                Deterministic code does the tax math.<br>
                <strong style="color:#1a1a2e;">You make the final call.</strong>
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("")

    # --- 3-Column Pipeline Visual ---
    st.markdown(
        """
        <div style="display:flex; justify-content:center; gap:12px; margin:10px 0 30px 0; flex-wrap:wrap;">
            <div style="flex:1; min-width:200px; max-width:280px; background:#ffffff; border:1px solid #e5e5e5;
                        border-radius:12px; padding:20px; text-align:center; box-shadow:0 1px 3px rgba(0,0,0,0.04);">
                <div style="font-size:2rem; margin-bottom:8px;">1</div>
                <div style="font-weight:600; color:#1a1a2e; font-size:1rem; margin-bottom:6px;">Data Ingestion</div>
                <div style="color:#6c757d; font-size:0.85rem; line-height:1.4;">
                    Upload exchange CSVs or scan Ethereum addresses directly from the blockchain.
                </div>
            </div>
            <div style="flex:1; min-width:200px; max-width:280px; background:#ffffff; border:1px solid #e5e5e5;
                        border-radius:12px; padding:20px; text-align:center; box-shadow:0 1px 3px rgba(0,0,0,0.04);">
                <div style="font-size:2rem; margin-bottom:8px;">2</div>
                <div style="font-weight:600; color:#1a1a2e; font-size:1rem; margin-bottom:6px;">AI Classification</div>
                <div style="color:#6c757d; font-size:0.85rem; line-height:1.4;">
                    LLM classifies each transaction with chain-of-thought reasoning and confidence scoring.
                </div>
            </div>
            <div style="flex:1; min-width:200px; max-width:280px; background:#ffffff; border:1px solid #e5e5e5;
                        border-radius:12px; padding:20px; text-align:center; box-shadow:0 1px 3px rgba(0,0,0,0.04);">
                <div style="font-size:2rem; margin-bottom:8px;">3</div>
                <div style="font-weight:600; color:#1a1a2e; font-size:1rem; margin-bottom:6px;">Deterministic Tax Engine</div>
                <div style="color:#6c757d; font-size:0.85rem; line-height:1.4;">
                    Pure Python calculates ACB, detects superficial losses, and generates CRA Schedule 3.
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # --- AI-Human Boundary ---
    st.markdown("---")
    st.markdown("### The AI-Human Boundary")
    st.markdown("")

    col_ai, col_stop, col_human = st.columns(3)

    with col_ai:
        st.markdown(
            f"""
            <div style="background:#ffffff; border:1px solid #e5e5e5; border-top:3px solid {COLORS['gain']};
                        border-radius:10px; padding:18px; height:100%;">
                <div style="font-weight:600; color:{COLORS['gain']}; font-size:0.9rem;
                            text-transform:uppercase; margin-bottom:10px;">
                    AI Handles
                </div>
                <ul style="color:#444; font-size:0.88rem; line-height:1.7; padding-left:18px; margin:0;">
                    <li>Transaction classification with structured reasoning</li>
                    <li>Confidence scoring and routing</li>
                    <li>CRA tax treatment mapping</li>
                    <li>Known wallet detection</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_stop:
        st.markdown(
            f"""
            <div style="background:#ffffff; border:1px solid #e5e5e5; border-top:3px solid {COLORS['loss']};
                        border-radius:10px; padding:18px; height:100%;">
                <div style="font-weight:600; color:{COLORS['loss']}; font-size:0.9rem;
                            text-transform:uppercase; margin-bottom:10px;">
                    AI Must Stop At
                </div>
                <ul style="color:#444; font-size:0.88rem; line-height:1.7; padding-left:18px; margin:0;">
                    <li>Tax math (ACB, superficial loss)</li>
                    <li>Final classification approval</li>
                    <li>Filing with the CRA</li>
                    <li>Financial advice of any kind</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_human:
        st.markdown(
            f"""
            <div style="background:#ffffff; border:1px solid #e5e5e5; border-top:3px solid {COLORS['warning']};
                        border-radius:10px; padding:18px; height:100%;">
                <div style="font-weight:600; color:{COLORS['warning']}; font-size:0.9rem;
                            text-transform:uppercase; margin-bottom:10px;">
                    Human Decides
                </div>
                <ul style="color:#444; font-size:0.88rem; line-height:1.7; padding-left:18px; margin:0;">
                    <li>Override any AI classification</li>
                    <li>Review flagged transactions</li>
                    <li>Approve final tax report</li>
                    <li>One wrong "swap" -> "transfer" cascades through every ACB number</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("")

    # --- Confidence Routing Explanation ---
    st.markdown(
        """
        <div style="background:#ffffff; border:1px solid #e5e5e5; border-radius:10px;
                    padding:18px 24px; margin:10px 0 20px 0;">
            <div style="font-weight:600; color:#1a1a2e; font-size:0.95rem; margin-bottom:10px;">
                Confidence-Based Routing
            </div>
            <div style="display:flex; gap:16px; flex-wrap:wrap;">
                <div style="flex:1; min-width:160px;">
                    <span style="background:#e6f7ef; color:#00854d; padding:3px 10px; border-radius:12px;
                                 font-size:0.8rem; font-weight:600;">HIGH (&ge;90%)</span>
                    <div style="color:#6c757d; font-size:0.82rem; margin-top:6px;">Auto-classified. No human review needed.</div>
                </div>
                <div style="flex:1; min-width:160px;">
                    <span style="background:#fff3e0; color:#e67e00; padding:3px 10px; border-radius:12px;
                                 font-size:0.8rem; font-weight:600;">MEDIUM (60-90%)</span>
                    <div style="color:#6c757d; font-size:0.82rem; margin-top:6px;">Flagged for human review. AI shows its reasoning.</div>
                </div>
                <div style="flex:1; min-width:160px;">
                    <span style="background:#fde8e8; color:#dc3545; padding:3px 10px; border-radius:12px;
                                 font-size:0.8rem; font-weight:600;">LOW (&lt;60%)</span>
                    <div style="color:#6c757d; font-size:0.82rem; margin-top:6px;">Escalated. Human must classify manually.</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("")

    # --- Get Started Button ---
    col_start, col_demo = st.columns([3, 1])
    with col_start:
        if st.button("Get Started", type="primary", width="stretch"):
            st.session_state["current_page"] = "upload"
            st.rerun()
    with col_demo:
        if st.button("Load Demo", width="stretch"):
            _load_demo_data()

    st.markdown("")
    st.caption(
        "Built for the CRA weighted-average ACB method. "
        "Supports Wealthsimple, Coinbase, and Ethereum on-chain data. "
        "84 hand-verified unit tests."
    )


def _load_demo_data():
    """Load pre-cached demo classifications and jump to Dashboard."""
    import json
    from pathlib import Path
    from ...ingestion.csv_parser import parse_csv
    from ...ingestion.normalizer import normalize_transactions
    from ...ingestion.validator import validate_transactions
    from ...classifier.router import route_by_confidence
    from ...models import (
        ClassificationResult,
        TransactionCategory,
        CRATreatment,
        ConfidenceLevel,
    )

    # Use __file__-relative paths so it works regardless of CWD
    project_root = Path(__file__).resolve().parents[3]
    cache_path = project_root / "cache" / "demo_classifications.json"
    sample_csv = project_root / "data" / "sample_transactions" / "wealthsimple_test.csv"

    if not cache_path.exists() or not sample_csv.exists():
        st.error("Demo data not found. Please use 'Get Started' to upload your own data.")
        return

    # Load and parse CSV
    with open(sample_csv, "rb") as f:
        raw_txns = parse_csv(f.read(), "wealthsimple")
    normalized = normalize_transactions(raw_txns)
    validate_transactions(normalized)

    # Load cached classifications
    with open(cache_path, "r") as f:
        cache = json.load(f)

    # Build classified transactions from cache — keys are transaction IDs
    classified = []
    for txn in normalized:
        if txn.id in cache:
            entry = cache[txn.id]
            classification = ClassificationResult(
                category=TransactionCategory(entry["category"]),
                confidence=entry["confidence"],
                confidence_level=ConfidenceLevel(entry["confidence_level"]),
                reasoning=entry["reasoning"],
                cra_treatment=CRATreatment(entry["cra_treatment"]),
                taxable=entry["taxable"],
                generates_acquisition=entry.get("generates_acquisition", False),
                generates_disposition=entry.get("generates_disposition", False),
            )
            ct = route_by_confidence(txn, classification)
            classified.append(ct)

    if not classified:
        st.error("Could not match cached classifications to transactions.")
        return

    # Store in session state
    st.session_state["normalized_transactions"] = normalized
    st.session_state["classified_transactions"] = classified
    st.session_state["loaded_sources"] = [{"label": "Demo (Wealthsimple)", "count": len(normalized)}]
    # Clear any stale tax results so dashboard recalculates
    for key in ("tax_summary", "tax_events", "acb_lots"):
        st.session_state.pop(key, None)
    # Clear year-specific summary caches (tax_summary_YYYY)
    for k in [k for k in st.session_state if k.startswith("tax_summary_")]:
        st.session_state.pop(k, None)

    st.session_state["current_page"] = "dashboard"
    st.rerun()
