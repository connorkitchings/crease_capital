#!/usr/bin/env python3
"""
CLI script to ingest NHL betting splits from Covers.

Usage:
    python scripts/ingest_splits.py
    python scripts/ingest_splits.py --dry-run
    python scripts/ingest_splits.py --max-games 5
    python scripts/ingest_splits.py --date 2026-02-16

Environment Variables:
    POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_HOST, POSTGRES_PORT
"""

import argparse
import sys
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import List, Optional

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database.connection import get_db_session
from src.database.models import LineSnapshot
from src.ingestion.covers_scraper import CoversGameSplit, CoversScraper


def _pct_str(value: Decimal) -> str:
    return f"{value:.1f}%"


def _is_valid_pct(value: Decimal) -> bool:
    return Decimal("0") <= value <= Decimal("100")


def _latest_snapshot_for_side(
    session,
    split: CoversGameSplit,
    outcome_type: str,
    target_date: Optional[datetime] = None,
) -> Optional[LineSnapshot]:
    query = session.query(LineSnapshot).filter(
        LineSnapshot.market_type == "moneyline",
        LineSnapshot.outcome_type == outcome_type,
        LineSnapshot.home_team == split.home_team,
        LineSnapshot.away_team == split.away_team,
    )

    if target_date:
        start = datetime.combine(target_date.date(), time.min)
        end = start + timedelta(days=1)
        query = query.filter(
            LineSnapshot.game_date >= start, LineSnapshot.game_date < end
        )

    if split.game_date:
        start = datetime.combine(split.game_date.date(), time.min)
        end = start + timedelta(days=1)
        query = query.filter(
            LineSnapshot.game_date >= start, LineSnapshot.game_date < end
        )

    return query.order_by(LineSnapshot.timestamp.desc()).first()


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Ingest NHL ticket/handle splits from Covers and enrich line snapshots"
        )
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview parsed splits without updating database",
    )
    parser.add_argument(
        "--max-games",
        type=int,
        help="Limit number of parsed games processed (useful for smoke tests)",
    )
    parser.add_argument(
        "--date",
        type=str,
        help="Restrict matching to this game date (YYYY-MM-DD)",
    )
    args = parser.parse_args()

    target_date = None
    if args.date:
        target_date = datetime.strptime(args.date, "%Y-%m-%d")

    print(f"[{datetime.now()}] Starting Covers splits ingestion...")
    print(f"  Dry run: {args.dry_run}")
    if args.max_games:
        print(f"  Max games: {args.max_games}")
    if target_date:
        print(f"  Target date: {target_date.date()}")
    print()

    scraper = CoversScraper()
    splits = scraper.get_game_splits(date=target_date)
    if args.max_games:
        splits = splits[: args.max_games]

    if not splits:
        print("No split records parsed from Covers.")
        return 0 if args.dry_run else 1

    print(f"Parsed {len(splits)} game split records:")
    for split in splits:
        print(
            "  "
            f"{split.away_team} @ {split.home_team} | "
            f"Home(tkt={_pct_str(split.home_tickets_pct)}, "
            f"hdl={_pct_str(split.home_handle_pct)}) | "
            f"Away(tkt={_pct_str(split.away_tickets_pct)}, "
            f"hdl={_pct_str(split.away_handle_pct)})"
        )
    print()

    for split in splits:
        values = (
            split.home_tickets_pct,
            split.home_handle_pct,
            split.away_tickets_pct,
            split.away_handle_pct,
        )
        if any(not _is_valid_pct(value) for value in values):
            print(
                "ERROR: Invalid percentage values for "
                f"{split.away_team} @ {split.home_team}"
            )
            return 1

    if args.dry_run:
        print("[DRY RUN] No database updates applied.")
        return 0

    updated_rows = 0
    matched_games = 0
    unmatched_games: List[str] = []

    with get_db_session() as session:
        for split in splits:
            home_row = _latest_snapshot_for_side(
                session=session,
                split=split,
                outcome_type="home",
                target_date=target_date,
            )
            away_row = _latest_snapshot_for_side(
                session=session,
                split=split,
                outcome_type="away",
                target_date=target_date,
            )

            if not home_row and not away_row:
                unmatched_games.append(f"{split.away_team} @ {split.home_team}")
                continue

            if home_row:
                home_row.tickets_pct = split.home_tickets_pct
                home_row.handle_pct = split.home_handle_pct
                home_row.validation_status = "passed"
                updated_rows += 1

            if away_row:
                away_row.tickets_pct = split.away_tickets_pct
                away_row.handle_pct = split.away_handle_pct
                away_row.validation_status = "passed"
                updated_rows += 1

            matched_games += 1

    print(f"Matched games: {matched_games}/{len(splits)}")
    print(f"Updated snapshot rows: {updated_rows}")
    if unmatched_games:
        print("Unmatched games:")
        for game in unmatched_games:
            print(f"  - {game}")

    # Strict mode: fail if no snapshot rows were enriched.
    if updated_rows == 0:
        print("ERROR: No matching line snapshots were enriched with split data.")
        return 2

    print(f"\n[{datetime.now()}] Covers splits ingestion complete.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
