"""Data quality checks for the betting analytics pipeline.

Provides automated quality monitoring including:
- Data freshness checks (stale data detection)
- Schema drift detection
- Coverage thresholds
- Anomaly detection (sudden line movements)
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List

from sqlalchemy import func

from src.database.connection import get_db_session
from src.database.models import GameResult, LineSnapshot


class QualityStatus(Enum):
    """Quality check result status."""

    PASS = "pass"
    WARNING = "warning"
    FAIL = "fail"


@dataclass
class QualityCheckResult:
    """Result of a single quality check."""

    check_name: str
    status: QualityStatus
    message: str
    details: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.utcnow)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "check_name": self.check_name,
            "status": self.status.value,
            "message": self.message,
            "details": self.details,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass
class QualityReport:
    """Complete quality report with all checks."""

    run_at: datetime
    checks: List[QualityCheckResult]
    summary: Dict[str, int] = field(default_factory=dict)

    def __post_init__(self):
        if not self.summary:
            self.summary = {
                "pass": sum(1 for c in self.checks if c.status == QualityStatus.PASS),
                "warning": sum(
                    1 for c in self.checks if c.status == QualityStatus.WARNING
                ),
                "fail": sum(1 for c in self.checks if c.status == QualityStatus.FAIL),
                "total": len(self.checks),
            }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_at": self.run_at.isoformat(),
            "summary": self.summary,
            "checks": [c.to_dict() for c in self.checks],
        }

    @property
    def has_failures(self) -> bool:
        return any(c.status == QualityStatus.FAIL for c in self.checks)

    @property
    def has_warnings(self) -> bool:
        return any(c.status == QualityStatus.WARNING for c in self.checks)


class DataQualityChecker:
    """Orchestrates all data quality checks."""

    def __init__(
        self,
        max_age_minutes: int = 60,
        min_coverage_pct: float = 80.0,
        anomaly_threshold: Decimal = Decimal("50"),
    ):
        self.max_age_minutes = max_age_minutes
        self.min_coverage_pct = min_coverage_pct
        self.anomaly_threshold = anomaly_threshold

    def run_all_checks(self) -> QualityReport:
        """Run complete quality check suite."""
        checks = []

        # Data freshness
        checks.append(self.check_data_freshness())
        checks.append(self.check_splits_freshness())

        # Coverage checks
        checks.append(self.check_snapshot_coverage())
        checks.append(self.check_splits_coverage())
        checks.append(self.check_game_results_coverage())

        # Anomaly detection
        checks.append(self.check_line_movement_anomalies())

        # Schema/integrity checks
        checks.append(self.check_orphaned_snapshots())
        checks.append(self.check_duplicate_snapshots())

        return QualityReport(
            run_at=datetime.utcnow(),
            checks=checks,
        )

    def check_data_freshness(self) -> QualityCheckResult:
        """Check if recent line snapshots exist and are not stale."""
        with get_db_session() as session:
            # Get most recent snapshot timestamp
            result = session.query(
                func.max(LineSnapshot.timestamp).label("latest")
            ).first()

            if not result or not result.latest:
                return QualityCheckResult(
                    check_name="data_freshness",
                    status=QualityStatus.FAIL,
                    message="No line snapshots found in database",
                    details={"latest_snapshot": None},
                )

            latest = result.latest
            age = datetime.utcnow() - latest
            age_minutes = age.total_seconds() / 60

            if age_minutes > self.max_age_minutes:
                return QualityCheckResult(
                    check_name="data_freshness",
                    status=QualityStatus.FAIL,
                    message=f"Latest snapshot is {age_minutes:.1f} minutes old "
                    f"(max: {self.max_age_minutes})",
                    details={
                        "latest_snapshot": latest.isoformat(),
                        "age_minutes": round(age_minutes, 2),
                        "max_age_minutes": self.max_age_minutes,
                    },
                )

            return QualityCheckResult(
                check_name="data_freshness",
                status=QualityStatus.PASS,
                message=f"Latest snapshot is {age_minutes:.1f} minutes old",
                details={
                    "latest_snapshot": latest.isoformat(),
                    "age_minutes": round(age_minutes, 2),
                },
            )

    def check_splits_freshness(self) -> QualityCheckResult:
        """Check if splits data (tickets/handle %) is being updated."""
        with get_db_session() as session:
            # Count snapshots with splits data in last 24 hours
            yesterday = datetime.utcnow() - timedelta(hours=24)

            result = (
                session.query(
                    func.count(LineSnapshot.id).label("count"),
                    func.max(LineSnapshot.timestamp).label("latest"),
                )
                .filter(
                    LineSnapshot.tickets_pct.isnot(None),
                    LineSnapshot.timestamp >= yesterday,
                )
                .first()
            )

            count = result.count if result else 0
            latest = result.latest if result else None

            if count == 0:
                return QualityCheckResult(
                    check_name="splits_freshness",
                    status=QualityStatus.WARNING,
                    message="No splits data found in last 24 hours",
                    details={"snapshots_with_splits_24h": 0, "latest_split": None},
                )

            age_hours = None
            if latest:
                age = datetime.utcnow() - latest
                age_hours = age.total_seconds() / 3600

            return QualityCheckResult(
                check_name="splits_freshness",
                status=QualityStatus.PASS,
                message=f"{count} snapshots with splits data in last 24 hours",
                details={
                    "snapshots_with_splits_24h": count,
                    "latest_split": latest.isoformat() if latest else None,
                    "age_hours": round(age_hours, 2) if age_hours else None,
                },
            )

    def check_snapshot_coverage(self) -> QualityCheckResult:
        """Check coverage of line snapshots for upcoming games."""
        with get_db_session() as session:
            # Look for games in next 7 days
            now = datetime.utcnow()
            week_ahead = now + timedelta(days=7)

            # Get unique games with snapshots
            games_with_snapshots = (
                session.query(
                    LineSnapshot.game_id,
                    func.count(LineSnapshot.id).label("snapshot_count"),
                )
                .filter(
                    LineSnapshot.game_date >= now,
                    LineSnapshot.game_date <= week_ahead,
                )
                .group_by(LineSnapshot.game_id)
                .all()
            )

            # Count total unique games and games with snapshots
            total_games = (
                session.query(func.count(func.distinct(LineSnapshot.game_id)))
                .filter(
                    LineSnapshot.game_date >= now,
                    LineSnapshot.game_date <= week_ahead,
                )
                .scalar()
                or 0
            )

            games_with_coverage = len(games_with_snapshots)

            if total_games == 0:
                return QualityCheckResult(
                    check_name="snapshot_coverage",
                    status=QualityStatus.WARNING,
                    message="No upcoming games found in snapshot window",
                    details={
                        "window_days": 7,
                        "total_games": 0,
                        "games_with_coverage": 0,
                        "coverage_pct": 0,
                    },
                )

            coverage_pct = (games_with_coverage / total_games) * 100

            status = QualityStatus.PASS
            if coverage_pct < self.min_coverage_pct:
                status = QualityStatus.FAIL
            elif coverage_pct < 90:
                status = QualityStatus.WARNING

            return QualityCheckResult(
                check_name="snapshot_coverage",
                status=status,
                message=f"{games_with_coverage}/{total_games} games have snapshots "
                f"({coverage_pct:.1f}%)",
                details={
                    "window_days": 7,
                    "total_games": total_games,
                    "games_with_coverage": games_with_coverage,
                    "coverage_pct": round(coverage_pct, 2),
                    "min_required_pct": self.min_coverage_pct,
                },
            )

    def check_splits_coverage(self) -> QualityCheckResult:
        """Check coverage of splits data (tickets/handle %) for snapshots."""
        with get_db_session() as session:
            # Look at snapshots from last 24 hours
            yesterday = datetime.utcnow() - timedelta(hours=24)

            total = (
                session.query(func.count(LineSnapshot.id))
                .filter(LineSnapshot.timestamp >= yesterday)
                .scalar()
                or 0
            )

            with_splits = (
                session.query(func.count(LineSnapshot.id))
                .filter(
                    LineSnapshot.timestamp >= yesterday,
                    LineSnapshot.tickets_pct.isnot(None),
                )
                .scalar()
                or 0
            )

            if total == 0:
                return QualityCheckResult(
                    check_name="splits_coverage",
                    status=QualityStatus.WARNING,
                    message="No snapshots found in last 24 hours",
                    details={
                        "total_snapshots": 0,
                        "with_splits": 0,
                        "coverage_pct": 0,
                    },
                )

            coverage_pct = (with_splits / total) * 100

            status = QualityStatus.PASS
            if coverage_pct < self.min_coverage_pct:
                status = QualityStatus.WARNING

            return QualityCheckResult(
                check_name="splits_coverage",
                status=status,
                message=f"{with_splits}/{total} snapshots have splits data "
                f"({coverage_pct:.1f}%)",
                details={
                    "total_snapshots": total,
                    "with_splits": with_splits,
                    "coverage_pct": round(coverage_pct, 2),
                    "min_required_pct": self.min_coverage_pct,
                },
            )

    def check_game_results_coverage(self) -> QualityCheckResult:
        """Check coverage of game results for backtesting."""
        with get_db_session() as session:
            # Look at games from last 7 days
            week_ago = datetime.utcnow() - timedelta(days=7)

            # Count finished games with results
            games_with_results = (
                session.query(func.count(GameResult.id))
                .filter(
                    GameResult.game_date >= week_ago,
                    GameResult.status == "finished",
                )
                .scalar()
                or 0
            )

            # Count total games (from snapshots) in same period
            total_games = (
                session.query(func.count(func.distinct(LineSnapshot.game_id)))
                .filter(
                    LineSnapshot.game_date >= week_ago,
                )
                .scalar()
                or 0
            )

            if total_games == 0:
                return QualityCheckResult(
                    check_name="game_results_coverage",
                    status=QualityStatus.WARNING,
                    message="No games found in last 7 days",
                    details={
                        "total_games": 0,
                        "games_with_results": 0,
                        "coverage_pct": 0,
                    },
                )

            coverage_pct = (games_with_results / total_games) * 100

            return QualityCheckResult(
                check_name="game_results_coverage",
                status=QualityStatus.PASS,
                message=f"{games_with_results}/{total_games} games have results "
                f"({coverage_pct:.1f}%)",
                details={
                    "total_games": total_games,
                    "games_with_results": games_with_results,
                    "coverage_pct": round(coverage_pct, 2),
                },
            )

    def check_line_movement_anomalies(self) -> QualityCheckResult:
        """Detect anomalous line movements (sudden large shifts)."""
        with get_db_session() as session:
            # Look for line movements > threshold in last 24 hours
            yesterday = datetime.utcnow() - timedelta(hours=24)

            # This query finds snapshots where line changed significantly
            # from the previous snapshot of the same game/market/outcome
            anomalies = []

            # Get recent snapshots ordered by game/market/time
            recent_snapshots = (
                session.query(LineSnapshot)
                .filter(
                    LineSnapshot.timestamp >= yesterday,
                    LineSnapshot.market_type == "moneyline",
                )
                .order_by(
                    LineSnapshot.game_id,
                    LineSnapshot.outcome_type,
                    LineSnapshot.timestamp.desc(),
                )
                .all()
            )

            # Group by game/outcome and detect large movements
            from collections import defaultdict

            by_game_outcome = defaultdict(list)
            for snap in recent_snapshots:
                key = (snap.game_id, snap.outcome_type)
                by_game_outcome[key].append(snap)

            anomaly_count = 0
            for key, snapshots in by_game_outcome.items():
                if len(snapshots) < 2:
                    continue

                # Compare latest to previous
                latest = snapshots[0]
                previous = snapshots[1]

                line_delta = abs(latest.current_line - previous.current_line)
                if line_delta >= self.anomaly_threshold:
                    anomaly_count += 1
                    anomalies.append(
                        {
                            "game_id": latest.game_id,
                            "outcome_type": latest.outcome_type,
                            "previous_line": str(previous.current_line),
                            "current_line": str(latest.current_line),
                            "delta": str(line_delta),
                            "timestamp": latest.timestamp.isoformat(),
                        }
                    )

            if anomaly_count > 0:
                return QualityCheckResult(
                    check_name="line_movement_anomalies",
                    status=QualityStatus.WARNING,
                    message=f"Detected {anomaly_count} anomalous line movements "
                    f"(>{self.anomaly_threshold} points)",
                    details={
                        "anomaly_count": anomaly_count,
                        "threshold": str(self.anomaly_threshold),
                        "anomalies": anomalies[:10],  # Limit details
                    },
                )

            return QualityCheckResult(
                check_name="line_movement_anomalies",
                status=QualityStatus.PASS,
                message="No anomalous line movements detected",
                details={
                    "anomaly_count": 0,
                    "threshold": str(self.anomaly_threshold),
                },
            )

    def check_orphaned_snapshots(self) -> QualityCheckResult:
        """Check for snapshots without corresponding game results (for past games)."""
        with get_db_session() as session:
            # Find snapshots for games that should have finished
            two_days_ago = datetime.utcnow() - timedelta(days=2)

            # Get game_ids with snapshots but no results
            from sqlalchemy import exists

            orphaned = (
                session.query(func.count(func.distinct(LineSnapshot.game_id)))
                .filter(
                    LineSnapshot.game_date < two_days_ago,
                    ~exists().where(GameResult.game_id == LineSnapshot.game_id),
                )
                .scalar()
                or 0
            )

            if orphaned > 0:
                return QualityCheckResult(
                    check_name="orphaned_snapshots",
                    status=QualityStatus.WARNING,
                    message=f"{orphaned} games have snapshots but no results",
                    details={"orphaned_games": orphaned},
                )

            return QualityCheckResult(
                check_name="orphaned_snapshots",
                status=QualityStatus.PASS,
                message="No orphaned snapshots detected",
                details={"orphaned_games": 0},
            )

    def check_duplicate_snapshots(self) -> QualityCheckResult:
        """Check for duplicate snapshots (same game/market/outcome/source/timestamp)."""
        with get_db_session() as session:
            # Query for duplicates based on unique constraint fields
            duplicates = (
                session.query(
                    LineSnapshot.game_id,
                    LineSnapshot.market_type,
                    LineSnapshot.outcome_type,
                    LineSnapshot.source,
                    LineSnapshot.timestamp,
                    func.count(LineSnapshot.id).label("count"),
                )
                .group_by(
                    LineSnapshot.game_id,
                    LineSnapshot.market_type,
                    LineSnapshot.outcome_type,
                    LineSnapshot.source,
                    LineSnapshot.timestamp,
                )
                .having(func.count(LineSnapshot.id) > 1)
                .all()
            )

            duplicate_count = len(duplicates)
            total_duplicate_rows = sum(int(d[5]) for d in duplicates)

            if duplicate_count > 0:
                return QualityCheckResult(
                    check_name="duplicate_snapshots",
                    status=QualityStatus.FAIL,
                    message=f"Found {duplicate_count} duplicate snapshot groups "
                    f"({total_duplicate_rows} total rows)",
                    details={
                        "duplicate_groups": duplicate_count,
                        "total_duplicate_rows": total_duplicate_rows,
                    },
                )

            return QualityCheckResult(
                check_name="duplicate_snapshots",
                status=QualityStatus.PASS,
                message="No duplicate snapshots detected",
                details={"duplicate_groups": 0, "total_duplicate_rows": 0},
            )


def run_quality_checks(
    max_age_minutes: int = 60,
    min_coverage_pct: float = 80.0,
    anomaly_threshold: Decimal = Decimal("50"),
) -> QualityReport:
    """Convenience function to run all quality checks."""
    checker = DataQualityChecker(
        max_age_minutes=max_age_minutes,
        min_coverage_pct=min_coverage_pct,
        anomaly_threshold=anomaly_threshold,
    )
    return checker.run_all_checks()
