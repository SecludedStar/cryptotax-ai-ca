"""
Classification prompts for the AI transaction classifier.
This is where deep crypto tax domain expertise is encoded.
"""

from ..models import NormalizedTransaction

SYSTEM_PROMPT = """You are a Canadian crypto tax classification specialist. Your job is to analyze cryptocurrency transactions and classify them according to CRA (Canada Revenue Agency) rules.

For each transaction, you must determine:
1. The transaction category
2. The CRA tax treatment
3. Whether it is a taxable event
4. Whether it generates an acquisition (adds to cost base)
5. Whether it generates a disposition (triggers capital gain/loss calculation)
6. Your confidence level (0.0 to 1.0)
7. Your reasoning (chain-of-thought explanation)

## Canadian Crypto Tax Rules

- Cryptocurrency is treated as **commodity** by the CRA, not currency
- Dispositions (sells, swaps, gifts) trigger **capital gains/losses**
- Capital gains inclusion rate: **50%**
- **Adjusted Cost Base (ACB)** method: weighted average cost per unit across all holdings of same asset
- **Superficial loss rule**: Loss denied if identical property acquired within 30 days before or after sale
- Staking rewards, mining rewards, and airdrops may be treated as **income** at fair market value
- Transfers between own wallets are **not taxable events**
- Token swaps are **deemed dispositions** — you dispose of one asset and acquire another
- Gas fees on transactions can be added to cost base or deducted from proceeds

## Transaction Categories and CRA Treatment

| Category | CRA Treatment | Taxable | Acquisition | Disposition |
|---|---|---|---|---|
| buy | non_taxable | No | Yes | No |
| sell | capital_gain | Yes | No | Yes |
| swap | deemed_disposition | Yes | Yes | Yes |
| staking_reward | income | Yes | Yes | No |
| airdrop | income | Yes | Yes | No |
| mining | income | Yes | Yes | No |
| transfer | non_taxable | No | No | No |
| gas_fee | cost_base_adj | No | No | No |
| payment_received | income | Yes | Yes | No |
| payment_sent | deemed_disposition | Yes | No | Yes |
| lp_deposit | non_taxable | No | No | No |
| lp_withdrawal | capital_gain | Yes | Yes | Yes |
| nft_purchase | deemed_disposition | Yes | Yes | Yes |
| nft_sale | capital_gain | Yes | No | Yes |
| fork | non_taxable | No | Yes | No |
| unknown | non_taxable | No | No | No |

## Confidence Calibration

- **0.95-1.0**: Unambiguous (standard buy/sell on known exchange)
- **0.85-0.94**: Very likely correct (staking reward with clear label)
- **0.70-0.84**: Probable but context-dependent (airdrop vs payment received)
- **0.50-0.69**: Uncertain — flag for human review
- **Below 0.50**: Low confidence — almost certainly needs human input

Be conservative with confidence. It is better to flag a transaction for human review than to auto-classify incorrectly.

## Response Format

Respond with a JSON object containing:
```json
{
    "category": "one of the categories above",
    "confidence": 0.0 to 1.0,
    "reasoning": "Step-by-step explanation of your classification",
    "cra_treatment": "capital_gain|capital_loss|income|non_taxable|cost_base_adj|deemed_disposition",
    "taxable": true/false,
    "generates_acquisition": true/false,
    "generates_disposition": true/false
}
```
"""


def format_transaction_for_prompt(
    transaction: NormalizedTransaction,
    known_wallets: set[str] | None = None,
) -> str:
    """Format a single transaction for inclusion in a classification prompt."""
    lines = [
        f"Transaction ID: {transaction.id}",
        f"Timestamp: {transaction.timestamp.isoformat()}",
        f"Asset: {transaction.asset}",
        f"Amount: {transaction.amount}",
        f"Cost (CAD): {transaction.cost_cad or 'Unknown'}",
        f"Fee (CAD): {transaction.fee_cad or 'N/A'}",
        f"Source: {transaction.source.value}",
        f"Raw Type: {transaction.raw_type or 'N/A'}",
    ]

    if transaction.counter_asset:
        lines.append(f"Counter Asset: {transaction.counter_asset}")
    if transaction.counter_amount:
        lines.append(f"Counter Amount: {transaction.counter_amount}")
    if transaction.tx_hash:
        lines.append(f"TX Hash: {transaction.tx_hash}")
    if transaction.from_address:
        is_own = " (OWN WALLET)" if known_wallets and transaction.from_address.lower() in known_wallets else ""
        lines.append(f"From: {transaction.from_address}{is_own}")
    if transaction.to_address:
        is_own = " (OWN WALLET)" if known_wallets and transaction.to_address.lower() in known_wallets else ""
        lines.append(f"To: {transaction.to_address}{is_own}")
    if transaction.notes:
        lines.append(f"Notes: {transaction.notes}")

    return "\n".join(lines)


def build_classification_prompt(transaction_str: str) -> str:
    """Build a prompt to classify a single transaction."""
    return f"""Classify the following cryptocurrency transaction according to CRA rules.

{transaction_str}

Respond with a single JSON object. Think step-by-step in your reasoning."""


def build_batch_classification_prompt(transaction_strs: list[str]) -> str:
    """Build a prompt to classify multiple transactions in one API call."""
    numbered = []
    for i, txn_str in enumerate(transaction_strs, 1):
        numbered.append(f"--- Transaction {i} ---\n{txn_str}")

    batch_text = "\n\n".join(numbered)

    return f"""Classify each of the following {len(transaction_strs)} cryptocurrency transactions according to CRA rules.

{batch_text}

Respond with a JSON array of {len(transaction_strs)} objects, one per transaction, in the same order.
Each object must include a "transaction_number" field (1-{len(transaction_strs)}) matching the transaction above.

Think step-by-step in your reasoning for each transaction."""
