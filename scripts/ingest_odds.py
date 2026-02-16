#!/usr/bin/env python3
"""
CLI script to ingest NHL odds data from The Odds API.

Usage:
    python scripts/ingest_odds.py

Environment Variables:
    ODDS_API_KEY: API key for The Odds API
    POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_HOST, POSTGRES_PORT

Exit Codes:
    0: Success
    1: Validation failure (strict mode)
    2: API error
    3: Database error
"""

import sys
from datetime import datetime
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy.exc import SQLAlchemyError

from src.database.connection import get_db_session
from src.database.models import LineSnapshot
from src.ingestion.odds_api import OddsAPIError, fetch_and_normalize
from src.ingestion.validators import ValidationError, validate_snapshots


def main() -> int:
    """
    Main ingestion pipeline.

    Returns:
        Exit code (0 for success, non-zero for failure)
    """
    print(f"[{datetime.now()}] Starting NHL odds ingestion...")

    try:
        # Step 1: Fetch data from API
        print("[1/3] Fetching odds from The Odds API...")
        snapshots = fetch_and_normalize()

        if not snapshots:
            print("Warning: No odds data received from API")
            return 0

        print(f"  -> Retrieved {len(snapshots)} line snapshots")

        # Step 2: Validate data (strict mode - halt on failure)
        print("[2/3] Validating snapshots...")
        try:
            validate_snapshots(snapshots)
            print(f"  -> All {len(snapshots)} snapshots passed validation")
        except ValidationError as e:
            print(f"ERROR: Validation failed: {e}")
            print("Ingestion halted - no data persisted (strict mode)")
            return 1

        # Step 3: Persist to database
        print("[3/3] Persisting to database...")
        persisted_count = 0

        with get_db_session() as session:
            for snapshot in snapshots:
                # Convert Pydantic model to SQLAlchemy model
                db_snapshot = LineSnapshot(
                    game_id=snapshot.game_id,
                    game_date=snapshot.game_date,
                    home_team=snapshot.home_team,
                    away_team=snapshot.away_team,
                    market_type=snapshot.market_type,
                    outcome_type=snapshot.outcome_type,
                    current_line=snapshot.current_line,
                    open_line=snapshot.open_line,
                    tickets_pct=snapshot.tickets_pct,
                    handle_pct=snapshot.handle_pct,
                    source=snapshot.source,
                    timestamp=snapshot.timestamp,
                    validation_status="passed",
                )
                session.add(db_snapshot)
                persisted_count += 1

            # Commit happens automatically via context manager

        print(f"  -> Successfully persisted {persisted_count} snapshots")
        print(f"[{datetime.now()}] Ingestion complete!")
        return 0

    except OddsAPIError as e:
        print(f"ERROR: API request failed: {e}")
        return 2
    except SQLAlchemyError as e:
        print(f"ERROR: Database operation failed: {e}")
        return 3
    except Exception as e:
        print(f"ERROR: Unexpected error: {e}")
        import traceback

        traceback.print_exc()
        return 4


if __name__ == "__main__":
    sys.exit(main())
