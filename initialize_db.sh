#!/bin/bash
set -e

echo "Starting database initialization..."

# Wait a moment to ensure PostgreSQL is fully ready
sleep 5

echo "Creating app_user role..."
psql -h postgres -U postgres -d statdb -c "CREATE ROLE app_user WITH LOGIN PASSWORD 'your_app_user_password';"

echo "PostgreSQL is ready. Restoring database from dump..."

# Restore the database
if ! pg_restore -h postgres -U postgres -d statdb --verbose /database_dump.backup; then
    echo "Restore failed!"
    exit 1
fi

echo "Database restored successfully."

echo "Creating trigger functions..."

# Execute trigger function SQL
if ! psql -h postgres -U postgres -d statdb -f /trigger_function.sql; then
    echo "Failed to create trigger functions!"
    exit 1
fi

echo "Trigger functions created successfully."

echo "Creating triggers..."

# Execute create triggers SQL
if ! psql -h postgres -U postgres -d statdb -f /create_triggers.sql; then
    echo "Failed to create triggers!"
    exit 1
fi

echo "Triggers created successfully."

echo "Database initialization completed successfully."

