"""Tests for data quality checks module."""

import sys
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.ingestion.quality_checks import (
    DataQualityChecker,
    QualityCheckResult,
    QualityReport,
    QualityStatus,
    run_quality_checks,
)


class TestQualityCheckResult:
    """Test QualityCheckResult dataclass."""

    def test_to_dict(self):
        """Test conversion to dictionary."""
        result = QualityCheckResult(
            check_name="test_check",
            status=QualityStatus.PASS,
            message="Test passed",
            details={"key": "value"},
        )

        d = result.to_dict()

        assert d["check_name"] == "test_check"
        assert d["status"] == "pass"
        assert d["message"] == "Test passed"
        assert d["details"] == {"key": "value"}
        assert "timestamp" in d


class TestQualityReport:
    """Test QualityReport dataclass."""

    def test_summary_calculation(self):
        """Test summary is calculated correctly from checks."""
        checks = [
            QualityCheckResult("c1", QualityStatus.PASS, "ok"),
            QualityCheckResult("c2", QualityStatus.PASS, "ok"),
            QualityCheckResult("c3", QualityStatus.WARNING, "warn"),
            QualityCheckResult("c4", QualityStatus.FAIL, "fail"),
        ]

        report = QualityReport(run_at=datetime.utcnow(), checks=checks)

        assert report.summary["pass"] == 2
        assert report.summary["warning"] == 1
        assert report.summary["fail"] == 1
        assert report.summary["total"] == 4

    def test_has_failures(self):
        """Test failure detection."""
        checks_pass = [QualityCheckResult("c1", QualityStatus.PASS, "ok")]
        checks_fail = [QualityCheckResult("c1", QualityStatus.FAIL, "fail")]

        report_pass = QualityReport(run_at=datetime.utcnow(), checks=checks_pass)
        report_fail = QualityReport(run_at=datetime.utcnow(), checks=checks_fail)

        assert not report_pass.has_failures
        assert report_fail.has_failures

    def test_has_warnings(self):
        """Test warning detection."""
        checks_clean = [QualityCheckResult("c1", QualityStatus.PASS, "ok")]
        checks_warn = [QualityCheckResult("c1", QualityStatus.WARNING, "warn")]

        report_clean = QualityReport(run_at=datetime.utcnow(), checks=checks_clean)
        report_warn = QualityReport(run_at=datetime.utcnow(), checks=checks_warn)

        assert not report_clean.has_warnings
        assert report_warn.has_warnings

    def test_to_dict(self):
        """Test conversion to dictionary."""
        checks = [QualityCheckResult("c1", QualityStatus.PASS, "ok")]
        report = QualityReport(run_at=datetime.utcnow(), checks=checks)

        d = report.to_dict()

        assert "run_at" in d
        assert "summary" in d
        assert "checks" in d
        assert d["summary"]["total"] == 1


class TestDataQualityChecker:
    """Test DataQualityChecker class."""

    @pytest.fixture
    def checker(self):
        return DataQualityChecker(
            max_age_minutes=60,
            min_coverage_pct=80.0,
            anomaly_threshold=Decimal("50"),
        )

    @patch("src.ingestion.quality_checks.get_db_session")
    def test_check_data_freshness_no_data(self, mock_get_session, checker):
        """Test freshness check when no snapshots exist."""
        mock_session = MagicMock()
        mock_session.query.return_value.first.return_value = None
        mock_get_session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_session.return_value.__exit__ = MagicMock(return_value=False)

        result = checker.check_data_freshness()

        assert result.status == QualityStatus.FAIL
        assert "No line snapshots found" in result.message

    @patch("src.ingestion.quality_checks.get_db_session")
    def test_check_data_freshness_stale_data(self, mock_get_session, checker):
        """Test freshness check with stale data."""
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.latest = datetime.utcnow() - timedelta(minutes=120)
        mock_session.query.return_value.first.return_value = mock_result
        mock_get_session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_session.return_value.__exit__ = MagicMock(return_value=False)

        result = checker.check_data_freshness()

        assert result.status == QualityStatus.FAIL
        assert "minutes old" in result.message
        assert result.details["age_minutes"] > 60

    @patch("src.ingestion.quality_checks.get_db_session")
    def test_check_data_freshness_fresh_data(self, mock_get_session, checker):
        """Test freshness check with recent data."""
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.latest = datetime.utcnow() - timedelta(minutes=5)
        mock_session.query.return_value.first.return_value = mock_result
        mock_get_session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_session.return_value.__exit__ = MagicMock(return_value=False)

        result = checker.check_data_freshness()

        assert result.status == QualityStatus.PASS
        assert result.details["age_minutes"] < 60

    @patch("src.ingestion.quality_checks.get_db_session")
    def test_check_splits_freshness_no_data(self, mock_get_session, checker):
        """Test splits freshness when no splits data exists."""
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.count = 0
        mock_result.latest = None
        mock_session.query.return_value.filter.return_value.first.return_value = (
            mock_result
        )
        mock_get_session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_session.return_value.__exit__ = MagicMock(return_value=False)

        result = checker.check_splits_freshness()

        assert result.status == QualityStatus.WARNING
        assert "No splits data found" in result.message

    @patch("src.ingestion.quality_checks.get_db_session")
    def test_check_splits_freshness_with_data(self, mock_get_session, checker):
        """Test splits freshness with recent data."""
        mock_session = MagicMock()
        mock_result = MagicMock()
        mock_result.count = 10
        mock_result.latest = datetime.utcnow() - timedelta(hours=2)
        mock_session.query.return_value.filter.return_value.first.return_value = (
            mock_result
        )
        mock_get_session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_session.return_value.__exit__ = MagicMock(return_value=False)

        result = checker.check_splits_freshness()

        assert result.status == QualityStatus.PASS
        assert result.details["snapshots_with_splits_24h"] == 10

    @patch("src.ingestion.quality_checks.get_db_session")
    def test_check_snapshot_coverage_no_games(self, mock_get_session, checker):
        """Test snapshot coverage when no games exist."""
        mock_session = MagicMock()
        q = mock_session.query.return_value
        q.filter.return_value.group_by.return_value.all.return_value = []
        q.filter.return_value.scalar.return_value = 0
        mock_get_session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_session.return_value.__exit__ = MagicMock(return_value=False)

        result = checker.check_snapshot_coverage()

        assert result.status == QualityStatus.WARNING
        assert "No upcoming games found" in result.message

    @patch("src.ingestion.quality_checks.get_db_session")
    def test_check_snapshot_coverage_low_coverage(self, mock_get_session, checker):
        """Test snapshot coverage below threshold."""
        mock_session = MagicMock()
        # Return some games but low coverage
        q = mock_session.query.return_value
        q.filter.return_value.group_by.return_value.all.return_value = [
            MagicMock(game_id="game1")
        ]
        q.filter.return_value.scalar.return_value = 10
        mock_get_session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_session.return_value.__exit__ = MagicMock(return_value=False)

        result = checker.check_snapshot_coverage()

        assert result.status == QualityStatus.FAIL
        assert result.details["coverage_pct"] < 80

    @patch("src.ingestion.quality_checks.get_db_session")
    def test_check_splits_coverage(self, mock_get_session, checker):
        """Test splits coverage calculation."""
        mock_session = MagicMock()
        # Return counts for total and with_splits (85% coverage > 80% threshold)
        mock_session.query.return_value.filter.return_value.scalar.side_effect = [
            100,  # total
            85,  # with_splits
        ]
        mock_get_session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_session.return_value.__exit__ = MagicMock(return_value=False)

        result = checker.check_splits_coverage()

        assert result.status == QualityStatus.PASS
        assert result.details["coverage_pct"] == 85.0

    @patch("src.ingestion.quality_checks.get_db_session")
    def test_check_duplicate_snapshots_none(self, mock_get_session, checker):
        """Test duplicate check with no duplicates."""
        mock_session = MagicMock()
        q = mock_session.query.return_value
        q.group_by.return_value.having.return_value.all.return_value = []
        mock_get_session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_session.return_value.__exit__ = MagicMock(return_value=False)

        result = checker.check_duplicate_snapshots()

        assert result.status == QualityStatus.PASS
        assert result.details["duplicate_groups"] == 0

    @patch("src.ingestion.quality_checks.get_db_session")
    def test_check_duplicate_snapshots_found(self, mock_get_session, checker):
        """Test duplicate check with duplicates found."""
        mock_session = MagicMock()
        # Return duplicate groups (tuple with 6 elements, last is count)
        q = mock_session.query.return_value
        q.group_by.return_value.having.return_value.all.return_value = [
            ("game1", "moneyline", "home", "odds_api", datetime.utcnow(), 3),
        ]
        mock_get_session.return_value.__enter__ = MagicMock(return_value=mock_session)
        mock_get_session.return_value.__exit__ = MagicMock(return_value=False)

        result = checker.check_duplicate_snapshots()

        assert result.status == QualityStatus.FAIL
        assert result.details["duplicate_groups"] == 1

    def test_run_all_checks(self, checker):
        """Test running all checks returns a complete report."""
        with (
            patch.object(checker, "check_data_freshness") as mock_freshness,
            patch.object(checker, "check_splits_freshness") as mock_splits,
            patch.object(checker, "check_snapshot_coverage") as mock_coverage,
            patch.object(checker, "check_splits_coverage") as mock_splits_cov,
            patch.object(checker, "check_game_results_coverage") as mock_results,
            patch.object(checker, "check_line_movement_anomalies") as mock_anomalies,
            patch.object(checker, "check_orphaned_snapshots") as mock_orphaned,
            patch.object(checker, "check_duplicate_snapshots") as mock_duplicates,
        ):
            # Set up mocks to return pass results
            mock_freshness.return_value = QualityCheckResult(
                "data_freshness", QualityStatus.PASS, "ok"
            )
            mock_splits.return_value = QualityCheckResult(
                "splits_freshness", QualityStatus.PASS, "ok"
            )
            mock_coverage.return_value = QualityCheckResult(
                "snapshot_coverage", QualityStatus.PASS, "ok"
            )
            mock_splits_cov.return_value = QualityCheckResult(
                "splits_coverage", QualityStatus.PASS, "ok"
            )
            mock_results.return_value = QualityCheckResult(
                "game_results_coverage", QualityStatus.PASS, "ok"
            )
            mock_anomalies.return_value = QualityCheckResult(
                "line_movement_anomalies", QualityStatus.PASS, "ok"
            )
            mock_orphaned.return_value = QualityCheckResult(
                "orphaned_snapshots", QualityStatus.PASS, "ok"
            )
            mock_duplicates.return_value = QualityCheckResult(
                "duplicate_snapshots", QualityStatus.PASS, "ok"
            )

            report = checker.run_all_checks()

            assert len(report.checks) == 8
            assert report.summary["total"] == 8
            assert report.summary["pass"] == 8


class TestRunQualityChecks:
    """Test the convenience function."""

    @patch("src.ingestion.quality_checks.DataQualityChecker")
    def test_run_quality_checks(self, mock_checker_class):
        """Test the convenience function creates checker and runs checks."""
        mock_checker = MagicMock()
        mock_checker_class.return_value = mock_checker
        mock_checker.run_all_checks.return_value = MagicMock(
            spec=QualityReport,
            checks=[],
            summary={"total": 0, "pass": 0, "warning": 0, "fail": 0},
        )

        result = run_quality_checks(max_age_minutes=30, min_coverage_pct=90)

        mock_checker_class.assert_called_once_with(
            max_age_minutes=30,
            min_coverage_pct=90,
            anomaly_threshold=Decimal("50"),
        )
        mock_checker.run_all_checks.assert_called_once()
        assert result is not None
