"""Live smoke for Keenable market-discovery search (PR review evidence).

Validates that PatientKeenableTool talks to the documented endpoints and maps
``results[].url`` / ``results[].snippet`` into the organic shape ``market_records``
already consumes:

  https://docs.keenable.ai/api-reference/search
    keyed:    POST /v1/search        (header X-API-Key)
    keyless:  POST /v1/search/public (header X-Keenable-Title, opt-in KEENABLE_KEYLESS=1)

Not run in CI (uses the network). Run from ProspectAI/:

    KEENABLE_API_KEY=... .venv/bin/python scripts/smoke_keenable_search.py
    KEENABLE_KEYLESS=1 .venv/bin/python scripts/smoke_keenable_search.py

With SERPER_API_KEY also set, pass ``--compare-serper`` to run the same query
through Serper and print ticker mention counts from both snippet lists (grounding
depends on snippet text, so this is the quickest apples-to-apples check).
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from utils.market_records import symbol_mention_counts
from utils.patient_keenable_tool import PatientKeenableTool
from utils.sector_universe import FALLBACK_PICKS


def _load_env() -> None:
    env_path = _ROOT / ".env"
    if env_path.exists():
        load_dotenv(env_path)


def _snippet_texts(organic_payload: dict) -> list[str]:
    texts = []
    for row in organic_payload.get("organic") or []:
        if not isinstance(row, dict):
            continue
        parts = [row.get("title") or "", row.get("snippet") or ""]
        texts.append(" ".join(p for p in parts if p))
    return texts


def _mention_table(tickers: list[str], snippets: list[str]) -> dict[str, int]:
    return symbol_mention_counts(tickers, snippets)


def _run_keenable(query: str) -> dict:
    tool = PatientKeenableTool()
    payload = tool._run(query)
    organic = payload.get("organic") or []
    if not organic:
        raise SystemExit("Keenable returned no organic results")
    for index, row in enumerate(organic, 1):
        if not (row.get("link") or "").strip():
            raise SystemExit(f"result {index} missing link")
        if row.get("snippet") is None:
            raise SystemExit(f"result {index} missing snippet key")
    return payload


def _run_serper(query: str) -> dict:
    from utils.patient_serper_tool import PatientSerperDevTool

    if not os.getenv("SERPER_API_KEY", "").strip():
        raise SystemExit("--compare-serper needs SERPER_API_KEY")
    return PatientSerperDevTool()._run(query)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sector",
        default="Financials",
        help="Sector name used to pick sample tickers for mention counts (default: Financials)",
    )
    parser.add_argument(
        "--compare-serper",
        action="store_true",
        help="Also query Serper with the same text and print mention_count comparison",
    )
    args = parser.parse_args()
    _load_env()

    from utils.sector_universe import canonical_sector

    canonical = canonical_sector(args.sector)
    tickers = list(FALLBACK_PICKS.get(canonical, FALLBACK_PICKS.get("Finance", []))[:5])
    query = "bank and financial services stocks investors discussing 2026-01-01"

    keyed = bool(os.getenv("KEENABLE_API_KEY", "").strip())
    keyless = os.getenv("KEENABLE_KEYLESS", "").strip().lower() in {"1", "true", "yes", "on"}
    if not keyed and not keyless:
        raise SystemExit("Set KEENABLE_API_KEY or KEENABLE_KEYLESS=1")

    mode = "keyed /v1/search" if keyed else "keyless /v1/search/public"
    print(f"Keenable ({mode})")
    keenable_payload = _run_keenable(query)
    k_snippets = _snippet_texts(keenable_payload)
    k_counts = _mention_table(tickers, k_snippets)
    print(f"  organic results: {len(keenable_payload['organic'])}")
    print(f"  sample mention counts ({', '.join(tickers)}): {k_counts}")

    if args.compare_serper:
        print("Serper (same query)")
        serper_payload = _run_serper(query)
        s_snippets = _snippet_texts(serper_payload)
        s_counts = _mention_table(tickers, s_snippets)
        print(f"  organic results: {len(serper_payload.get('organic') or [])}")
        print(f"  sample mention counts ({', '.join(tickers)}): {s_counts}")
        print("  diff (Keenable minus Serper):")
        for t in tickers:
            print(f"    {t}: {k_counts.get(t, 0) - s_counts.get(t, 0)}")

    print("PASS")


if __name__ == "__main__":
    main()