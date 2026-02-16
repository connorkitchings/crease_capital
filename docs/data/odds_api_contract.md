# The Odds API Contract

Field mapping between The Odds API v4 and Crease Capital internal schema.

## API Overview

**Base URL**: `https://api.the-odds-api.com/v4`  
**Documentation**: https://the-odds-api.com/liveapi/guides/v4/  
**Authentication**: API key via query parameter

## Endpoint: Get Odds

```
GET /sports/{sport}/odds
```

### Request Parameters

| Parameter | Required | Default | Description |
|-----------|----------|---------|-------------|
| `apiKey` | Yes | - | Your API key |
| `regions` | Yes | - | Comma-separated regions (us, uk, eu, au) |
| `markets` | Yes | - | Comma-separated markets (h2h, spreads, totals) |
| `oddsFormat` | No | decimal | `decimal` or `american` |
| `dateFormat` | No | iso | `iso` or `unix` |

### Our Configuration

```python
sport = "icehockey_nhl"
regions = "us"
markets = "h2h,spreads"
oddsFormat = "american"
```

## Response Schema

```json
[
  {
    "id": "abc123",
    "sport_key": "icehockey_nhl",
    "sport_title": "NHL",
    "commence_time": "2026-02-16T19:00:00Z",
    "home_team": "New York Rangers",
    "away_team": "Boston Bruins",
    "bookmakers": [
      {
        "key": "draftkings",
        "title": "DraftKings",
        "last_update": "2026-02-16T18:30:00Z",
        "markets": [
          {
            "key": "h2h",
            "last_update": "2026-02-16T18:30:00Z",
            "outcomes": [
              {
                "name": "New York Rangers",
                "price": -110
              },
              {
                "name": "Boston Bruins",
                "price": -110
              }
            ]
          }
        ]
      }
    ]
  }
]
```

## Field Mappings

### Event Level

| Odds API Field | Internal Field | Transform |
|----------------|----------------|-----------|
| `id` | `game_id` | Direct mapping |
| `sport_key` | - | Filtered (must be `icehockey_nhl`) |
| `sport_title` | - | Ignored |
| `commence_time` | `game_date` | ISO 8601 → Python datetime |
| `home_team` | `home_team` | Direct mapping |
| `away_team` | `away_team` | Direct mapping |

### Bookmaker Level

| Odds API Field | Internal Field | Transform |
|----------------|----------------|-----------|
| `key` | `source` (prefixed) | `"odds_api:{bookmaker_key}"` |
| `title` | - | Ignored |
| `last_update` | - | Ignored (use snapshot timestamp) |

### Market Level

| Odds API Key | Internal market_type | Notes |
|--------------|---------------------|-------|
| `h2h` | `moneyline` | Head-to-head / moneyline |
| `spreads` | `puck_line` | Puck line in NHL |
| `totals` | `total` | Over/under |

### Outcome Level

| Odds API Field | Internal Field | Transform |
|----------------|----------------|-----------|
| `name` | `outcome_type` | Mapped to `home`/`away`/`over`/`under` |
| `price` | `current_line` | Direct mapping (American odds) |
| `point` | `current_line` | For spreads/totals (if applicable) |

## Outcome Type Mapping

The `name` field contains the team name or "Over"/"Under". We map it:

```python
if name == home_team:
    outcome_type = "home"
elif name == away_team:
    outcome_type = "away"
elif name.lower() == "over":
    outcome_type = "over"
elif name.lower() == "under":
    outcome_type = "under"
```

## Market-Specific Notes

### Moneyline (h2h)

- Two outcomes: home team, away team
- `price` contains American odds
- No `point` field

Example:
```json
{
  "key": "h2h",
  "outcomes": [
    {"name": "Rangers", "price": -150},
    {"name": "Bruins", "price": +130}
  ]
}
```

### Puck Line (spreads)

- Two outcomes with spread value
- `price` contains odds
- `point` contains spread (typically +/- 1.5)

Example:
```json
{
  "key": "spreads",
  "outcomes": [
    {"name": "Rangers", "price": +180, "point": 1.5},
    {"name": "Bruins", "price": -220, "point": -1.5}
  ]
}
```

### Totals

- Two outcomes: Over, Under
- `price` contains odds
- `point` contains total line

Example:
```json
{
  "key": "totals",
  "outcomes": [
    {"name": "Over", "price": -110, "point": 6.5},
    {"name": "Under", "price": -110, "point": 6.5}
  ]
}
```

## Rate Limits

### Response Headers

| Header | Description |
|--------|-------------|
| `x-requests-remaining` | Requests left in current period |
| `x-requests-used` | Requests used in current period |

### Tiers

| Tier | Requests/Month | Price |
|------|---------------|-------|
| Free | 500 | $0 |
| Starter | 10,000 | $29 |
| Pro | 100,000 | $99 |

### Our Usage

- 30-minute polling = 48 requests/day
- ~1,440 requests/month
- Free tier sufficient for development
- Production needs Starter tier

## Error Responses

### 401 Unauthorized
```json
{
  "message": "Invalid apiKey"
}
```

### 429 Too Many Requests
```json
{
  "message": "Rate limit exceeded"
}
```

### 422 Unprocessable Entity
```json
{
  "message": "Invalid parameter"
}
```

## Data Quality Notes

### Gaps and Limitations

1. **No Historical Data**: API returns current odds only
2. **No Opening Lines**: Would need separate historical API
3. **No Betting Splits**: Need separate data source (Covers, EV Analytics)
4. **Bookmaker Variation**: Different bookmakers may have different lines

### Validation Rules

We validate:
- Moneyline between -1000 and +1000
- Puck line between -5 and +5
- Timestamps recent (within 1 hour)
- Game IDs valid format
- Team names present and distinct

## Related Documentation

- [The Odds API Docs](https://the-odds-api.com/liveapi/guides/v4/)
- [API Keys Setup](../../setup/api_keys.md)
- [line_snapshots_schema.md](line_snapshots_schema.md)
