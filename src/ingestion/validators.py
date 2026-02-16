"""Data validation module for ingestion pipeline.

Provides strict validation to ensure data quality. Validation failures
raise ValidationError which halts the ingestion pipeline.
"""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Optional

from src.ingestion.odds_api import LineSnapshotData


class ValidationError(Exception):
    """Exception raised when data validation fails."""

    pass


class ValidationResult:
    """Result of validation check."""

    def __init__(self, is_valid: bool, errors: Optional[List[str]] = None):
        self.is_valid = is_valid
        self.errors = errors or []

    def __bool__(self):
        return self.is_valid

    def __str__(self):
        if self.is_valid:
            return "Valid"
        return f"Invalid: {'; '.join(self.errors)}"


def validate_moneyline(line: Decimal) -> ValidationResult:
    """
    Validate moneyline odds are within reasonable bounds.

    Args:
        line: American odds value

    Returns:
        ValidationResult with status and error messages
    """
    errors = []

    # American odds should be >= -1000 and <= +1000 for NHL
    # Extremely lopsided lines (>1000) are suspicious
    if line < -1000:
        errors.append(f"Moneyline {line} is more negative than -1000")
    elif line > 1000:
        errors.append(f"Moneyline {line} is greater than +1000")
    elif line == 0:
        errors.append("Moneyline cannot be 0")
    elif -100 < line < 100 and line != 0:
        # Lines between -100 and +100 (excluding 0) are invalid in American odds
        errors.append(f"Moneyline {line} is in invalid range (-100 to +100)")

    if errors:
        return ValidationResult(False, errors)
    return ValidationResult(True)


def validate_puck_line(line: Decimal) -> ValidationResult:
    """
    Validate puck line (spread) is within reasonable bounds.

    Args:
        line: Spread value

    Returns:
        ValidationResult with status and error messages
    """
    errors = []

    # NHL puck lines are typically +/- 1.5 goals
    # Values outside -5 to +5 are suspicious
    if abs(line) > 5:
        errors.append(f"Puck line {line} is outside reasonable bounds (-5 to +5)")

    if errors:
        return ValidationResult(False, errors)
    return ValidationResult(True)


def validate_timestamp(
    timestamp: datetime, max_age_minutes: int = 60
) -> ValidationResult:
    """
    Validate timestamp is recent and not in the future.

    Args:
        timestamp: Datetime to validate
        max_age_minutes: Maximum acceptable age in minutes

    Returns:
        ValidationResult with status and error messages
    """
    errors = []
    now = datetime.utcnow()

    # Check timestamp is not in the future
    if timestamp > now + timedelta(minutes=1):
        errors.append(f"Timestamp {timestamp} is in the future")

    # Check timestamp is not too old
    age = now - timestamp
    if age > timedelta(minutes=max_age_minutes):
        age_mins = age.total_seconds() / 60
        errors.append(
            f"Timestamp {timestamp} is {age_mins:.1f} minutes old "
            f"(max: {max_age_minutes})"
        )

    if errors:
        return ValidationResult(False, errors)
    return ValidationResult(True)


def validate_game_id(game_id: str) -> ValidationResult:
    """
    Validate game ID format.

    Args:
        game_id: Game identifier from API

    Returns:
        ValidationResult with status and error messages
    """
    errors = []

    if not game_id:
        errors.append("Game ID cannot be empty")
    elif len(game_id) < 5:
        errors.append(f"Game ID '{game_id}' is too short (min 5 chars)")
    elif not any(c.isalnum() for c in game_id):
        errors.append(f"Game ID '{game_id}' must contain alphanumeric characters")

    if errors:
        return ValidationResult(False, errors)
    return ValidationResult(True)


def validate_teams(home_team: str, away_team: str) -> ValidationResult:
    """
    Validate team names are present and distinct.

    Args:
        home_team: Home team name
        away_team: Away team name

    Returns:
        ValidationResult with status and error messages
    """
    errors = []

    if not home_team or not home_team.strip():
        errors.append("Home team name cannot be empty")

    if not away_team or not away_team.strip():
        errors.append("Away team name cannot be empty")

    if home_team and away_team and home_team.strip() == away_team.strip():
        errors.append("Home and away teams cannot be the same")

    if errors:
        return ValidationResult(False, errors)
    return ValidationResult(True)


def validate_line_snapshot(snapshot: LineSnapshotData) -> ValidationResult:
    """
    Validate a single line snapshot.

    Performs all validation checks on a LineSnapshotData object.

    Args:
        snapshot: Line snapshot to validate

    Returns:
        ValidationResult with status and error messages
    """
    all_errors = []

    # Validate game ID
    result = validate_game_id(snapshot.game_id)
    if not result:
        all_errors.extend(result.errors)

    # Validate teams
    result = validate_teams(snapshot.home_team, snapshot.away_team)
    if not result:
        all_errors.extend(result.errors)

    # Validate timestamp
    result = validate_timestamp(snapshot.timestamp)
    if not result:
        all_errors.extend(result.errors)

    # Validate line based on market type
    if snapshot.market_type == "moneyline":
        result = validate_moneyline(snapshot.current_line)
        if not result:
            all_errors.extend(result.errors)
    elif snapshot.market_type == "puck_line":
        result = validate_puck_line(snapshot.current_line)
        if not result:
            all_errors.extend(result.errors)

    if all_errors:
        return ValidationResult(False, all_errors)
    return ValidationResult(True)


def validate_snapshots(
    snapshots: List[LineSnapshotData], raise_on_failure: bool = True
) -> None:
    """
    Validate a list of snapshots (strict mode).

    In strict mode, any validation failure raises ValidationError,
    halting the ingestion pipeline.

    Args:
        snapshots: List of snapshots to validate
        raise_on_failure: If True, raise ValidationError on any failure

    Raises:
        ValidationError: If any snapshot fails validation and raise_on_failure is True
    """
    failures = []

    for i, snapshot in enumerate(snapshots):
        result = validate_line_snapshot(snapshot)
        if not result:
            failure_msg = f"Snapshot {i} (game_id={snapshot.game_id}): {result}"
            failures.append(failure_msg)

    if failures:
        error_msg = f"Validation failed for {len(failures)} snapshot(s):\n" + "\n".join(
            failures
        )
        if raise_on_failure:
            raise ValidationError(error_msg)
        else:
            # In non-strict mode, just log and continue
            print(f"Warning: {error_msg}")
