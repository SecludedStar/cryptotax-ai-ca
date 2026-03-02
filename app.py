"""
CryptoTax AI — AI-native crypto tax classification for Canadian investors.

Run: streamlit run app.py
"""

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(
    page_title="CryptoTax AI",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Apply custom theme (Wealthsimple-inspired light)
from src.ui.theme import CUSTOM_CSS
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# Initialize session state
if "current_page" not in st.session_state:
    st.session_state["current_page"] = "welcome"

# Sidebar navigation
with st.sidebar:
    st.markdown("# CryptoTax AI")
    st.caption("AI-native crypto tax classification")
    st.markdown("---")

    pages = {
        "welcome": "🏠 Welcome",
        "upload": "📤 Upload",
        "processing": "⚙️ Processing",
        "dashboard": "📊 Dashboard",
        "review": "🔍 Review",
        "report": "📄 Report",
    }

    for key, label in pages.items():
        if st.button(
            label,
            key=f"nav_{key}",
            width="stretch",
            type="primary" if st.session_state["current_page"] == key else "secondary",
        ):
            st.session_state["current_page"] = key
            st.rerun()

    st.markdown("---")
    st.markdown(
        "<div style='color:#6c757d;font-size:0.75rem;'>"
        "AI classifies transactions.<br>"
        "Deterministic Python does the math.<br>"
        "You make the final call."
        "</div>",
        unsafe_allow_html=True,
    )

    # Show data state
    if st.session_state.get("normalized_transactions"):
        n = len(st.session_state["normalized_transactions"])
        sources = st.session_state.get("loaded_sources", [])
        st.caption(f"Loaded: {n} transactions")
        for src in sources:
            st.caption(f"  └ {src['count']} from {src['label']}")
    if st.session_state.get("classified_transactions"):
        n = len(st.session_state["classified_transactions"])
        st.caption(f"Classified: {n} transactions")

# Route to current page
page = st.session_state["current_page"]

if page == "welcome":
    from src.ui.pages.welcome import render
    render()
elif page == "upload":
    from src.ui.pages.upload import render
    render()
elif page == "processing":
    from src.ui.pages.processing import render
    render()
elif page == "dashboard":
    from src.ui.pages.dashboard import render
    render()
elif page == "review":
    from src.ui.pages.review import render
    render()
elif page == "report":
    from src.ui.pages.report import render
    render()
