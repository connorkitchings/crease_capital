"""NHL API client for fetching game results."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional

import httpx

from src.data.team_mappings import normalize_team_name

logger = logging.getLogger(__name__)


@dataclass
class GameResult:
    """Game result data from NHL API."""

    game_id: str
    game_date: datetime
    home_team: str
    away_team: str
    home_score: int
    away_score: int
    winner: str  # 'home' or 'away'
    status: str  # 'finished', 'in_progress', 'scheduled'

    def __repr__(self) -> str:
        return (
            f"<GameResult {self.away_team} @ {self.home_team} "
            f"{self.away_score}-{self.home_score} ({self.status})>"
        )


class NHLAPIError(Exception):
    """Error from NHL API."""

    pass


class NHLAPIClient:
    """
    Client for NHL API.

    Fetches game results, scores, and schedules.
    Uses the web API endpoint which provides better team names.
    """

    BASE_URL = "https://api-web.nhle.com/v1/schedule"
    TIMEOUT = 30

    # Game types: 1=preseason, 2=regular season, 3=playoffs
    NHL_GAME_TYPES = {1, 2, 3}

    def __init__(self):
        """Initialize client."""
        self.session = httpx.Client(timeout=self.TIMEOUT)

    def get_game_results(
        self, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None
    ) -> List[GameResult]:
        """
        Fetch game results for a date range.

        Args:
            start_date: Start date (default: yesterday)
            end_date: End date (default: today)

        Returns:
            List of GameResult objects

        Raises:
            NHLAPIError: If API request fails
        """
        # Default to last 7 days if not specified
        if not end_date:
            end_date = datetime.now()
        if not start_date:
            start_date = end_date - timedelta(days=7)

        # Use start date for API call (returns a week of games)
        start_str = start_date.strftime("%Y-%m-%d")

        url = f"{self.BASE_URL}/{start_str}"

        logger.info(f"Fetching game results from {url}")

        try:
            response = self.session.get(url)
            response.raise_for_status()
            data = response.json()

            results = []
            for week in data.get("gameWeek", []):
                game_date = datetime.strptime(week["date"], "%Y-%m-%d")

                # Skip if outside our date range
                if game_date < start_date or game_date > end_date:
                    continue

                for game in week.get("games", []):
                    try:
                        result = self._parse_game(game, game_date)
                        if result:
                            results.append(result)
                    except Exception as e:
                        logger.warning(f"Failed to parse game: {e}")
                        continue

            logger.info(f"Successfully parsed {len(results)} games")
            return results

        except httpx.HTTPStatusError as e:
            error_msg = f"HTTP error {e.response.status_code}: {e.response.text}"
            logger.error(error_msg)
            raise NHLAPIError(error_msg)
        except httpx.RequestError as e:
            error_msg = f"Request error: {str(e)}"
            logger.error(error_msg)
            raise NHLAPIError(error_msg)

    def _parse_game(self, game: dict, game_date: datetime) -> Optional[GameResult]:
        """
        Parse a game from API response.

        Args:
            game: Game data from API
            game_date: Date of the game

        Returns:
            GameResult or None if not an NHL game
        """
        try:
            game_id = str(game["id"])
            game_type = game.get("gameType", 0)

            # Only include NHL games (not international tournaments)
            if game_type not in self.NHL_GAME_TYPES:
                logger.debug(f"Skipping non-NHL game type {game_type}: {game_id}")
                return None

            # Get team info
            home_team_data = game.get("homeTeam", {})
            away_team_data = game.get("awayTeam", {})

            # Extract team names (format: "PlaceName CommonName")
            home_place = home_team_data.get("placeName", {}).get("default", "")
            home_common = home_team_data.get("commonName", {}).get("default", "")
            away_place = away_team_data.get("placeName", {}).get("default", "")
            away_common = away_team_data.get("commonName", {}).get("default", "")

            home_team_raw = f"{home_place} {home_common}".strip()
            away_team_raw = f"{away_place} {away_common}".strip()

            if not home_team_raw or not away_team_raw:
                logger.debug(f"Missing team names for game {game_id}")
                return None

            # Normalize team names
            home_team = normalize_team_name(home_team_raw)
            away_team = normalize_team_name(away_team_raw)

            # Get scores (may not exist for future games)
            home_score = home_team_data.get("score")
            away_score = away_team_data.get("score")

            # Determine status
            game_state = game.get("gameState", "")
            if game_state == "FINAL" or game_state == "OFF":
                status = "finished"
            elif game_state in ["LIVE", "CRIT"]:
                status = "in_progress"
            elif game_state == "FUT":
                status = "scheduled"
            else:
                status = "unknown"

            # Determine winner (only for finished games)
            if (
                status == "finished"
                and home_score is not None
                and away_score is not None
            ):
                winner = "home" if home_score > away_score else "away"
            else:
                winner = "unknown"

            return GameResult(
                game_id=game_id,
                game_date=game_date,
                home_team=home_team,
                away_team=away_team,
                home_score=home_score or 0,
                away_score=away_score or 0,
                winner=winner,
                status=status,
            )

        except (KeyError, ValueError) as e:
            logger.warning(f"Failed to parse game data: {e}")
            return None

    def get_today_games(self) -> List[GameResult]:
        """Get games for today."""
        today = datetime.now()
        return self.get_game_results(today, today)


def fetch_results_for_date_range(
    start_date: Optional[datetime] = None, end_date: Optional[datetime] = None
) -> List[GameResult]:
    """
    Convenience function to fetch results.

    Args:
        start_date: Start date
        end_date: End date

    Returns:
        List of GameResult objects
    """
    client = NHLAPIClient()
    return client.get_game_results(start_date, end_date)
