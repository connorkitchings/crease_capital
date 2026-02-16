# Game Results Automation

This document outlines options for automatically retrieving NHL game results for backtesting.

## Overview

To evaluate signal performance, we need to know:
- Which team won each game
- Final scores
- Game completion status

## Recommended Approach: NHL API

### NHL Stats API (Free)

**Endpoint**: `https://api.nhle.com/stats/rest/en/game`

**Pros**:
- Free, no API key required
- Official NHL data
- Comprehensive coverage

**Cons**:
- Rate limits (be respectful)
- Slightly complex query structure

**Example**:
```python
import httpx
from datetime import datetime

def get_game_results(start_date: str, end_date: str):
    """Fetch game results from NHL API."""
    url = "https://api.nhle.com/stats/rest/en/game"
    params = {
        "cayenneExp": f"gameDate>='{start_date}' and gameDate<='{end_date}'"
    }
    
    response = httpx.get(url, params=params)
    data = response.json()
    
    results = []
    for game in data.get('data', []):
        results.append({
            'game_id': game['id'],
            'game_date': game['gameDate'],
            'home_team': game['homeTeam']['name']['default'],
            'away_team': game['awayTeam']['name']['default'],
            'home_score': game['homeTeam']['score'],
            'away_score': game['awayTeam']['score'],
            'winner': 'home' if game['homeTeam']['score'] > game['awayTeam']['score'] else 'away',
            'status': game['gameState'],  # 'OFF' = finished
        })
    
    return results
```

**Implementation Status**: ✅ Implemented in `src/ingestion/nhl_api.py` and `scripts/fetch_results.py`

---

## Alternative Options

### Option 1: The Odds API (Historical)

**Pros**:
- Already integrated
- Consistent with odds data

**Cons**:
- Requires additional endpoint
- May have delays

**Implementation**: Use `/v4/sports/{sport}/scores` endpoint

### Option 2: SportsRadar

**Website**: https://sportsradar.com

**Pros**:
- Industry standard
- Real-time updates
- Rich data

**Cons**:
- Paid service ($500+/month for NHL)
- Complex API

**Best for**: Production systems with budget

### Option 3: ESPN API (Unofficial)

**Endpoint**: `https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard`

**Pros**:
- Free
- Simple REST API
- Good coverage

**Cons**:
- Unofficial/undocumented
- May change without notice
- Not suitable for production

**Example**:
```python
def get_espn_results(date: str):
    """Fetch scores from ESPN (unofficial)."""
    url = f"https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard"
    params = {"dates": date.replace('-', '')}
    
    response = httpx.get(url, params=params)
    data = response.json()
    
    results = []
    for event in data.get('events', []):
        game = event['competitions'][0]
        home = game['competitors'][0]  # Assuming home is first
        away = game['competitors'][1]
        
        results.append({
            'game_id': event['id'],
            'home_team': home['team']['name'],
            'away_team': away['team']['name'],
            'home_score': int(home['score']),
            'away_score': int(away['score']),
            'winner': 'home' if int(home['score']) > int(away['score']) else 'away',
            'status': event['status']['type']['state'],  # 'post' = finished
        })
    
    return results
```

---

## Implementation Plan

### Phase 1: NHL API Integration (Recommended)

**Tasks**:
1. Create `src/ingestion/game_results.py`
2. Implement NHL API client
3. Map API team names to our naming convention
4. Create `game_results` table
5. Add migration
6. Test with historical data

**Estimated Time**: 1-2 hours

### Phase 2: Automated Updates

**Tasks**:
1. Create `scripts/fetch_results.py`
2. Run after games complete (daily at 2 AM)
3. Update backtest script to use results
4. Calculate hit rate and ROI

**Estimated Time**: 1 hour

---

## Database Schema

```sql
CREATE TABLE game_results (
    id SERIAL PRIMARY KEY,
    game_id VARCHAR(64) NOT NULL UNIQUE,
    game_date TIMESTAMP NOT NULL,
    home_team VARCHAR(64) NOT NULL,
    away_team VARCHAR(64) NOT NULL,
    home_score INTEGER NOT NULL,
    away_score INTEGER NOT NULL,
    winner VARCHAR(10) NOT NULL,  -- 'home' or 'away'
    status VARCHAR(20) NOT NULL,  -- 'finished', 'in_progress', etc.
    source VARCHAR(64) NOT NULL DEFAULT 'nhl_api',
    fetched_at TIMESTAMP NOT NULL DEFAULT NOW(),
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_game_results_date ON game_results(game_date);
CREATE INDEX idx_game_results_game ON game_results(game_id);
```

---

## Team Name Mapping

Critical: Ensure API team names match our `line_snapshots` team names.

**Example Mappings**:
```python
TEAM_NAME_MAP = {
    # NHL API name -> Our name
    "Montréal Canadiens": "Montreal Canadiens",
    "St. Louis Blues": "St Louis Blues",
    # ... etc
}
```

---

## Rate Limiting

**NHL API**:
- No explicit limits documented
- Be respectful: 1 request per second max
- Cache results to avoid redundant calls

**Best Practice**:
```python
import time

def fetch_with_retry(url, params, max_retries=3):
    for attempt in range(max_retries):
        try:
            response = httpx.get(url, params=params)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 429:
                time.sleep(2 ** attempt)  # Exponential backoff
            else:
                raise
    raise Exception("Max retries exceeded")
```

---

## Next Steps

1. **Immediate**: Document this plan and proceed with Week 3
2. **Before Week 4**: Continue running NHL API fetch on daily schedule
3. **Before Week 5**: Automated daily results fetching

**Note**: Current backtesting shows signal frequency without outcome validation. This is acceptable for MVP - we can add results integration later.
