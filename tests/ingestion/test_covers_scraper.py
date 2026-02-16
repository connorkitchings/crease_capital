import sys
from decimal import Decimal
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.ingestion.config import settings
from src.ingestion.covers_scraper import CoversScraper


def test_parse_splits_from_next_data_payload():
    html = """
    <html>
      <body>
        <script id="__NEXT_DATA__" type="application/json">
          {
            "props": {
              "pageProps": {
                "games": [
                  {
                    "id": "game-001",
                    "commenceTime": "2026-02-16T00:00:00Z",
                    "homeTeam": {"name": "Boston Bruins"},
                    "awayTeam": {"name": "NY Rangers"},
                    "homeTicketsPct": 38,
                    "homeHandlePct": 61,
                    "awayTicketsPct": 62,
                    "awayHandlePct": 39
                  }
                ]
              }
            }
          }
        </script>
      </body>
    </html>
    """

    scraper = CoversScraper()
    splits = scraper.parse_splits_from_html(html)

    assert len(splits) == 1
    split = splits[0]
    assert split.home_team == "Boston Bruins"
    assert split.away_team == "New York Rangers"
    assert split.home_tickets_pct == Decimal("38")
    assert split.home_handle_pct == Decimal("61")
    assert split.away_tickets_pct == Decimal("62")
    assert split.away_handle_pct == Decimal("39")


def test_parse_splits_infers_away_side_percentages():
    html = """
    <script id="__NEXT_DATA__" type="application/json">
      {
        "props": {
          "pageProps": {
            "games": [
              {
                "homeTeam": {"name": "Toronto Maple Leafs"},
                "awayTeam": {"name": "Montreal Canadiens"},
                "homeTicketsPct": "42%",
                "homeHandlePct": "55%"
              }
            ]
          }
        }
      }
    </script>
    """

    scraper = CoversScraper()
    splits = scraper.parse_splits_from_html(html)

    assert len(splits) == 1
    split = splits[0]
    assert split.home_tickets_pct == Decimal("42")
    assert split.away_tickets_pct == Decimal("58")
    assert split.home_handle_pct == Decimal("55")
    assert split.away_handle_pct == Decimal("45")


def test_parse_splits_returns_empty_when_next_data_missing():
    scraper = CoversScraper()
    assert scraper.parse_splits_from_html("<html><body>No data</body></html>") == []


def test_parse_matchup_references_from_html_extracts_game_ids_and_teams():
    html = """
    <article id="nhl-361405">
      <strong>NY Rangers @ Boston Bruins</strong>
    </article>
    <article id="nhl-361406">
      <strong>Montreal Canadiens @ Toronto Maple Leafs</strong>
    </article>
    """

    scraper = CoversScraper()
    refs = scraper.parse_matchup_references_from_html(html)

    assert len(refs) == 2
    assert refs[0].game_id == "361405"
    assert refs[0].away_team == "New York Rangers"
    assert refs[0].home_team == "Boston Bruins"
    assert refs[1].game_id == "361406"
    assert refs[1].away_team == "Montreal Canadiens"
    assert refs[1].home_team == "Toronto Maple Leafs"


def test_parse_consensus_detail_from_html_parses_tickets_handle_date_and_source():
    html = """
    <div class="covers-CoversConsensus-detailsVisitorLogo">
      <span>39%</span><span style="display:none">41%</span>
    </div>
    <div class="covers-CoversConsensus-detailsHomeLogo">
      <span>61%</span><span style="display:none">59%</span>
    </div>
    <div class="covers-CoversConsensus-detailsGameDate">
      Monday, February 16, 2026<br>- Monday, February 16, 2026 07:00 PM
    </div>
    <input id="CompetitionId" value="e2ee1872-aca1-4cdb-a429-b31c0115ba43" />
    """

    scraper = CoversScraper()
    split = scraper.parse_consensus_detail_from_html(
        html,
        home_team="Boston Bruins",
        away_team="New York Rangers",
        fallback_source_ref="gameId=361405",
    )

    assert split is not None
    assert split.home_tickets_pct == Decimal("61")
    assert split.home_handle_pct == Decimal("59")
    assert split.away_tickets_pct == Decimal("39")
    assert split.away_handle_pct == Decimal("41")
    assert split.source_ref == "e2ee1872-aca1-4cdb-a429-b31c0115ba43"
    assert split.game_date is not None
    assert split.game_date.year == 2026
    assert split.game_date.month == 2
    assert split.game_date.day == 16


def test_parse_consensus_detail_returns_none_for_no_consensus_message():
    html = """
    <div class="covers-CoversConsensus-detailsVisitorLogo"><span>0%</span></div>
    <div class="covers-CoversConsensus-detailsHomeLogo"><span>0%</span></div>
    <p>No Consensus data was available for this competition.</p>
    """

    scraper = CoversScraper()
    split = scraper.parse_consensus_detail_from_html(
        html,
        home_team="Boston Bruins",
        away_team="New York Rangers",
        fallback_source_ref="gameId=361405",
    )
    assert split is None


def test_get_game_splits_falls_back_to_matchups_consensus(monkeypatch):
    class FakeResponse:
        def __init__(self, text: str, status_code: int = 200):
            self.text = text
            self.status_code = status_code
            self.request = httpx.Request("GET", "https://example.com")

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise httpx.HTTPStatusError(
                    "request failed",
                    request=self.request,
                    response=httpx.Response(self.status_code, request=self.request),
                )

    class FakeClient:
        def get(self, url, params=None):
            if url == CoversScraper.COVERS_ODDS_URL:
                return FakeResponse("<html><body>No next data payload</body></html>")
            if url == CoversScraper.COVERS_MATCHUPS_URL:
                return FakeResponse(
                    """
                    <article id="nhl-361405">
                      <strong>NY Rangers @ Boston Bruins</strong>
                    </article>
                    """
                )
            if url == CoversScraper.COVERS_CONSENSUS_DETAILS_URL and params == {
                "gameId": "361405"
            }:
                return FakeResponse(
                    """
                    <div class="covers-CoversConsensus-detailsVisitorLogo">
                      <span>39%</span><span style="display:none">41%</span>
                    </div>
                    <div class="covers-CoversConsensus-detailsHomeLogo">
                      <span>61%</span><span style="display:none">59%</span>
                    </div>
                    <input id="CompetitionId"
                           value="e2ee1872-aca1-4cdb-a429-b31c0115ba43" />
                    """
                )
            raise AssertionError(f"Unexpected request: url={url}, params={params}")

    scraper = CoversScraper()
    scraper.client = FakeClient()
    monkeypatch.setattr(settings, "covers_rate_limit_seconds", 0, raising=False)

    splits = scraper.get_game_splits()

    assert len(splits) == 1
    split = splits[0]
    assert split.home_team == "Boston Bruins"
    assert split.away_team == "New York Rangers"
    assert split.home_tickets_pct == Decimal("61")
    assert split.away_tickets_pct == Decimal("39")
    assert split.home_handle_pct == Decimal("59")
    assert split.away_handle_pct == Decimal("41")
    assert split.source_ref == "e2ee1872-aca1-4cdb-a429-b31c0115ba43"


def test_get_game_splits_with_diagnostics_reports_next_data_source():
    html = """
    <html>
      <body>
        <script id="__NEXT_DATA__" type="application/json">
          {
            "props": {
              "pageProps": {
                "games": [
                  {
                    "id": "game-001",
                    "homeTeam": {"name": "Boston Bruins"},
                    "awayTeam": {"name": "NY Rangers"},
                    "homeTicketsPct": 38,
                    "homeHandlePct": 61,
                    "awayTicketsPct": 62,
                    "awayHandlePct": 39
                  }
                ]
              }
            }
          }
        </script>
      </body>
    </html>
    """

    class FakeResponse:
        def __init__(self, text: str):
            self.text = text

        def raise_for_status(self) -> None:
            return None

    class FakeClient:
        def get(self, url, params=None):
            assert url == CoversScraper.COVERS_ODDS_URL
            return FakeResponse(html)

    scraper = CoversScraper()
    scraper.client = FakeClient()

    splits, diagnostics = scraper.get_game_splits_with_diagnostics()

    assert len(splits) == 1
    assert diagnostics.source == "next_data"
    assert diagnostics.next_data_splits == 1
    assert diagnostics.matchup_refs_found == 0
    assert diagnostics.no_consensus_pages == 0


def test_get_game_splits_with_diagnostics_tracks_no_consensus_pages(monkeypatch):
    class FakeResponse:
        def __init__(self, text: str, status_code: int = 200):
            self.text = text
            self.status_code = status_code
            self.request = httpx.Request("GET", "https://example.com")

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                raise httpx.HTTPStatusError(
                    "request failed",
                    request=self.request,
                    response=httpx.Response(self.status_code, request=self.request),
                )

    class FakeClient:
        def get(self, url, params=None):
            if url == CoversScraper.COVERS_ODDS_URL:
                return FakeResponse("<html><body>No next data payload</body></html>")
            if url == CoversScraper.COVERS_MATCHUPS_URL:
                return FakeResponse(
                    """
                    <article id="nhl-361405">
                      <strong>NY Rangers @ Boston Bruins</strong>
                    </article>
                    """
                )
            if url == CoversScraper.COVERS_CONSENSUS_DETAILS_URL and params == {
                "gameId": "361405"
            }:
                return FakeResponse(
                    """
                    <div class="covers-CoversConsensus-detailsVisitorLogo">
                      <span>0%</span>
                    </div>
                    <div class="covers-CoversConsensus-detailsHomeLogo">
                      <span>0%</span>
                    </div>
                    <p>No Consensus data was available for this competition.</p>
                    """
                )
            raise AssertionError(f"Unexpected request: url={url}, params={params}")

    scraper = CoversScraper()
    scraper.client = FakeClient()
    monkeypatch.setattr(settings, "covers_rate_limit_seconds", 0, raising=False)

    splits, diagnostics = scraper.get_game_splits_with_diagnostics()

    assert splits == []
    assert diagnostics.source == "matchups_fallback"
    assert diagnostics.matchup_refs_found == 1
    assert diagnostics.consensus_pages_fetched == 1
    assert diagnostics.no_consensus_pages == 1
    assert diagnostics.consensus_splits_parsed == 0
