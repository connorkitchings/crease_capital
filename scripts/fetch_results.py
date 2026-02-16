#!/usr/bin/env python3
"""
CLI script to fetch NHL game results.

Usage:
    python scripts/fetch_results.py
    python scripts/fetch_results.py --days 7
    python scripts/fetch_results.py --start-date 2026-02-10 --end-date 2026-02-16
    python scripts/fetch_results.py --dry-run  # Preview without saving

Environment Variables:
    POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_HOST, POSTGRES_PORT
"""

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.dialects.postgresql import insert

from src.database.connection import get_db_session
from src.database.models import GameResult
from src.ingestion.nhl_api import NHLAPIClient


def main():
    """Main fetch pipeline."""
    parser = argparse.ArgumentParser(
        description="Fetch NHL game results from official API"
    )
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Number of days to fetch (default: 7, ending today)",
    )
    parser.add_argument("--start-date", type=str, help="Start date (YYYY-MM-DD format)")
    parser.add_argument(
        "--end-date", type=str, help="End date (YYYY-MM-DD format, default: today)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview results without saving to database",
    )
    parser.add_argument(
        "--finished-only", action="store_true", help="Only store finished games"
    )

    args = parser.parse_args()

    print(f"[{datetime.now()}] Starting game results fetch...")

    # Parse dates
    if args.end_date:
        end_date = datetime.strptime(args.end_date, "%Y-%m-%d")
    else:
        end_date = datetime.now()

    if args.start_date:
        start_date = datetime.strptime(args.start_date, "%Y-%m-%d")
    else:
        start_date = end_date - timedelta(days=args.days)

    print(f"  Date range: {start_date.date()} to {end_date.date()}")
    print(f"  Dry run: {args.dry_run}")
    print()

    try:
        # Fetch results from NHL API
        client = NHLAPIClient()
        results = client.get_game_results(start_date, end_date)

        if not results:
            print("No games found in date range.")
            return 0

        print(f"Fetched {len(results)} games:")
        print()

        # Display results
        finished_count = 0
        for result in results:
            status_icon = "✓" if result.status == "finished" else "○"
            print(
                f"  {status_icon} {result.away_team} {result.away_score} @ "
                f"{result.home_team} {result.home_score} "
                f"({result.status})"
            )
            if result.status == "finished":
                finished_count += 1

        print()
        print(f"  Finished games: {finished_count}/{len(results)}")
        print()

        if args.dry_run:
            print("[DRY RUN] Results not saved to database.")
            return 0

        # Save to database
        print("Saving to database...")

        with get_db_session() as session:
            saved_count = 0
            skipped_count = 0

            for result in results:
                # Skip non-finished games if requested
                if args.finished_only and result.status != "finished":
                    skipped_count += 1
                    continue

                # Use upsert to avoid duplicates
                stmt = (
                    insert(GameResult)
                    .values(
                        game_id=result.game_id,
                        game_date=result.game_date,
                        home_team=result.home_team,
                        away_team=result.away_team,
                        home_score=result.home_score,
                        away_score=result.away_score,
                        winner=result.winner,
                        status=result.status,
                        source="nhl_api",
                        fetched_at=datetime.utcnow(),
                        created_at=datetime.utcnow(),
                    )
                    .on_conflict_do_update(
                        index_elements=["game_id"],
                        set_={
                            "home_score": result.home_score,
                            "away_score": result.away_score,
                            "winner": result.winner,
                            "status": result.status,
                            "fetched_at": datetime.utcnow(),
                        },
                    )
                )

                session.execute(stmt)
                saved_count += 1

            print(f"  Saved/updated: {saved_count} games")
            if skipped_count:
                print(f"  Skipped: {skipped_count} games (not finished)")

        print()
        print(f"[{datetime.now()}] Fetch complete!")
        return 0

    except Exception as e:
        print(f"ERROR: {e}")
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
