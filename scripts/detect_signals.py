#!/usr/bin/env python3
"""
CLI script to detect Crease Signals (RLM opportunities).

Usage:
    python scripts/detect_signals.py
    python scripts/detect_signals.py --output signals.json
    python scripts/detect_signals.py --threshold 35 --min-movement 15

Environment Variables:
    POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_HOST, POSTGRES_PORT
"""

import argparse
import json
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

# Add project root to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.analysis.signal_mvp import SignalDetector, format_signal_report
from src.database.connection import get_db_session


def decimal_encoder(obj):
    """JSON encoder for Decimal types."""
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj)} is not JSON serializable")


def main():
    """Main detection pipeline."""
    parser = argparse.ArgumentParser(
        description="Detect Crease Signals (Reverse Line Movement opportunities)"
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

    print(f"[{datetime.now()}] Starting signal detection...")
    print(f"  Threshold: {args.threshold}% tickets")
    print(f"  Min movement: {args.min_movement} cents")
    print(f"  Lookback: {args.lookback} minutes")
    print()

    try:
        # Initialize detector
        detector = SignalDetector(
            ticket_threshold=Decimal(str(args.threshold)),
            line_movement_min=Decimal(str(args.min_movement)),
        )

        # Detect signals
        with get_db_session() as session:
            signals = detector.detect_signals(session, args.lookback)

        # Output results
        if args.json:
            # JSON output
            output = {
                "detected_at": datetime.now().isoformat(),
                "parameters": {
                    "threshold": args.threshold,
                    "min_movement": args.min_movement,
                    "lookback_minutes": args.lookback,
                },
                "signal_count": len(signals),
                "signals": [
                    {
                        "game_id": s.game_id,
                        "detected_at": s.detected_at.isoformat(),
                        "home_team": s.home_team,
                        "away_team": s.away_team,
                        "market_type": s.market_type,
                        "outcome_type": s.outcome_type,
                        "current_line": float(s.current_line),
                        "previous_line": float(s.previous_line),
                        "line_delta": float(s.line_delta),
                        "tickets_pct": float(s.tickets_pct) if s.tickets_pct else None,
                        "handle_pct": float(s.handle_pct) if s.handle_pct else None,
                        "confidence_score": float(s.confidence_score),
                    }
                    for s in signals
                ],
            }
            print(json.dumps(output, indent=2, default=decimal_encoder))
        else:
            # Formatted text output
            print(format_signal_report(signals))

        # Save to file if requested
        if args.output:
            output_data = {
                "detected_at": datetime.now().isoformat(),
                "parameters": {
                    "threshold": args.threshold,
                    "min_movement": args.min_movement,
                    "lookback_minutes": args.lookback,
                },
                "signal_count": len(signals),
                "signals": [
                    {
                        "game_id": s.game_id,
                        "detected_at": s.detected_at.isoformat(),
                        "home_team": s.home_team,
                        "away_team": s.away_team,
                        "market_type": s.market_type,
                        "outcome_type": s.outcome_type,
                        "current_line": float(s.current_line),
                        "previous_line": float(s.previous_line),
                        "line_delta": float(s.line_delta),
                        "tickets_pct": float(s.tickets_pct) if s.tickets_pct else None,
                        "handle_pct": float(s.handle_pct) if s.handle_pct else None,
                        "confidence_score": float(s.confidence_score),
                    }
                    for s in signals
                ],
            }
            with open(args.output, "w") as f:
                json.dump(output_data, f, indent=2, default=decimal_encoder)
            print(f"\nResults saved to: {args.output}")

        print(f"\n[{datetime.now()}] Detection complete!")
        return 0 if signals else 0  # Success even if no signals

    except Exception as e:
        print(f"ERROR: {e}")
        import traceback

        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
