"""Upload page — two input modes: Exchange CSV or Ethereum Address.

Supports loading multiple sources — each upload/fetch APPENDS to the
combined transaction list so you can mix CSV + on-chain data.
"""

import os
import streamlit as st
import pandas as pd

from ...ingestion.csv_parser import parse_csv
from ...ingestion.etherscan import fetch_ethereum_transactions, EtherscanError
from ...ingestion.normalizer import normalize_transactions
from ...ingestion.validator import validate_transactions
from ..components import page_header


def _clear_downstream_state():
    """Clear classification/tax results when data changes."""
    for key in (
        "classified_transactions",
        "tax_summary",
        "tax_events",
        "acb_lots",
        "ready_to_classify",
        "active_tax_year",
    ):
        st.session_state.pop(key, None)
    # Clear any year-specific summary caches (tax_summary_YYYY)
    year_keys = [k for k in st.session_state if k.startswith("tax_summary_")]
    for k in year_keys:
        st.session_state.pop(k, None)


def _append_transactions(new_txns: list, source_label: str):
    """Append new transactions to the combined list and track sources."""
    _clear_downstream_state()

    existing = st.session_state.get("normalized_transactions", [])
    combined = existing + new_txns
    st.session_state["normalized_transactions"] = combined

    # Track loaded sources for display
    sources = st.session_state.get("loaded_sources", [])
    sources.append({"label": source_label, "count": len(new_txns)})
    st.session_state["loaded_sources"] = sources


def _add_known_wallet(address: str):
    """Register an address as belonging to the user."""
    wallets = st.session_state.get("known_wallets", set())
    wallets.add(address.lower().strip())
    st.session_state["known_wallets"] = wallets


def _clear_all_data():
    """Clear everything — start fresh."""
    _clear_downstream_state()
    for key in (
        "normalized_transactions",
        "validation_report",
        "data_source",
        "loaded_sources",
        "eth_fetch_done",
        "eth_fetch_address",
        "known_wallets",
    ):
        st.session_state.pop(key, None)


def render():
    page_header("Upload Transactions", "Import from exchange CSV and/or scan Ethereum addresses")

    # Show current loaded data summary
    existing = st.session_state.get("normalized_transactions", [])
    sources = st.session_state.get("loaded_sources", [])

    if existing:
        source_parts = [f"{s['count']} from {s['label']}" for s in sources]
        st.info(
            f"**{len(existing)} transactions loaded** — "
            + ", ".join(source_parts)
            + ". Add more below or classify."
        )

        col_classify, col_clear = st.columns([3, 1])
        with col_classify:
            if st.button("Classify All Transactions", type="primary", width="stretch"):
                st.session_state["ready_to_classify"] = True
                st.session_state["current_page"] = "processing"
                st.rerun()
        with col_clear:
            if st.button("Clear All", width="stretch"):
                _clear_all_data()
                st.rerun()

        st.markdown("---")

    tab_csv, tab_eth = st.tabs(["Exchange CSV", "Ethereum Address"])

    with tab_csv:
        _render_csv_upload()

    with tab_eth:
        _render_eth_address()


def _render_csv_upload():
    source = st.selectbox(
        "Exchange format",
        options=["wealthsimple", "shakepay", "coinbase", "generic"],
        format_func=lambda x: x.replace("_", " ").title(),
    )

    uploaded = st.file_uploader(
        "Upload CSV export",
        type=["csv"],
        help="Export your transaction history from your exchange and upload it here.",
    )

    if uploaded is not None:
        file_bytes = uploaded.read()
        try:
            raw_txns = parse_csv(file_bytes, source)
            normalized = normalize_transactions(raw_txns)
            validation = validate_transactions(normalized)

            st.success(f"Parsed **{len(normalized)}** transactions from {source.title()}")

            if validation.issues:
                with st.expander(f"Data quality: {len(validation.issues)} issues found"):
                    for issue in validation.issues:
                        icon = {"error": "🔴", "warning": "🟡", "info": "🔵"}.get(
                            issue.severity, "⚪"
                        )
                        st.markdown(f"{icon} {issue.message}")

            # Show preview
            if normalized:
                preview_data = []
                for txn in normalized[:20]:
                    preview_data.append({
                        "Date": txn.timestamp.strftime("%Y-%m-%d %H:%M"),
                        "Type": txn.raw_type or "—",
                        "Asset": txn.asset,
                        "Amount": f"{txn.amount:,.6f}",
                        "CAD Value": f"${txn.cost_cad:,.2f}" if txn.cost_cad else "—",
                    })
                st.dataframe(pd.DataFrame(preview_data), width="stretch", hide_index=True)
                if len(normalized) > 20:
                    st.caption(f"Showing 20 of {len(normalized)} transactions")

            st.session_state["_pending_csv_txns"] = normalized
            st.session_state["_pending_csv_source"] = source
            st.session_state["validation_report"] = validation

            if st.button("Add Transactions", type="primary", width="stretch"):
                pending = st.session_state.get("_pending_csv_txns", [])
                src = st.session_state.get("_pending_csv_source", source)
                _append_transactions(pending, src.title())
                st.session_state.pop("_pending_csv_txns", None)
                st.session_state.pop("_pending_csv_source", None)
                st.rerun()

        except Exception as e:
            st.error(f"Failed to parse CSV: {e}")


def _render_eth_address():
    st.markdown(
        "Paste an Ethereum address to fetch its full transaction history from the blockchain."
    )

    # Load API key silently from .env — no need to expose to user
    api_key = os.getenv("ETHERSCAN_API_KEY", "").strip()

    address = st.text_input(
        "Ethereum address",
        placeholder="0x...",
    )

    # Auto-fetch when a new valid address is entered (triggers on Enter)
    already_fetched = st.session_state.get("eth_fetch_address", "")
    should_fetch = (
        address
        and address != already_fetched
        and address.startswith("0x")
        and len(address) == 42
    )

    if should_fetch:
        if not api_key:
            st.warning("Etherscan API key is required for V2 API. Set ETHERSCAN_API_KEY in .env")
        else:
            with st.spinner("Fetching on-chain transactions from Etherscan..."):
                try:
                    raw_txns = fetch_ethereum_transactions(
                        address, api_key=api_key
                    )
                    normalized = normalize_transactions(raw_txns)
                    validation = validate_transactions(normalized)

                    st.session_state["_pending_eth_txns"] = normalized
                    st.session_state["_pending_eth_address"] = address
                    st.session_state["validation_report"] = validation
                    st.session_state["eth_fetch_done"] = True
                    st.session_state["eth_fetch_address"] = address
                    st.rerun()

                except EtherscanError as e:
                    st.error(f"Etherscan API error: {e}")
                except Exception as e:
                    st.error(f"Failed to fetch transactions: {e}")
    elif address and (not address.startswith("0x") or len(address) != 42):
        st.warning("Please enter a valid Ethereum address (0x + 40 hex characters)")

    # Phase 2: Show results and add button (persists across reruns)
    if st.session_state.get("eth_fetch_done") and st.session_state.get("_pending_eth_txns"):
        normalized = st.session_state["_pending_eth_txns"]
        fetch_addr = st.session_state.get("eth_fetch_address", address)
        validation = st.session_state.get("validation_report")

        st.success(
            f"Fetched **{len(normalized)}** transactions for `{fetch_addr[:8]}...{fetch_addr[-6:]}`"
        )

        if validation and validation.issues:
            with st.expander(f"Data quality: {len(validation.issues)} issues found"):
                for issue in validation.issues:
                    icon = {"error": "🔴", "warning": "🟡", "info": "🔵"}.get(
                        issue.severity, "⚪"
                    )
                    st.markdown(f"{icon} {issue.message}")

        if normalized:
            preview_data = []
            for txn in normalized[:20]:
                preview_data.append({
                    "Date": txn.timestamp.strftime("%Y-%m-%d %H:%M"),
                    "Type": txn.raw_type or "—",
                    "Asset": txn.asset,
                    "Amount": f"{txn.amount:,.6f}",
                    "From": f"{txn.from_address[:8]}..." if txn.from_address else "—",
                    "To": f"{txn.to_address[:8]}..." if txn.to_address else "—",
                })
            st.dataframe(
                pd.DataFrame(preview_data),
                width="stretch",
                hide_index=True,
            )
            if len(normalized) > 20:
                st.caption(f"Showing 20 of {len(normalized)} transactions")

        if st.button(
            "Add Transactions",
            type="primary",
            key="add_eth",
            width="stretch",
        ):
            pending = st.session_state.get("_pending_eth_txns", [])
            addr = st.session_state.get("eth_fetch_address", "Etherscan")
            _add_known_wallet(addr)
            _append_transactions(pending, f"ETH {addr[:8]}...")
            # Clean up pending state but keep eth_fetch_address
            # so the same address doesn't re-fetch on rerun
            st.session_state.pop("_pending_eth_txns", None)
            st.session_state.pop("_pending_eth_address", None)
            st.session_state.pop("eth_fetch_done", None)
            st.rerun()
