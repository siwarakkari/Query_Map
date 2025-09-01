-- Script to create triggers on the specified tables
-- This will create triggers for INSERT, UPDATE, and DELETE operations

-- Create trigger for commercial_license table
DROP TRIGGER IF EXISTS vector_db_trigger_commercial_license ON commercial_license;

CREATE TRIGGER vector_db_trigger_commercial_license
    AFTER INSERT OR UPDATE OR DELETE ON commercial_license
    FOR EACH ROW
    EXECUTE FUNCTION notify_vector_db_change();

-- Add more tables as needed by following the same pattern:
-- Example for additional tables:
/*
DROP TRIGGER IF EXISTS vector_db_trigger_your_table_name ON your_table_name;

CREATE TRIGGER vector_db_trigger_your_table_name
    AFTER INSERT OR UPDATE OR DELETE ON your_table_name
    FOR EACH ROW
    EXECUTE FUNCTION notify_vector_db_change();
*/

-- Verify triggers are created
SELECT 
    trigger_name,
    event_manipulation,
    event_object_table,
    action_timing,
    action_statement
FROM information_schema.triggers 
WHERE trigger_name LIKE 'vector_db_trigger_%'
ORDER BY event_object_table, event_manipulation;

