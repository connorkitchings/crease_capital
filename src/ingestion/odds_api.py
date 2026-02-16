"""The Odds API client for NHL betting data ingestion."""

import logging
from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

import httpx
from pydantic import BaseModel, Field, ValidationError

from src.ingestion.config import settings

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.log_level),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


class OddsAPIMarket(BaseModel):
    """Market data from Odds API."""

    key: str
    outcomes: List[Dict[str, Any]]


class OddsAPIBookmaker(BaseModel):
    """Bookmaker data from Odds API."""

    key: str
    title: str
    last_update: datetime
    markets: List[OddsAPIMarket]


class OddsAPIEvent(BaseModel):
    """Event/game data from Odds API."""

    id: str
    sport_key: str
    sport_title: str
    commence_time: datetime
    home_team: str
    away_team: str
    bookmakers: List[OddsAPIBookmaker] = Field(default_factory=list)


class LineSnapshotData(BaseModel):
    """Normalized line snapshot ready for database storage."""

    game_id: str
    game_date: datetime
    home_team: str
    away_team: str
    market_type: str  # 'moneyline', 'puck_line'
    outcome_type: str  # 'home', 'away'
    current_line: Decimal
    open_line: Optional[Decimal] = None
    tickets_pct: Optional[Decimal] = None
    handle_pct: Optional[Decimal] = None
    source: str = "odds_api"
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    bookmaker: str

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat(), Decimal: lambda v: str(v)}


class OddsAPIError(Exception):
    """Custom exception for Odds API errors."""

    pass


class OddsAPIClient:
    """
    Client for The Odds API.

    Provides methods to fetch NHL odds data and normalize it for storage.
    """

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize the client.

        Args:
            api_key: API key for The Odds API (uses settings if not provided)
        """
        self.api_key = api_key or settings.odds_api_key
        self.base_url = settings.odds_api_base_url
        self.timeout = settings.odds_api_timeout

        if not self.api_key:
            logger.warning(
                "No API key provided. Set ODDS_API_KEY environment variable."
            )

    def _make_request(self, endpoint: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Make authenticated request to Odds API.

        Args:
            endpoint: API endpoint path
            params: Query parameters

        Returns:
            JSON response as dictionary

        Raises:
            OddsAPIError: If request fails
        """
        url = f"{self.base_url}/{endpoint}"
        params["apiKey"] = self.api_key

        logger.debug(f"Making request to {endpoint}")

        try:
            response = httpx.get(url, params=params, timeout=self.timeout)
            response.raise_for_status()

            # Log rate limit info
            remaining = response.headers.get("x-requests-remaining")
            used = response.headers.get("x-requests-used")
            if remaining and used:
                logger.info(f"API Rate Limit - Used: {used}, Remaining: {remaining}")

            return response.json()

        except httpx.HTTPStatusError as e:
            error_msg = f"HTTP error {e.response.status_code}: {e.response.text}"
            logger.error(error_msg)
            raise OddsAPIError(error_msg)
        except httpx.RequestError as e:
            error_msg = f"Request error: {str(e)}"
            logger.error(error_msg)
            raise OddsAPIError(error_msg)

    def get_current_odds(
        self,
        sport: Optional[str] = None,
        regions: Optional[str] = None,
        markets: Optional[str] = None,
    ) -> List[OddsAPIEvent]:
        """
        Fetch current odds for specified sport.

        Args:
            sport: Sport key (default: icehockey_nhl)
            regions: Comma-separated regions (default: us)
            markets: Comma-separated markets (default: h2h,spreads)

        Returns:
            List of OddsAPIEvent objects
        """
        sport = sport or settings.sport
        regions = regions or settings.regions
        markets = markets or settings.markets

        params = {
            "regions": regions,
            "markets": markets,
            "oddsFormat": settings.odds_format,
        }

        logger.info(f"Fetching odds for sport: {sport}, markets: {markets}")

        data = self._make_request(f"sports/{sport}/odds", params)

        if not isinstance(data, list):
            raise OddsAPIError(f"Unexpected response format: {type(data)}")

        events = []
        for event_data in data:
            try:
                event = OddsAPIEvent.model_validate(event_data)
                events.append(event)
            except ValidationError as e:
                logger.warning(f"Failed to validate event: {e}")
                continue

        logger.info(f"Successfully parsed {len(events)} events")
        return events

    def normalize_to_snapshots(
        self, events: List[OddsAPIEvent], bookmaker_filter: Optional[List[str]] = None
    ) -> List[LineSnapshotData]:
        """
        Normalize Odds API events to line snapshot format.

        Args:
            events: List of OddsAPIEvent objects
            bookmaker_filter: Optional list of bookmaker keys to include

        Returns:
            List of LineSnapshotData objects
        """
        snapshots = []
        timestamp = datetime.utcnow()

        for event in events:
            for bookmaker in event.bookmakers:
                # Filter by bookmaker if specified
                if bookmaker_filter and bookmaker.key not in bookmaker_filter:
                    continue

                for market in bookmaker.markets:
                    market_type = self._map_market_type(market.key)

                    for outcome in market.outcomes:
                        try:
                            snapshot = LineSnapshotData(
                                game_id=event.id,
                                game_date=event.commence_time,
                                home_team=event.home_team,
                                away_team=event.away_team,
                                market_type=market_type,
                                outcome_type=self._map_outcome_type(
                                    outcome.get("name", ""),
                                    event.home_team,
                                    event.away_team,
                                ),
                                current_line=Decimal(str(outcome.get("price", 0))),
                                source="odds_api",
                                timestamp=timestamp,
                                bookmaker=bookmaker.key,
                                # Point/spread data available for spreads market
                                open_line=None,  # Will need historical API for this
                            )
                            snapshots.append(snapshot)
                        except (ValueError, ValidationError) as e:
                            logger.warning(
                                f"Failed to create snapshot for {event.id} "
                                f"{market.key}: {e}"
                            )
                            continue

        logger.info(f"Normalized {len(snapshots)} line snapshots")
        return snapshots

    @staticmethod
    def _map_market_type(market_key: str) -> str:
        """Map Odds API market key to internal market type."""
        mapping = {
            "h2h": "moneyline",
            "spreads": "puck_line",
            "totals": "total",
        }
        return mapping.get(market_key, market_key)

    @staticmethod
    def _map_outcome_type(outcome_name: str, home_team: str, away_team: str) -> str:
        """Map outcome name to internal outcome type."""
        if outcome_name == home_team:
            return "home"
        elif outcome_name == away_team:
            return "away"
        elif outcome_name.lower() in ["over", "under"]:
            return outcome_name.lower()
        else:
            return "unknown"


def fetch_and_normalize(
    api_key: Optional[str] = None, bookmaker_filter: Optional[List[str]] = None
) -> List[LineSnapshotData]:
    """
    Convenience function to fetch and normalize odds data.

    Args:
        api_key: Optional API key override
        bookmaker_filter: Optional bookmaker filter

    Returns:
        List of normalized LineSnapshotData objects
    """
    client = OddsAPIClient(api_key)
    events = client.get_current_odds()
    return client.normalize_to_snapshots(events, bookmaker_filter)
