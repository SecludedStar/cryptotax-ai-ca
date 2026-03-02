"""
Pre-cache demo classifications for instant demo loading.

Runs the rules-based classifier on all sample CSVs and saves
the results to cache/demo_classifications.json.

Usage:
    python -m scripts.precache_demo
"""

import os
import sys
import json
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.ingestion.csv_parser import parse_csv
from src.ingestion.normalizer import normalize_transactions
from src.classifier.mock import MockClassifier, classify_by_rules
from src.classifier.router import route_by_confidence


DATA_DIR = project_root / "data" / "sample_transactions"
CACHE_DIR = project_root / "cache"
CACHE_FILE = CACHE_DIR / "demo_classifications.json"


def precache_csv(file_path: Path, source: str) -> list:
    """Parse, normalize, classify, and return classified transactions."""
    print(f"  Processing {file_path.name} ({source})...")
    raw = parse_csv(file_path.read_bytes(), source=source)
    normalized = normalize_transactions(raw)
    print(f"    Parsed {len(raw)} rows -> {len(normalized)} normalized")

    classifier = MockClassifier()
    results = classifier.classify_batch(normalized)
    classified = [
        route_by_confidence(txn, result)
        for txn, result in zip(normalized, results)
    ]

    # Stats
    auto = sum(1 for ct in classified if ct.review_status.value == "auto_classified")
    review = sum(1 for ct in classified if ct.review_status.value == "pending_review")
    print(f"    Classified: {auto} auto, {review} flagged for review")

    return classified


def main():
    print("=" * 60)
    print("CryptoTax AI — Pre-caching Demo Classifications")
    print("=" * 60)

    all_classified = []

    # Process Wealthsimple test CSV
    ws_test = DATA_DIR / "wealthsimple_test.csv"
    if ws_test.exists():
        all_classified.extend(precache_csv(ws_test, "wealthsimple"))

    # Process full Wealthsimple CSV
    ws_full = DATA_DIR / "wealthsimple.csv"
    if ws_full.exists():
        all_classified.extend(precache_csv(ws_full, "wealthsimple"))

    # Process mixed DeFi CSV
    defi = DATA_DIR / "mixed_defi.csv"
    if defi.exists():
        all_classified.extend(precache_csv(defi, "generic"))

    # Save cache
    CACHE_DIR.mkdir(exist_ok=True)
    cache = {}
    for ct in all_classified:
        cache[ct.transaction.id] = ct.classification.model_dump(mode="json")

    with open(CACHE_FILE, "w") as f:
        json.dump(cache, f, indent=2, default=str)

    print(f"\n{'=' * 60}")
    print(f"Cached {len(cache)} classifications -> {CACHE_FILE}")
    print(f"Cache file size: {CACHE_FILE.stat().st_size / 1024:.1f} KB")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
