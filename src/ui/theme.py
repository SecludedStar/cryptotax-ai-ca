"""
Clean light theme inspired by Wealthsimple Tax.
Applied via st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
"""

CUSTOM_CSS = """
<style>
    /* --- Global Light Theme --- */
    .stApp {
        background-color: #f5f5f7;
        color: #1a1a2e;
    }

    /* --- Sidebar --- */
    section[data-testid="stSidebar"] {
        background-color: #ffffff;
        border-right: 1px solid #e5e5e5;
    }
    section[data-testid="stSidebar"] .stMarkdown h1,
    section[data-testid="stSidebar"] .stMarkdown h2,
    section[data-testid="stSidebar"] .stMarkdown h3 {
        color: #1a1a2e;
    }

    /* --- Headers --- */
    h1, h2, h3, h4, h5, h6 {
        color: #1a1a2e !important;
        font-weight: 600 !important;
    }

    /* --- Section Header (dark bar like Wealthsimple Tax) --- */
    .ws-section-header {
        background-color: #1a1a2e;
        color: #ffffff;
        padding: 14px 20px;
        border-radius: 10px 10px 0 0;
        font-size: 1rem;
        font-weight: 600;
        letter-spacing: 0.02em;
    }
    .ws-section-body {
        background-color: #ffffff;
        border: 1px solid #e5e5e5;
        border-top: none;
        border-radius: 0 0 10px 10px;
        padding: 20px;
    }

    /* --- Metric Cards --- */
    div[data-testid="stMetric"] {
        background-color: #ffffff;
        border: 1px solid #e5e5e5;
        border-radius: 10px;
        padding: 16px 20px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }
    div[data-testid="stMetric"] label {
        color: #6c757d !important;
        font-size: 0.85rem !important;
    }
    div[data-testid="stMetric"] div[data-testid="stMetricValue"] {
        color: #1a1a2e !important;
        font-size: 1.8rem !important;
        font-weight: 600 !important;
    }

    /* --- Positive/Negative Values --- */
    .gain {
        color: #00854d !important;
        font-weight: 600;
    }
    .loss {
        color: #dc3545 !important;
        font-weight: 600;
    }
    .neutral {
        color: #6c757d !important;
    }

    /* --- Confidence Badges --- */
    .confidence-high {
        background-color: #e6f7ef;
        color: #00854d;
        padding: 2px 10px;
        border-radius: 12px;
        font-size: 0.8rem;
        font-weight: 600;
    }
    .confidence-medium {
        background-color: #fff3e0;
        color: #e67e00;
        padding: 2px 10px;
        border-radius: 12px;
        font-size: 0.8rem;
        font-weight: 600;
    }
    .confidence-low {
        background-color: #fde8e8;
        color: #dc3545;
        padding: 2px 10px;
        border-radius: 12px;
        font-size: 0.8rem;
        font-weight: 600;
    }

    /* --- Buttons --- */
    .stButton > button {
        background-color: #ffffff;
        color: #1a1a2e;
        border: 1px solid #d0d5dd;
        border-radius: 8px;
        transition: all 0.2s;
        font-weight: 500;
    }
    .stButton > button:hover {
        background-color: #f5f5f7;
        border-color: #1a1a2e;
        color: #1a1a2e;
    }

    /* --- Primary Buttons --- */
    .stButton > button[kind="primary"],
    button[data-testid="stBaseButton-primary"] {
        background-color: #1a1a2e !important;
        color: #ffffff !important;
        border: none !important;
        font-weight: 600 !important;
    }
    button[data-testid="stBaseButton-primary"]:hover {
        background-color: #2d2d44 !important;
    }

    /* --- DataFrames / Tables --- */
    .stDataFrame {
        border-radius: 10px;
        overflow: hidden;
        border: 1px solid #e5e5e5;
    }

    /* --- Tabs --- */
    .stTabs [data-baseweb="tab-list"] {
        gap: 4px;
        background-color: transparent;
    }
    .stTabs [data-baseweb="tab"] {
        background-color: #ffffff;
        border-radius: 8px;
        color: #6c757d;
        border: 1px solid #e5e5e5;
    }
    .stTabs [aria-selected="true"] {
        background-color: #1a1a2e !important;
        color: #ffffff !important;
        border-color: #1a1a2e !important;
    }

    /* --- Expanders --- */
    .streamlit-expanderHeader {
        background-color: #ffffff;
        border-radius: 8px;
    }

    /* --- File Uploader --- */
    section[data-testid="stFileUploader"] {
        background-color: #ffffff;
        border: 2px dashed #d0d5dd;
        border-radius: 10px;
        padding: 20px;
    }

    /* --- Progress Bar --- */
    .stProgress > div > div > div {
        background-color: #00854d !important;
    }

    /* --- Select boxes --- */
    div[data-baseweb="select"] > div {
        background-color: #ffffff !important;
        border-color: #d0d5dd !important;
    }

    /* --- Text Input --- */
    .stTextInput > div > div > input {
        background-color: #ffffff !important;
        border-color: #d0d5dd !important;
        color: #1a1a2e !important;
    }

    /* --- Dividers --- */
    hr {
        border-color: #e5e5e5 !important;
    }

    /* --- Hide Streamlit branding --- */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}

    /* --- AI Reasoning Box --- */
    .ai-reasoning {
        background-color: #f8f9fa;
        border: 1px solid #e5e5e5;
        border-left: 3px solid #1a1a2e;
        border-radius: 8px;
        padding: 16px;
        margin: 8px 0;
        font-size: 0.9rem;
        line-height: 1.5;
        color: #444;
    }
    .ai-reasoning .label {
        color: #1a1a2e;
        font-weight: 600;
        font-size: 0.8rem;
        text-transform: uppercase;
        margin-bottom: 8px;
    }

    /* --- Category Tags --- */
    .category-tag {
        display: inline-block;
        padding: 2px 10px;
        border-radius: 12px;
        font-size: 0.8rem;
        font-weight: 600;
        background-color: #f0f2f5;
        border: 1px solid #d0d5dd;
        color: #1a1a2e;
    }

    /* --- Summary Card (Wealthsimple-style) --- */
    .ws-summary-card {
        background-color: #ffffff;
        border: 1px solid #e5e5e5;
        border-radius: 10px;
        padding: 20px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }
    .ws-summary-card .label {
        color: #6c757d;
        font-size: 0.85rem;
        margin-bottom: 4px;
    }
    .ws-summary-card .value {
        font-size: 1.8rem;
        font-weight: 600;
    }

    /* --- Income Warning Card --- */
    .ws-income-card {
        background-color: #ffffff;
        border: 1px solid #e5e5e5;
        border-left: 3px solid #e67e00;
        border-radius: 10px;
        padding: 16px 20px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.04);
    }
    .ws-income-card .label {
        color: #6c757d;
        font-size: 0.85rem;
        margin-bottom: 4px;
    }
    .ws-income-card .value {
        color: #e67e00;
        font-size: 1.4rem;
        font-weight: 600;
    }
</style>
"""


# Color scheme constants
COLORS = {
    "gain": "#00854d",
    "loss": "#dc3545",
    "neutral": "#6c757d",
    "bg_page": "#f5f5f7",
    "bg_card": "#ffffff",
    "bg_hover": "#f0f2f5",
    "border": "#e5e5e5",
    "text": "#1a1a2e",
    "text_muted": "#6c757d",
    "accent": "#1a1a2e",
    "warning": "#e67e00",
    "section_header": "#1a1a2e",
}

# Plotly chart template — font sizes bumped for demo video readability
PLOTLY_LAYOUT = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(color="#1a1a2e", size=16),
    xaxis=dict(gridcolor="#e5e5e5", zerolinecolor="#d0d5dd", title_font_size=15, tickfont_size=14),
    yaxis=dict(gridcolor="#e5e5e5", zerolinecolor="#d0d5dd", title_font_size=15, tickfont_size=14),
    legend=dict(font=dict(size=14)),
    margin=dict(l=40, r=20, t=40, b=40),
)
