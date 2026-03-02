# CryptoTax AI — 500-Word Explanation

## What can the human now do that they couldn't do before?

A Canadian crypto investor with 100+ transactions across Wealthsimple, Coinbase, and Ethereum wallets can now get a CRA-ready tax summary in minutes instead of hours. The system ingests raw transaction data from multiple sources, classifies each transaction using AI with chain-of-thought reasoning, and produces Schedule 3 capital gains reports with proper Adjusted Cost Base calculations.

The human only needs to review the roughly 10-15% of transactions where the AI is genuinely uncertain. For everything else — standard buys, sells, staking rewards, transfers — the system auto-classifies with high confidence and routes them straight through. The human's time is focused where it matters: ambiguous DeFi transactions, unusual airdrops, and edge cases where one wrong classification cascades through every downstream tax number.

## What is the AI responsible for?

The AI classifies each transaction into one of 16 CRA-relevant categories (buy, sell, swap, staking reward, airdrop, transfer, etc.) with structured reasoning. For every classification, the AI provides:

- A confidence score (0.0 to 1.0) calibrated against explicit guidelines
- Chain-of-thought reasoning explaining WHY it chose that classification
- CRA tax treatment mapping (capital gain, income, non-taxable, deemed disposition)
- Whether the transaction generates an acquisition, disposition, or neither

The confidence score drives routing: transactions above 90% confidence are auto-classified, 60-90% go to human review with the AI's reasoning visible, and below 60% are escalated for manual classification. The AI also performs known-wallet detection to deterministically identify self-transfers without wasting an API call.

## Where must the AI stop and why?

The AI never does tax math. This is the core architectural boundary.

ACB calculations, superficial loss detection, and capital gains computation are handled by a deterministic Python engine with 50 hand-verified unit tests. The reason is simple: an LLM that confidently returns $5,247.83 when the answer is $5,248.12 is worse than useless in tax software — it's a liability. Floating-point hallucinations in financial calculations are unacceptable.

The AI also cannot approve its own classifications. Every auto-classified transaction can be overridden by the human, and the system shows exactly how that override would change the tax outcome. The human makes the final call on every report before it becomes a CRA filing.

## What would break first at scale, and how would you fix it?

Confidence calibration drift. The system currently treats its confidence thresholds as static (90% auto-pass, 60% review), but it doesn't learn from human overrides. If humans consistently override 30% of "airdrop" classifications to "staking reward," the model's confidence for airdrops is systematically miscalibrated.

The fix is a feedback loop: track override rates by category over time, and dynamically adjust confidence thresholds. If a category's override rate exceeds a threshold (say 20%), automatically lower its auto-pass confidence requirement until the model's predictions align with human judgment. This creates a self-correcting system where the AI gets better at knowing what it doesn't know — which matters more in tax software than raw accuracy, because a confidently wrong classification that slips through unreviewed is far more dangerous than one that gets flagged.
