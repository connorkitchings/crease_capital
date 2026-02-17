#!/bin/bash
# Script to clear the database and start fresh

# Usage:
#   ./scripts/reset_database.sh
#   ./scripts/reset_database.sh --migrate

set -e

echo "🗑️  Clearing database..."

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo "Error: Docker is not running. Start Docker first."
    exit 1
fi

# Stop database container
echo "Stopping database container..."
docker-compose stop db

# Remove volume to clear data
echo "Removing volume to clear all data..."
docker-compose down -v

# Start fresh database
echo "Starting fresh database..."
docker-compose up -d db

# Wait for database to be ready
echo "Waiting for database to be ready..."
sleep 5

# Run migrations
if [ "$1" == "--migrate" ]; then
    echo "Running migrations..."
    uv run alembic upgrade head
else
    echo "Skipping migrations (use --migrate flag to run)"
fi

echo "✅ Database cleared and ready!"
echo ""
echo "To verify connection:"
echo "  docker-compose exec db psql -U postgres -d crease_capital -c 'SELECT COUNT(*) FROM line_snapshots;'"
