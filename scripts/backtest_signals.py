#!/usr/bin/env python3
"""
CLI script to run backtesting on Crease Signals.

Usage:
    python scripts/backtest_signals.py
    python scripts/backtest_signals.py --output backtest_results.json
    python scripts/backtest_signals.py --days 7

Environment Variables:
    POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_HOST, POSTGRES_PORT
"""

import argparse
import json
import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.analysis.backtest import SignalBacktester, format_backtest_report
from src.database.connection import get_db_session


def decimal_encoder(obj):
    """JSON encoder for Decimal types."""
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


def main():
    """Main backtesting pipeline."""
    parser = argparse.ArgumentParser(
        description="Backtest Crease Signal performance on historical data"
    )
    parser.add_argument(
        "--days", type=int, default=7, help="Number of days to backtest (default: 7)"
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=40.0,
        help="Maximum ticket percentage for signal (default: 40)",
    )
    parser.add_argument(
        "--min-movement",
        type=float,
        default=10.0,
        help="Minimum line movement in cents (default: 10)",
    )
    parser.add_argument(
        "--lookback",
        type=int,
        default=30,
        help="Minutes to look back for line comparison (default: 30)",
    )
    parser.add_argument(
        "--output", type=str, help="Output file path for JSON results (optional)"
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output as JSON to stdout instead of formatted text",
    )

    args = parser.parse_args()

    print(f"[{datetime.now()}] Starting backtest...")
    print(f"  Period: Last {args.days} days")
    print(f"  Ticket Threshold: {args.threshold}%")
    print(f"  Min Movement: {args.min_movement} cents")
    print(f"  Lookback: {args.lookback} minutes")
    print()

    try:
        # Calculate date range
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(days=args.days)

        # Initialize backtester
        backtester = SignalBacktester(
            ticket_threshold=Decimal(str(args.threshold)),
            line_movement_min=Decimal(str(args.min_movement)),
            lookback_minutes=args.lookback,
        )

        # Run backtest
        with get_db_session() as session:
            result = backtester.run_backtest(session, start_date, end_date)

        # Output results
        if args.json:
            print(json.dumps(result.to_dict(), indent=2, default=decimal_encoder))
        else:
            print(format_backtest_report(result))

        # Save to file if requested
        if args.output:
            with open(args.output, "w") as f:
                json.dump(result.to_dict(), f, indent=2, default=decimal_encoder)
            print(f"\nResults saved to: {args.output}")

        print(f"\n[{datetime.now()}] Backtest complete!")
        return 0

    except Exception as e:
        print(f"ERROR: {e}")
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
