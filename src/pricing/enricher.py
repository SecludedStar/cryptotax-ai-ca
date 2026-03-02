"""Enrich normalized transactions with historical CAD prices.

For transactions missing cost_cad (typically on-chain data from
Etherscan), look up the historical price via CryptoCompare and compute
cost_cad = price_per_unit × amount.
"""

import logging
from decimal import Decimal

from ..models import NormalizedTransaction
from .cryptocompare import lookup_cad_price

logger = logging.getLogger(__name__)


def enrich_with_prices(
    transactions: list[NormalizedTransaction],
    progress_callback=None,
) -> dict[str, int]:
    """Fill missing cost_cad on *transactions* using historical prices.

    Modifies transactions **in-place**.

    Parameters
    ----------
    transactions:
        List of normalized transactions.  Only those with
        ``cost_cad is None`` are enriched.
    progress_callback:
        Optional callable(current, total) for UI progress updates.

    Returns
    -------
    dict with keys:
        enriched  – number of transactions that got a price
        skipped   – number with no price available (unknown token, API fail)
        already   – number that already had cost_cad
    """
    stats = {"enriched": 0, "skipped": 0, "already": 0}

    # Collect transactions that need prices
    needs_price = [
        txn for txn in transactions if txn.cost_cad is None
    ]
    stats["already"] = len(transactions) - len(needs_price)

    if not needs_price:
        return stats

    # Build unique (symbol, date) pairs to minimize API calls
    price_cache: dict[tuple[str, str], Decimal | None] = {}

    total = len(needs_price)
    for i, txn in enumerate(needs_price):
        if progress_callback:
            progress_callback(i, total)

        sym = txn.asset.upper()
        dt = txn.timestamp.date()
        cache_key = (sym, dt.isoformat())

        if cache_key not in price_cache:
            price_cache[cache_key] = lookup_cad_price(sym, dt)

        unit_price = price_cache[cache_key]

        if unit_price is not None and unit_price > 0:
            txn.cost_cad = (unit_price * txn.amount).quantize(Decimal("0.01"))
            stats["enriched"] += 1
            logger.debug(
                "Priced %s: %s %s @ $%s CAD = $%s",
                txn.id, txn.amount, sym, unit_price, txn.cost_cad,
            )
        else:
            stats["skipped"] += 1

    if progress_callback:
        progress_callback(total, total)

    logger.info(
        "Price enrichment: %d enriched, %d skipped, %d already had prices",
        stats["enriched"], stats["skipped"], stats["already"],
    )
    return stats
