#!/bin/bash

set -e

DB_HOST="postgres"
DB_NAME="statdb"
DB_USER="postgres"

echo "Starting database initialization..."

# --- Step 1: Wait for PostgreSQL to be fully ready ---
# Use pg_isready to robustly wait for the database to accept connections
echo "Waiting for PostgreSQL to be ready..."
until pg_isready -h $DB_HOST -p 5432 -U $DB_USER;
do
  echo "PostgreSQL is unavailable - sleeping"
  sleep 2 # Increased sleep for more robust waiting
done
echo "PostgreSQL is up and running!"

# --- Step 2: Idempotency Check ---
# Check if the database has already been initialized by looking for the trigger function
# This prevents re-running the restore and trigger setup if the volume persists
if PGPASSWORD="$PGPASSWORD" psql -h $DB_HOST -U $DB_USER -d $DB_NAME -tAc "SELECT 1 FROM pg_proc WHERE proname = 'notify_vector_db_change'" | grep -q 1;
then
  echo "Database already initialized (notify_vector_db_change function found). Skipping restore and trigger setup."
  exit 0 # Exit successfully as initialization is already done
fi

echo "Database not initialized. Proceeding with restore and trigger setup."

# --- Step 3: Create app_user role (if it doesn't exist) ---
# Added check to prevent error if role already exists
echo "Creating app_user role if it doesn't exist..."
if ! PGPASSWORD="$PGPASSWORD" psql -h $DB_HOST -U $DB_USER -d $DB_NAME -c "DO \$\$ BEGIN IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'app_user') THEN CREATE ROLE app_user WITH LOGIN PASSWORD 'your_app_user_password'; END IF; END \$\$;"; then
    echo "Failed to create app_user role!"
    exit 1
fi

# --- Step 4: Restore the database dump ---
echo "Restoring database from dump..."
if ! pg_restore -h $DB_HOST -U $DB_USER -d $DB_NAME --verbose /database_dump.backup; then
    echo "Restore failed!"
    exit 1
fi
echo "Database restored successfully."

# --- Step 5: Create trigger functions ---
echo "Creating trigger functions..."
if ! PGPASSWORD="$PGPASSWORD" psql -h $DB_HOST -U $DB_USER -d $DB_NAME -f /trigger_function.sql; then
    echo "Failed to create trigger functions!"
    exit 1
fi
echo "Trigger functions created successfully."

# --- Step 6: Create triggers ---
echo "Creating triggers..."
if ! PGPASSWORD="$PGPASSWORD" psql -h $DB_HOST -U $DB_USER -d $DB_NAME -f /create_triggers.sql; then
    echo "Failed to create triggers!"
    exit 1
fi
echo "Triggers created successfully."

echo "Database initialization completed successfully."
