# API Keys and Credentials Setup

This guide explains how to obtain the necessary API keys and credentials for Crease Capital.

## Required Credentials

### 1. The Odds API Key

**Purpose**: Primary data source for NHL moneyline and puck line odds.

**Website**: https://the-odds-api.com

**Steps to Obtain**:

1. **Sign up for an account**:
   - Visit https://the-odds-api.com
   - Click "Get API Key"
   - Enter your email and create a password
   - Verify your email address

2. **Access your API key**:
   - Log in to the dashboard
   - Navigate to "Account" or "API Keys"
   - Copy the API key (starts with letters/numbers, ~32 characters)

3. **Pricing tiers**:
   - **Free**: 500 requests/month (sufficient for testing)
   - **Starter**: $29/month, 10,000 requests/month
   - **Pro**: $99/month, 100,000 requests/month
   
   For NHL markets polling every 30 minutes:
   - ~48 requests/day × 30 days = ~1,440 requests/month
   - Free tier is sufficient for development
   - Production requires Starter tier or higher

4. **Configure in `.env`**:
   ```bash
   ODDS_API_KEY=your_api_key_here
   ```

**Rate Limits**:
- Free tier: 500 requests/month
- Rate limit headers returned with every request:
  - `x-requests-remaining`: Requests left in current period
  - `x-requests-used`: Requests used in current period

**Documentation**: https://the-odds-api.com/liveapi/guides/v4/#overview

---

### 2. Betting Splits Data (Covers, EV Analytics)

**Purpose**: Public betting percentages (tickets vs handle) for Reverse Line Movement detection.

#### Option A: Covers (covers.com)

**Access**: Public website (scraping)

**Approach**:
- Data is publicly visible on game pages
- Requires web scraping (respect robots.txt)
- Rate limit: Be conservative (1 request every 5-10 seconds)

**Data Available**:
- Ticket percentage (public betting)
- Handle percentage (money bet)
- Line movement history

**Legal Note**: Check Covers Terms of Service before scraping. Consider contacting them for API access.

#### Option B: EV Analytics

**Access**: https://ev-analytics.com

**Approach**:
- May require partnership or subscription
- Contact via website for API access
- Provides structured betting splits data

**Recommendation**: Start with Covers public data for development. Evaluate EV Analytics for production if Covers proves unreliable.

---

### 3. PostgreSQL Credentials

**Purpose**: Database for storing line snapshots and analysis results.

**Local Development**:

When using Docker Compose (recommended):
```bash
POSTGRES_DB=crease_capital
POSTGRES_USER=postgres
POSTGRES_PASSWORD=choose_a_secure_password
POSTGRES_HOST=db          # 'db' is the service name in docker-compose
POSTGRES_PORT=5432
```

When running Postgres locally:
```bash
POSTGRES_DB=crease_capital
POSTGRES_USER=postgres
POSTGRES_PASSWORD=your_local_password
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
```

**Security Notes**:
- Never commit credentials to git
- Use strong passwords in production
- Consider using a secrets manager (AWS Secrets Manager, HashiCorp Vault) for production

---

## Validation Checklist

After obtaining all credentials:

- [ ] Added `ODDS_API_KEY` to `.env`
- [ ] Generated secure `POSTGRES_PASSWORD`
- [ ] Verified database credentials match Docker Compose config
- [ ] Tested The Odds API key (see `docs/setup/database.md` for test command)
- [ ] Confirmed database is accessible locally

## Troubleshooting

### API Key Issues

**"Invalid API key" error**:
- Verify key is copied completely (no extra spaces)
- Check you're using the correct region endpoint
- Ensure key is active in The Odds API dashboard

**Rate limit exceeded**:
- Check `x-requests-remaining` header in responses
- Upgrade plan or reduce polling frequency
- Implement request caching to reduce calls

### Database Connection Issues

**"Connection refused"**:
- Verify Postgres container is running: `docker-compose ps`
- Check `POSTGRES_HOST` matches service name in docker-compose
- Ensure port 5432 is not blocked by firewall

**"Password authentication failed"**:
- Verify password in `.env` matches Docker Compose config
- Check for special characters that might need escaping

---

## Next Steps

1. Obtain The Odds API key
2. Configure `.env` file
3. Start database: `docker-compose up -d db`
4. Run first ingestion: `uv run scripts/ingest_odds.py`

See `docs/setup/database.md` for database setup instructions.
