"""Historical CAD price lookup via CryptoCompare — free, no API key required.

Uses the CryptoCompare /data/v2/histoday endpoint to fetch the daily
closing CAD price of a crypto asset on a specific date.  Results are
cached in-memory to avoid redundant HTTP calls.
"""

import time
import logging
from datetime import date, datetime, timezone
from decimal import Decimal
from functools import lru_cache

import requests

logger = logging.getLogger(__name__)

# Symbols that CryptoCompare recognises directly.
# CryptoCompare uses ticker symbols (ETH, BTC, etc.) so no mapping
# is needed for major assets.  We maintain an explicit set of known
# "good" symbols so we can skip obvious spam tokens quickly.
KNOWN_SYMBOLS: set[str] = {
    "ETH", "BTC", "USDT", "USDC", "DAI", "SOL", "ONDO", "LINK",
    "UNI", "AAVE", "MATIC", "WETH", "WBTC", "SHIB", "DOGE", "ADA",
    "DOT", "AVAX", "ARB", "OP", "CRV", "COMP", "MKR", "SNX", "LDO",
    "RPL", "SUSHI", "1INCH", "ENS", "GRT", "FIL", "ATOM", "XRP",
    "LTC", "NEAR", "APE", "SAND", "MANA", "AXS", "IMX", "XLM",
    "ALGO", "FTM", "PEPE", "CULT", "BONE", "TEL", "NOODLE", "ROBO",
    "POL",
}

# Stablecoins pegged to ~1 USD — use a fixed conversion instead of
# burning an API call.
_STABLECOINS = {"USDT", "USDC", "DAI", "BUSD", "TUSD", "GUSD", "USDP", "FRAX"}

# CryptoCompare free tier — no key required, 100k calls/month.
_BASE_URL = "https://min-api.cryptocompare.com/data/v2/histoday"
_RATE_LIMIT_DELAY = 0.3  # seconds between calls
_TIMEOUT = 15

# Approximate fixed USD→CAD rate (used for stablecoins only).
# Production: replace with a live USD/CAD rate from a forex API.
_USD_CAD_RATE = Decimal("1.38")


class PriceLookupError(Exception):
    """Non-fatal error during price lookup."""


@lru_cache(maxsize=2048)
def _fetch_price(symbol: str, unix_ts: int) -> Decimal | None:
    """Fetch the daily closing CAD price of *symbol* near *unix_ts*.

    Returns None on any failure (network, missing data, rate-limit).
    """
    params = {
        "fsym": symbol,
        "tsym": "CAD",
        "limit": 1,
        "toTs": unix_ts,
    }

    try:
        time.sleep(_RATE_LIMIT_DELAY)
        resp = requests.get(_BASE_URL, params=params, timeout=_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()

        if data.get("Response") != "Success":
            logger.debug("CryptoCompare error for %s: %s", symbol, data.get("Message", ""))
            return None

        entries = data.get("Data", {}).get("Data", [])
        if not entries:
            return None

        # Last entry is closest to the target date
        close_price = entries[-1].get("close", 0)
        if close_price and close_price > 0:
            return Decimal(str(close_price))

        return None

    except (requests.RequestException, ValueError, KeyError) as exc:
        logger.warning("Price lookup failed for %s: %s", symbol, exc)
        return None


def lookup_cad_price(symbol: str, dt: date) -> Decimal | None:
    """Look up the historical CAD price of *symbol* on *dt*.

    Returns the CAD price per unit, or None if the symbol is unknown
    or the lookup fails.  Stablecoins return a fixed approximate rate.
    """
    sym = symbol.upper()

    # Fast path: stablecoins ≈ $1 USD
    if sym in _STABLECOINS:
        return _USD_CAD_RATE

    # Skip obvious spam tokens (long names, URLs, etc.)
    if len(sym) > 10 or " " in sym or "/" in sym or "." in sym:
        return None

    # Skip unknown symbols to avoid wasting API calls
    if sym not in KNOWN_SYMBOLS:
        return None

    # Convert date to unix timestamp (end of day UTC)
    unix_ts = int(datetime(dt.year, dt.month, dt.day, 23, 59, 59, tzinfo=timezone.utc).timestamp())
    return _fetch_price(sym, unix_ts)
