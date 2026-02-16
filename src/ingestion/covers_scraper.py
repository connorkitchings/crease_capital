"""Covers scraper for NHL betting splits.

This module fetches public betting splits (tickets and handle percentages)
from Covers and normalizes them for downstream enrichment of line snapshots.
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Iterable, Iterator, List, Optional, Tuple

import httpx

from src.data.team_mappings import TEAM_NAME_MAPPINGS, normalize_team_name
from src.ingestion.config import settings

logger = logging.getLogger(__name__)


class CoversScraperError(Exception):
    """Raised when Covers splits cannot be fetched or parsed."""


@dataclass(frozen=True)
class CoversGameSplit:
    """Normalized betting splits for one NHL game."""

    home_team: str
    away_team: str
    home_tickets_pct: Decimal
    home_handle_pct: Decimal
    away_tickets_pct: Decimal
    away_handle_pct: Decimal
    game_date: Optional[datetime] = None
    source_ref: Optional[str] = None
    fetched_at: datetime = field(default_factory=datetime.utcnow)


@dataclass(frozen=True)
class MatchupReference:
    """Minimal game reference extracted from Covers matchups HTML."""

    game_id: str
    home_team: str
    away_team: str


@dataclass(frozen=True)
class CoversScrapeDiagnostics:
    """Diagnostics emitted for one Covers scraping run."""

    source: str = "none"
    next_data_splits: int = 0
    matchup_refs_found: int = 0
    consensus_pages_fetched: int = 0
    consensus_splits_parsed: int = 0
    no_consensus_pages: int = 0
    parse_failures: int = 0
    http_failures: int = 0
    skipped_by_date: int = 0


class CoversScraper:
    """HTTP client + parser for Covers NHL odds/splits page."""

    COVERS_ODDS_URL = "https://www.covers.com/sport/hockey/nhl/odds"
    COVERS_MATCHUPS_URL = "https://www.covers.com/sports/nhl/matchups"
    COVERS_CONSENSUS_DETAILS_URL = (
        "https://contests.covers.com/consensus/matchupconsensusdetails"
    )

    _NEXT_DATA_RE = re.compile(
        r'<script[^>]*id=["\']__NEXT_DATA__["\'][^>]*>(?P<data>.*?)</script>',
        re.DOTALL | re.IGNORECASE,
    )
    _MATCHUP_ARTICLE_RE = re.compile(
        r'<article[^>]*id=["\']nhl-(?P<game_id>\d+)["\'][^>]*>(?P<body>.*?)</article>',
        re.DOTALL | re.IGNORECASE,
    )
    _MATCHUP_HEADER_RE = re.compile(
        r"<strong[^>]*>\s*(?P<away>[^<@]+?)\s*@\s*(?P<home>[^<]+?)\s*</strong>",
        re.DOTALL | re.IGNORECASE,
    )
    _DETAILS_VISITOR_BLOCK_RE = re.compile(
        r'<div[^>]*class=["\'][^"\']*covers-CoversConsensus-detailsVisitorLogo[^"\']*["\'][^>]*>(?P<body>.*?)</div>',
        re.DOTALL | re.IGNORECASE,
    )
    _DETAILS_HOME_BLOCK_RE = re.compile(
        r'<div[^>]*class=["\'][^"\']*covers-CoversConsensus-detailsHomeLogo[^"\']*["\'][^>]*>(?P<body>.*?)</div>',
        re.DOTALL | re.IGNORECASE,
    )
    _DETAILS_PCT_RE = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*%")
    _DETAILS_GAME_DATE_RE = re.compile(
        r'class=["\'][^"\']*covers-CoversConsensus-detailsGameDate[^"\']*["\'][^>]*>.*?<br>\s*-\s*(?P<date>[^<]+)',
        re.DOTALL | re.IGNORECASE,
    )
    _DETAILS_COMP_ID_RE = re.compile(
        r'id=["\']CompetitionId["\'][^>]*value=["\'](?P<competition_id>[^"\']+)["\']',
        re.IGNORECASE,
    )
    _NO_CONSENSUS_MSG = "No Consensus data was available for this competition."

    _VALID_TEAMS = set(TEAM_NAME_MAPPINGS.values())

    def __init__(
        self,
        timeout: Optional[int] = None,
        user_agent: str = "crease-capital/0.1 (+https://github.com)",
    ):
        self.timeout = timeout or settings.covers_timeout
        self.user_agent = user_agent
        self.client = httpx.Client(
            timeout=self.timeout,
            follow_redirects=True,
            headers={"User-Agent": self.user_agent},
        )

    def get_game_splits(self, date: Optional[datetime] = None) -> List[CoversGameSplit]:
        """Fetch Covers NHL odds page and parse game-level split percentages."""
        splits, _ = self.get_game_splits_with_diagnostics(date=date)
        return splits

    def get_game_splits_with_diagnostics(
        self, date: Optional[datetime] = None
    ) -> Tuple[List[CoversGameSplit], CoversScrapeDiagnostics]:
        """Fetch splits and return parse diagnostics for pilot monitoring."""
        params: Dict[str, str] = {}
        if date:
            params["date"] = date.strftime("%Y-%m-%d")

        try:
            response = self.client.get(self.COVERS_ODDS_URL, params=params)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise CoversScraperError(f"Failed to fetch Covers page: {exc}") from exc

        splits = self.parse_splits_from_html(response.text)
        if not splits:
            logger.info(
                "No __NEXT_DATA__ split payload found. "
                "Falling back to matchups consensus pages."
            )
            splits, diagnostics = self._fetch_matchup_consensus_splits(date=date)
        else:
            diagnostics = CoversScrapeDiagnostics(
                source="next_data",
                next_data_splits=len(splits),
            )

        logger.info("Parsed %s game splits from Covers", len(splits))
        return splits, diagnostics

    def parse_splits_from_html(self, html: str) -> List[CoversGameSplit]:
        """Parse Covers splits from raw page HTML."""
        data = self._extract_next_data(html)
        if data is None:
            return []

        splits: List[CoversGameSplit] = []
        seen = set()

        for node in self._iter_dicts(data):
            split = self._extract_split_from_node(node)
            if not split:
                continue

            dedupe_key = (
                split.home_team,
                split.away_team,
                split.home_tickets_pct,
                split.home_handle_pct,
                split.away_tickets_pct,
                split.away_handle_pct,
            )
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            splits.append(split)

        return splits

    def parse_matchup_references_from_html(self, html: str) -> List[MatchupReference]:
        """Parse NHL game IDs + teams from Covers matchups HTML."""
        refs: List[MatchupReference] = []
        seen_game_ids = set()

        for match in self._MATCHUP_ARTICLE_RE.finditer(html):
            game_id = match.group("game_id")
            body = match.group("body")
            header_match = self._MATCHUP_HEADER_RE.search(body)
            if not header_match:
                continue

            away_team = self._normalize_team(header_match.group("away"))
            home_team = self._normalize_team(header_match.group("home"))
            if not away_team or not home_team or away_team == home_team:
                continue

            if game_id in seen_game_ids:
                continue
            seen_game_ids.add(game_id)
            refs.append(
                MatchupReference(
                    game_id=game_id,
                    home_team=home_team,
                    away_team=away_team,
                )
            )

        return refs

    def parse_consensus_detail_from_html(
        self,
        html: str,
        *,
        home_team: str,
        away_team: str,
        fallback_source_ref: Optional[str] = None,
    ) -> Optional[CoversGameSplit]:
        """Parse one game split from Covers consensus details page HTML."""
        visitor_match = self._DETAILS_VISITOR_BLOCK_RE.search(html)
        home_match = self._DETAILS_HOME_BLOCK_RE.search(html)
        if not visitor_match or not home_match:
            return None

        away_values = self._extract_percentages_from_html(visitor_match.group("body"))
        home_values = self._extract_percentages_from_html(home_match.group("body"))
        if not away_values or not home_values:
            return None

        away_tickets = away_values[0]
        home_tickets = home_values[0]

        # Covers exposes a second hidden % in this block. Use it when present,
        # otherwise mirror ticket percentages so downstream logic still has both fields.
        away_handle = away_values[1] if len(away_values) > 1 else away_tickets
        home_handle = home_values[1] if len(home_values) > 1 else home_tickets

        if any(
            not self._is_valid_pct(pct)
            for pct in (away_tickets, home_tickets, away_handle, home_handle)
        ):
            return None

        if (
            away_tickets == Decimal("0")
            and home_tickets == Decimal("0")
            and self._NO_CONSENSUS_MSG in html
        ):
            return None

        game_date: Optional[datetime] = None
        game_date_match = self._DETAILS_GAME_DATE_RE.search(html)
        if game_date_match:
            game_date = self._parse_consensus_game_date(game_date_match.group("date"))

        source_ref = fallback_source_ref
        comp_match = self._DETAILS_COMP_ID_RE.search(html)
        if comp_match:
            source_ref = comp_match.group("competition_id")

        return CoversGameSplit(
            home_team=home_team,
            away_team=away_team,
            home_tickets_pct=home_tickets,
            home_handle_pct=home_handle,
            away_tickets_pct=away_tickets,
            away_handle_pct=away_handle,
            game_date=game_date,
            source_ref=source_ref,
            fetched_at=datetime.utcnow(),
        )

    def _fetch_matchup_consensus_splits(
        self, date: Optional[datetime] = None
    ) -> Tuple[List[CoversGameSplit], CoversScrapeDiagnostics]:
        try:
            response = self.client.get(self.COVERS_MATCHUPS_URL)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise CoversScraperError(
                f"Failed to fetch Covers matchups page: {exc}"
            ) from exc

        refs = self.parse_matchup_references_from_html(response.text)
        diagnostics = CoversScrapeDiagnostics(
            source="matchups_fallback",
            matchup_refs_found=len(refs),
        )
        if not refs:
            return [], diagnostics

        splits: List[CoversGameSplit] = []
        seen = set()
        consensus_pages_fetched = 0
        no_consensus_pages = 0
        parse_failures = 0
        http_failures = 0
        skipped_by_date = 0

        for idx, ref in enumerate(refs):
            if idx > 0 and settings.covers_rate_limit_seconds > 0:
                time.sleep(settings.covers_rate_limit_seconds)

            split, reason = self._fetch_consensus_split_for_matchup(ref)
            if reason in {"ok", "no_consensus", "parse_failed"}:
                consensus_pages_fetched += 1
            if reason == "no_consensus":
                no_consensus_pages += 1
            elif reason == "parse_failed":
                parse_failures += 1
            elif reason == "http_error":
                http_failures += 1
            if not split:
                continue

            if date and split.game_date and split.game_date.date() != date.date():
                skipped_by_date += 1
                continue

            dedupe_key = (
                split.home_team,
                split.away_team,
                split.home_tickets_pct,
                split.home_handle_pct,
                split.away_tickets_pct,
                split.away_handle_pct,
            )
            if dedupe_key in seen:
                continue

            seen.add(dedupe_key)
            splits.append(split)

        diagnostics = CoversScrapeDiagnostics(
            source="matchups_fallback",
            matchup_refs_found=len(refs),
            consensus_pages_fetched=consensus_pages_fetched,
            consensus_splits_parsed=len(splits),
            no_consensus_pages=no_consensus_pages,
            parse_failures=parse_failures,
            http_failures=http_failures,
            skipped_by_date=skipped_by_date,
        )
        return splits, diagnostics

    def _fetch_consensus_split_for_matchup(
        self, matchup_ref: MatchupReference
    ) -> Tuple[Optional[CoversGameSplit], str]:
        try:
            response = self.client.get(
                self.COVERS_CONSENSUS_DETAILS_URL,
                params={"gameId": matchup_ref.game_id},
            )
            response.raise_for_status()
        except httpx.HTTPError:
            logger.warning(
                "Failed to fetch consensus details for gameId=%s", matchup_ref.game_id
            )
            return None, "http_error"

        split = self.parse_consensus_detail_from_html(
            response.text,
            home_team=matchup_ref.home_team,
            away_team=matchup_ref.away_team,
            fallback_source_ref=f"gameId={matchup_ref.game_id}",
        )
        if split:
            return split, "ok"
        if self._NO_CONSENSUS_MSG in response.text:
            return None, "no_consensus"
        return None, "parse_failed"

    def _extract_next_data(self, html: str) -> Optional[Dict[str, Any]]:
        match = self._NEXT_DATA_RE.search(html)
        if not match:
            logger.warning("Covers parser could not find __NEXT_DATA__ script")
            return None

        raw = match.group("data").strip()
        if not raw:
            return None

        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            logger.warning("Covers parser failed to decode __NEXT_DATA__ JSON")
            return None

    def _extract_split_from_node(
        self, node: Dict[str, Any]
    ) -> Optional[CoversGameSplit]:
        home_team = self._extract_team(node, "home")
        away_team = self._extract_team(node, "away")
        if not home_team or not away_team or home_team == away_team:
            return None

        home_tickets = self._extract_percentage(
            node,
            (
                "homeTicketsPct",
                "homeTicketPct",
                "homeBetsPct",
                "homeConsensusBetsPct",
                "homeTicketsPercentage",
                "ticketsHome",
            ),
        )
        home_handle = self._extract_percentage(
            node,
            (
                "homeHandlePct",
                "homeMoneyPct",
                "homeConsensusMoneyPct",
                "homeHandlePercentage",
                "moneyHome",
            ),
        )
        away_tickets = self._extract_percentage(
            node,
            (
                "awayTicketsPct",
                "awayTicketPct",
                "awayBetsPct",
                "awayConsensusBetsPct",
                "awayTicketsPercentage",
                "ticketsAway",
            ),
        )
        away_handle = self._extract_percentage(
            node,
            (
                "awayHandlePct",
                "awayMoneyPct",
                "awayConsensusMoneyPct",
                "awayHandlePercentage",
                "moneyAway",
            ),
        )

        # Some payloads only expose one side. Infer the opposite where possible.
        if home_tickets is not None and away_tickets is None:
            away_tickets = Decimal("100") - home_tickets
        if away_tickets is not None and home_tickets is None:
            home_tickets = Decimal("100") - away_tickets
        if home_handle is not None and away_handle is None:
            away_handle = Decimal("100") - home_handle
        if away_handle is not None and home_handle is None:
            home_handle = Decimal("100") - away_handle

        if None in (home_tickets, home_handle, away_tickets, away_handle):
            return None

        if any(
            not self._is_valid_pct(pct)
            for pct in (home_tickets, home_handle, away_tickets, away_handle)
        ):
            return None

        game_date = self._extract_datetime(
            node, ("commenceTime", "gameDate", "startTime", "startsAt")
        )
        source_ref = self._extract_string(node, ("id", "gameId", "url", "href"))

        return CoversGameSplit(
            home_team=home_team,
            away_team=away_team,
            home_tickets_pct=home_tickets,
            home_handle_pct=home_handle,
            away_tickets_pct=away_tickets,
            away_handle_pct=away_handle,
            game_date=game_date,
            source_ref=source_ref,
            fetched_at=datetime.utcnow(),
        )

    def _extract_team(self, node: Dict[str, Any], side: str) -> Optional[str]:
        side_container = self._extract_object(
            node,
            (
                f"{side}Team",
                f"{side}_team",
                side,
            ),
        )
        if isinstance(side_container, dict):
            candidate = self._extract_string(
                side_container,
                ("name", "displayName", "teamName", "fullName", "abbreviation"),
            )
            normalized = self._normalize_team(candidate)
            if normalized:
                return normalized

        side_specific_name = self._extract_string(
            node,
            (
                f"{side}TeamName",
                f"{side}_team_name",
                f"{side}Name",
                f"{side}_name",
                f"{side}Team",
            ),
        )
        normalized = self._normalize_team(side_specific_name)
        if normalized:
            return normalized

        # Fallback for arrays like "teams": [{"side": "home", "name": "..."}]
        teams = node.get("teams")
        if isinstance(teams, list):
            for team_entry in teams:
                if not isinstance(team_entry, dict):
                    continue
                side_value = str(team_entry.get("side", "")).lower()
                if side_value != side:
                    continue
                candidate = self._extract_string(
                    team_entry,
                    ("name", "displayName", "teamName", "fullName", "abbreviation"),
                )
                normalized = self._normalize_team(candidate)
                if normalized:
                    return normalized

        return None

    def _extract_percentages_from_html(self, html: str) -> List[Decimal]:
        values: List[Decimal] = []
        for raw in self._DETAILS_PCT_RE.findall(html):
            parsed = self._to_decimal(raw)
            if parsed is None:
                continue
            values.append(parsed)
        return values

    @staticmethod
    def _parse_consensus_game_date(raw: str) -> Optional[datetime]:
        cleaned = " ".join(raw.split())
        date_formats = (
            "%A, %B %d, %Y %I:%M %p",
            "%A, %B %d, %Y %H:%M",
            "%a, %b %d, %Y %I:%M %p",
            "%a, %b %d, %Y %H:%M",
        )
        for fmt in date_formats:
            try:
                return datetime.strptime(cleaned, fmt)
            except ValueError:
                continue
        return None

    def _normalize_team(self, value: Optional[str]) -> Optional[str]:
        if not value:
            return None

        raw = " ".join(value.split())
        if len(raw) < 3:
            return None

        normalized = normalize_team_name(raw)
        if normalized in self._VALID_TEAMS:
            return normalized
        return None

    def _extract_percentage(
        self, node: Dict[str, Any], candidate_keys: Iterable[str]
    ) -> Optional[Decimal]:
        values = self._extract_values(node, candidate_keys)
        for value in values:
            parsed = self._to_decimal(value)
            if parsed is not None:
                return parsed
        return None

    def _extract_datetime(
        self, node: Dict[str, Any], candidate_keys: Iterable[str]
    ) -> Optional[datetime]:
        values = self._extract_values(node, candidate_keys)
        for value in values:
            if isinstance(value, datetime):
                return value
            if not isinstance(value, str):
                continue
            raw = value.strip()
            if not raw:
                continue
            if raw.endswith("Z"):
                raw = raw.replace("Z", "+00:00")
            try:
                return datetime.fromisoformat(raw)
            except ValueError:
                continue
        return None

    def _extract_string(
        self, node: Dict[str, Any], candidate_keys: Iterable[str]
    ) -> Optional[str]:
        values = self._extract_values(node, candidate_keys)
        for value in values:
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None

    def _extract_object(
        self, node: Dict[str, Any], candidate_keys: Iterable[str]
    ) -> Optional[Dict[str, Any]]:
        candidate_norm = {self._normalize_key(key) for key in candidate_keys}
        for key, value in node.items():
            if self._normalize_key(key) in candidate_norm and isinstance(value, dict):
                return value
        return None

    def _extract_values(
        self, node: Dict[str, Any], candidate_keys: Iterable[str]
    ) -> List[Any]:
        candidate_norm = {self._normalize_key(key) for key in candidate_keys}
        values: List[Any] = []

        for obj in self._iter_dicts(node):
            for key, value in obj.items():
                if self._normalize_key(key) in candidate_norm:
                    values.append(value)
        return values

    def _iter_dicts(self, payload: Any) -> Iterator[Dict[str, Any]]:
        if isinstance(payload, dict):
            yield payload
            for value in payload.values():
                yield from self._iter_dicts(value)
        elif isinstance(payload, list):
            for item in payload:
                yield from self._iter_dicts(item)

    @staticmethod
    def _normalize_key(key: str) -> str:
        return re.sub(r"[^a-z0-9]", "", key.lower())

    @staticmethod
    def _to_decimal(value: Any) -> Optional[Decimal]:
        if value is None:
            return None
        if isinstance(value, Decimal):
            return value
        if isinstance(value, (int, float)):
            return Decimal(str(value))
        if isinstance(value, str):
            cleaned = value.replace("%", "").strip()
            if not cleaned:
                return None
            try:
                return Decimal(cleaned)
            except InvalidOperation:
                return None
        return None

    @staticmethod
    def _is_valid_pct(value: Decimal) -> bool:
        return Decimal("0") <= value <= Decimal("100")
