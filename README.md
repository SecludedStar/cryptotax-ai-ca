# CryptoTax AI

AI-native crypto tax classification and reconciliation for Canadian investors.

## What It Does

CryptoTax AI transforms raw cryptocurrency transaction history into CRA-ready tax intelligence. It accepts data from exchange CSV exports (Wealthsimple, Coinbase) or directly from the Ethereum blockchain via address lookup, then uses AI to classify each transaction with chain-of-thought reasoning and confidence scoring.

**The key architectural decision:** AI classifies transactions. Deterministic Python does the tax math. The LLM never calculates your Adjusted Cost Base.

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                     CryptoTax AI System                       │
├──────────────────────────────────────────────────────────────┤
│                                                              │
│  Data Sources          AI Classifier          Tax Engine     │
│  ┌─────────────┐      ┌──────────────┐      ┌───────────┐   │
│  │ Exchange CSV │─────>│ LLM + Rules  │─────>│    ACB    │   │
│  │ ETH Address  │      │ (Reasoning)  │      │ (Determ.) │   │
│  └─────────────┘      └──────┬───────┘      └───────────┘   │
│                               │                              │
│                        Confidence Router                     │
│                        ┌──────┴──────┐                       │
│                   Auto-Pass     Human Review                 │
│                   (≥90%)        (60-90%)                     │
│                                                              │
│  ┌──────────────────────────────────────────────────────┐    │
│  │        Streamlit Dashboard (Wealthsimple-inspired)    │    │
│  │  Welcome → Upload → Classify → Dashboard → Review     │    │
│  │  → Report → PDF/CSV Export                            │    │
│  └──────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────┘
```

## Human/AI Boundaries

| Layer | AI Owns | Human Reviews | AI Never Does |
|-------|---------|---------------|---------------|
| Classification | Standard buys/sells/swaps (>90% of txns) | Ambiguous DeFi, airdrops, forks | — |
| Calculation | — | — | Tax math (ACB, superficial loss) |
| Optimization | Identifies opportunities | Decides whether to act | Executes trades |
| Reporting | Generates CRA Schedule 3 draft | Final sign-off | Files with CRA |

## Features

- **Two input modes**: Exchange CSV upload or Ethereum address on-chain lookup
- **AI classification** with chain-of-thought reasoning and confidence scoring
- **Confidence routing**: High (auto-pass), medium (human review), low (escalated)
- **CRA-compliant ACB calculations** using weighted average method
- **Superficial loss detection** with CRA 30-day rule (30 before + day of + 30 after)
- **Known wallet tracking**: Deterministic self-transfer detection saves API calls
- **Human review interface** with approve/override for flagged transactions
- **Tax dashboard** with interactive Plotly charts
- **Report generation** with PDF and CSV export
- **Pre-cached demo mode** for instant dashboard loading without API calls
- **Wealthsimple-inspired light theme** with clean, professional UI

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Frontend | Streamlit + custom Wealthsimple-inspired CSS |
| AI Engine | Groq Llama 3.3 70B (primary), Google Gemini (fallback), Mock (demo/offline) |
| Tax Engine | Pure deterministic Python |
| Data Models | Pydantic v2 |
| Charts | Plotly |
| On-chain Data | Etherscan API |
| PDF Export | FPDF2 |

The LLM interface is abstract — swap Groq for Claude, GPT, Gemini, or any provider with a one-line config change.

## Quick Start

```bash
# Clone and install
git clone https://github.com/grantdonst/cryptotax-ai.git
cd cryptotax-ai
pip install -r requirements.txt

# Set up API keys (optional — works without for rules-based classification)
cp .env.example .env
# Edit .env with your Groq API key from https://console.groq.com

# Run
streamlit run app.py
```

## Project Structure

```
cryptotax-ai/
├── app.py                        # Streamlit entry point
├── src/
│   ├── models.py                 # Pydantic data models
│   ├── ingestion/                # CSV parsing + Etherscan fetcher
│   ├── classifier/               # AI classification (Groq + Gemini + mock + prompts)
│   ├── tax_engine/               # ACB calculator + superficial loss + summary
│   ├── pricing/                  # Historical CAD price lookups (CryptoCompare)
│   ├── reporting/                # PDF export
│   └── ui/                       # Streamlit pages + theme
├── data/sample_transactions/     # Realistic sample datasets (3 CSVs)
├── tests/                        # 84 passing tests
├── cache/                        # Pre-cached classifications for demo
└── scripts/                      # Utility scripts (precache, etc.)
```

## Testing

```bash
python -m pytest tests/ -v
```

84 tests across 5 test suites — ACB calculations, superficial loss detection, classifier parsing, ingestion/normalization, and full end-to-end pipeline tests — all with hand-calculated expected values.

## Design Decisions

1. **AI does NOT do math.** The LLM classifies transactions with reasoning. The ACB engine does arithmetic with deterministic Python. This is a critical safety boundary in financial software.

2. **Confidence routing.** Not all AI decisions are equal. The system knows what it doesn't know and routes accordingly: auto-pass, human review, or escalation.

3. **Explainable reasoning.** Every classification comes with chain-of-thought reasoning. The human can read WHY the AI thinks an airdrop should be treated as income vs. capital gain.

4. **CRA-specific rules.** ACB method (weighted average), superficial loss rule (30-day window), identical property pooling — built for Canadian tax law, not a generic tool.

5. **Model-agnostic.** Abstract LLM interface means no vendor lock-in. Critical for financial services where you need provider flexibility.

## What Would Break at Scale

Honest assessment of current limitations and what would need to change:

1. **Confidence calibration drift.** The system doesn't learn from human overrides. At scale, you'd track override rates by category and dynamically adjust confidence thresholds — if humans override 30% of "airdrop" classifications, the model's confidence for airdrops is miscalibrated.

2. **LLM rate limits.** Currently classifies one transaction at a time with 5-second intervals to stay within Groq's free tier. At scale: batch classification, request queuing, and provider failover.

3. **Price oracle dependency.** Exchange CSVs include CAD values, but on-chain data doesn't. The `src/pricing` module handles this via CryptoCompare historical lookups with in-memory caching, but a production system would need multiple fallback sources, a persistent price cache, and handling for delisted tokens.

4. **Multi-year ACB tracking.** ACB pools carry forward across tax years. The current implementation supports multi-year filtering and cumulative ACB tracking within a session, but a production system needs persistent storage and year-over-year pool continuity across sessions.

5. **Audit trail completeness.** Classification overrides are tracked but the full provenance chain (original AI classification → human override → reason → downstream ACB impact) needs to be exportable for CRA audit defense.
