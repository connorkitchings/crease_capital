"""Validation report generation for data quality tracking."""

import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from src.ingestion.odds_api import LineSnapshotData
from src.ingestion.validators import validate_line_snapshot


def generate_validation_report(
    snapshots: List[LineSnapshotData], output_dir: str = "logs"
) -> Optional[Path]:
    """
    Generate a validation report for a batch of snapshots.

    Args:
        snapshots: List of snapshots to validate
        output_dir: Directory to save the report

    Returns:
        Path to the generated report file, or None if no failures
    """
    failures = []

    for snapshot in snapshots:
        result = validate_line_snapshot(snapshot)
        if not result:
            failures.append(
                {
                    "game_id": snapshot.game_id,
                    "home_team": snapshot.home_team,
                    "away_team": snapshot.away_team,
                    "market_type": snapshot.market_type,
                    "current_line": str(snapshot.current_line),
                    "timestamp": snapshot.timestamp.isoformat(),
                    "errors": result.errors,
                }
            )

    if not failures:
        return None

    # Generate report filename
    timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    report_path = Path(output_dir) / f"validation_failures_{timestamp_str}.json"

    # Ensure output directory exists
    report_path.parent.mkdir(parents=True, exist_ok=True)

    # Write report
    report_data = {
        "generated_at": datetime.now().isoformat(),
        "total_snapshots": len(snapshots),
        "failed_snapshots": len(failures),
        "failure_rate": len(failures) / len(snapshots) * 100,
        "failures": failures,
    }

    with open(report_path, "w") as f:
        json.dump(report_data, f, indent=2)

    return report_path
