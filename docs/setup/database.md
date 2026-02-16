# Database Setup Guide

This guide explains how to set up and manage the PostgreSQL database for Crease Capital.

## Quick Start

### 1. Start the Database

Using Docker Compose (recommended):

```bash
# Start Postgres
docker-compose up -d db

# Check status
docker-compose ps

# View logs
docker-compose logs -f db
```

### 2. Configure Environment Variables

Create `.env` file:

```bash
POSTGRES_DB=crease_capital
POSTGRES_USER=postgres
POSTGRES_PASSWORD=choose_a_secure_password
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
```

### 3. Run Migrations

```bash
# Create database schema
uv run alembic upgrade head
```

### 4. Verify Connection

```bash
# Test Python connection
uv run python -c "
from src.database.connection import get_db_session
from src.database.models import LineSnapshot

with get_db_session() as session:
    count = session.query(LineSnapshot).count()
    print(f'Connected! Table exists with {count} records')
"
```

---

## Database Architecture

### Tables

#### `line_snapshots`

Stores snapshots of betting lines from various sources.

**Key Fields**:
- `game_id`: Unique identifier for the game
- `market_type`: Type of bet (`moneyline`, `puck_line`, `total`)
- `outcome_type`: Which side (`home`, `away`, `over`, `under`)
- `current_line`: Current odds in American format (-110, +150)
- `tickets_pct`: Percentage of public tickets (0-100)
- `handle_pct`: Percentage of money bet (0-100)
- `source`: Data source (`odds_api`, `covers`, `ev_analytics`)
- `validation_status`: Track validation state

**Indexes**:
- `ix_line_snapshots_game_id`: Fast game lookups
- `ix_line_snapshots_game_market_time`: Time-series queries
- `ix_line_snapshots_splits`: RLM analysis queries

---

## Migration Workflow

### Creating a New Migration

After modifying `src/database/models.py`:

```bash
# Auto-generate migration from model changes
uv run alembic revision --autogenerate -m "description"

# Review generated migration in migrations/versions/
# Edit if needed, then apply:
uv run alembic upgrade head
```

### Common Migration Commands

```bash
# Apply all pending migrations
uv run alembic upgrade head

# Rollback one migration
uv run alembic downgrade -1

# Rollback to specific revision
uv run alembic downgrade <revision_id>

# View current revision
uv run alembic current

# View migration history
uv run alembic history
```

---

## Development Tools

### pgAdmin (Optional)

Web-based database management:

```bash
# Start with pgAdmin
docker-compose --profile admin up -d

# Access at http://localhost:5050
# Login: admin@creasecapital.local / admin
```

Configure connection:
- Host: `db` (container name)
- Port: `5432`
- Database: `crease_capital`
- User: `postgres`

### Direct psql Access

```bash
# Connect to running container
docker exec -it crease_capital_db psql -U postgres -d crease_capital

# Common queries
\dt                          # List tables
\d line_snapshots           # Describe table
SELECT COUNT(*) FROM line_snapshots;
```

---

## Troubleshooting

### Connection Refused

**Problem**: Cannot connect to database

**Solutions**:
1. Verify container is running: `docker-compose ps`
2. Check logs: `docker-compose logs db`
3. Verify `.env` settings match docker-compose
4. Ensure port 5432 is not in use: `lsof -i :5432`

### Migration Failures

**Problem**: Migration fails to apply

**Solutions**:
1. Check database is accessible
2. Review migration file for errors
3. Check for existing data conflicts
4. Consider manual intervention for production

### Data Reset (Development Only)

```bash
# WARNING: This deletes all data!
docker-compose down -v
docker-compose up -d db
uv run alembic upgrade head
```

---

## Production Considerations

### Security

- Use strong passwords
- Restrict network access
- Enable SSL/TLS
- Use secrets manager for credentials
- Regular backups

### Performance

- Monitor slow queries
- Add indexes as needed
- Consider partitioning for large tables
- Connection pooling (PgBouncer)

### Backups

```bash
# Create backup
docker exec crease_capital_db pg_dump -U postgres crease_capital > backup.sql

# Restore backup
docker exec -i crease_capital_db psql -U postgres -d crease_capital < backup.sql
```

---

## Schema Reference

See `docs/data/line_snapshots_schema.md` for complete field documentation.

## Next Steps

1. [Set up API keys](api_keys.md)
2. [Run first ingestion](../../scripts/ingest_odds.py)
3. [Review validation rules](../data/validation.md)
