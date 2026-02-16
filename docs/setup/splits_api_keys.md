# Splits Data API Setup

This guide explains how to obtain betting splits data (ticket % and handle %) for Crease Capital.

## Overview

Splits data shows the divergence between:
- **Tickets %**: Percentage of wagers (public sentiment)
- **Handle %**: Percentage of money bet (institutional/Sharp money)

This divergence is the core signal for detecting Reverse Line Movement (RLM).

---

## Option 1: Covers (covers.com) - RECOMMENDED FOR MVP

### Access Method

**Web scraping** - Covers displays splits publicly on their game pages.

### Data Available

- Ticket percentage (public betting)
- Handle percentage (money bet)
- Line movement history
- Consensus picks

### Setup

**No API key required!**

1. **Navigate to game pages**:
   ```
   https://www.covers.com/sport/hockey/nhl/odds
   ```

2. **Scraping approach**:
   ```python
   import httpx
   from bs4 import BeautifulSoup
   
   def scrape_covers(game_id):
       url = f"https://www.covers.com/sport/hockey/nhl/odds"
       response = httpx.get(url)
       soup = BeautifulSoup(response.text, 'html.parser')
       
       # Parse ticket/handle percentages
       # Note: Actual selectors depend on page structure
       tickets = soup.select_one('.tickets-pct').text
       handle = soup.select_one('.handle-pct').text
       
       return {
           'tickets_pct': float(tickets.replace('%', '')),
           'handle_pct': float(handle.replace('%', '')),
       }
   ```

### Rate Limits

- **Be respectful**: 1 request per 5-10 seconds
- **Use caching**: Store results to minimize repeated requests
- **Check robots.txt**: https://covers.com/robots.txt

### Legal Considerations

⚠️ **IMPORTANT**:

- Covers Terms of Service may prohibit scraping
- This approach is suitable for **development/MVP only**
- For production, you must:
  - Contact Covers for official data partnership, OR
  - Use a licensed data provider (see Option 2)

### Pros & Cons

**Pros**:
- Free
- No signup required
- Data is publicly visible

**Cons**:
- Legal gray area
- Fragile (page structure changes break scraper)
- No SLA or guarantees
- Could be blocked at any time

---

## Option 2: EV Analytics - RECOMMENDED FOR PRODUCTION

### Access Method

**Official API** - Requires subscription

### Website

https://ev-analytics.com

### Steps to Obtain Access

1. **Visit the website**: https://ev-analytics.com

2. **Request access**:
   - Click "Contact" or "Get Started"
   - Email: sales@ev-analytics.com
   - Mention: NHL betting splits API access

3. **Pricing**:
   - Typical range: $100-500/month
   - Depends on:
     - Number of sports
     - API call volume
     - Real-time vs delayed data
   
4. **What you'll receive**:
   - API key
   - Documentation
   - Rate limit details
   - Support contact

### API Details

**Base URL**: Provided with your account

**Authentication**: API key in header
```
Authorization: Bearer YOUR_API_KEY
```

**Example Request**:
```python
import httpx

def get_ev_analytics_splits(game_id):
    url = "https://api.ev-analytics.com/v1/splits"
    headers = {
        "Authorization": "Bearer YOUR_API_KEY"
    }
    params = {
        "sport": "nhl",
        "game_id": game_id
    }
    
    response = httpx.get(url, headers=headers, params=params)
    data = response.json()
    
    return {
        'tickets_pct': data['tickets_percentage'],
        'handle_pct': data['handle_percentage'],
        'timestamp': data['updated_at']
    }
```

### Rate Limits

- Varies by subscription tier
- Typical: 100-1,000 requests/minute
- Contact support for higher limits

### Data Quality

**Pros**:
- Official, licensed data
- Reliable and consistent
- Historical data available
- Customer support
- SLA guarantees

**Cons**:
- Monthly cost
- Setup time (business days)
- May require contract

---

## Option 3: Alternative Data Providers

### Sports Insights

**Website**: https://sportsinsights.com

**Data**: Betting trends and splits
**Pricing**: $$$ (enterprise)
**Best for**: Institutional clients

### Action Network

**Website**: https://actionnetwork.com

**Data**: Public betting percentages
**Pricing**: Free tier available, premium for API
**Best for**: Getting started, lower volume

### BetQL

**Website**: https://betql.co

**Data**: Line movement + public betting
**Pricing**: Subscription-based
**Best for**: Combined odds + splits

---

## Recommended Approach

### Phase 1: MVP (Current)

**Use Covers scraping**:
- Implement scraper in `src/ingestion/covers_scraper.py`
- Run `uv run scripts/ingest_splits.py` to enrich latest `line_snapshots`
- Run repeated dry-run checks with diagnostics to monitor consensus availability windows
- Cache results aggressively
- Monitor for failures
- Document legal limitations

**Environment variables**:
```bash
# .env
COVERS_ENABLED=true
COVERS_RATE_LIMIT_SECONDS=6  # seconds between requests
COVERS_TIMEOUT=30            # Covers request timeout
```

### Phase 2: Production (Before Week 6)

**Migrate to EV Analytics**:
- Sign up for account
- Implement client: `src/ingestion/ev_analytics.py`
- Dual-source mode (Covers as fallback)
- Update documentation

---

## Implementation Status

| Provider | Status | Priority |
|----------|--------|----------|
| Covers | ▶ In Progress | High (MVP) |
| EV Analytics | ☐ Not Started | High (Production) |
| Sports Insights | ☐ Not Started | Low |
| Action Network | ☐ Not Started | Low |

---

## Next Steps

1. **For immediate testing**: Run `uv run scripts/ingest_splits.py --dry-run --report-json artifacts/splits_run.json`
2. **For production**: Contact EV Analytics for pricing
3. **Long-term**: Evaluate ROI of paid data vs performance

## Pilot Reliability Commands

Use these during the 2-4 week validation loop:

```bash
# Track consensus/no-consensus and match coverage for one run
uv run scripts/ingest_splits.py --dry-run --report-json artifacts/splits_run.json

# Enforce minimum game match rate (example: 50%)
uv run scripts/ingest_splits.py --min-match-rate 50

# Quantify current enrichment coverage across latest moneyline rows
uv run scripts/report_split_coverage.py --days 7 --output artifacts/split_coverage.json
```

## Environment Configuration

Add to `.env`:

```bash
# Splits Data Sources
COVERS_ENABLED=true
EV_ANALYTICS_ENABLED=false
EV_ANALYTICS_API_KEY=  # Contact ev-analytics.com for key
```

## Related Documentation

- [API Keys Setup](./api_keys.md) - The Odds API configuration
- [Game Results](./game_results.md) - Automated results fetching
- [vision.md](../../vision.md) - Data lifecycle specification
