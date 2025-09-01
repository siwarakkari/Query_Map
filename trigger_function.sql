-- PostgreSQL trigger function to monitor text column changes and notify Python service
-- Works on INSERT, UPDATE, and DELETE operations

CREATE OR REPLACE FUNCTION notify_vector_db_change()
RETURNS TRIGGER AS $$
DECLARE
    col_name TEXT;
    old_value TEXT;
    new_value TEXT;
    notification_payload JSON;
    excluded_columns TEXT[] := ARRAY['shop_area', 'isic_desc'];
    column_info RECORD;
    primary_key_value TEXT;
    primary_key_column TEXT;
BEGIN
    -- Get the primary key column name for this table
    SELECT a.attname INTO primary_key_column
    FROM pg_index i
    JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
    WHERE i.indrelid = TG_RELID AND i.indisprimary
    LIMIT 1;

    -- Get primary key value based on operation
    IF TG_OP = 'DELETE' THEN
        EXECUTE format('SELECT ($1).%I::TEXT', primary_key_column) INTO primary_key_value USING OLD;
    ELSE
        EXECUTE format('SELECT ($1).%I::TEXT', primary_key_column) INTO primary_key_value USING NEW;
    END IF;

    -- Loop through all text columns in the table
    FOR column_info IN
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_name = TG_TABLE_NAME
        AND data_type IN ('text', 'character varying', 'character', 'varchar', 'char')
        AND column_name != ALL(excluded_columns)
    LOOP
        col_name := column_info.column_name;
        old_value := NULL;
        new_value := NULL;

        -- DELETE operation
        IF TG_OP = 'DELETE' THEN
            EXECUTE format('SELECT ($1).%I::TEXT', col_name) INTO old_value USING OLD;
            IF old_value IS NOT NULL AND trim(old_value) != '' AND NOT (old_value ~ '^[0-9]+\.?[0-9]*$') THEN
                notification_payload := json_build_object(
                    'operation', 'DELETE',
                    'table_name', TG_TABLE_NAME,
                    'column_name', col_name,
                    'primary_key_column', primary_key_column,
                    'primary_key_value', primary_key_value,
                    'old_value', old_value,
                    'new_value', NULL
                );
                PERFORM pg_notify('vector_db_update', notification_payload::TEXT);
            END IF;

        -- INSERT operation
        ELSIF TG_OP = 'INSERT' THEN
            EXECUTE format('SELECT ($1).%I::TEXT', col_name) INTO new_value USING NEW;
            IF new_value IS NOT NULL AND trim(new_value) != '' AND NOT (new_value ~ '^[0-9]+\.?[0-9]*$') THEN
                notification_payload := json_build_object(
                    'operation', 'INSERT',
                    'table_name', TG_TABLE_NAME,
                    'column_name', col_name,
                    'primary_key_column', primary_key_column,
                    'primary_key_value', primary_key_value,
                    'old_value', NULL,
                    'new_value', new_value
                );
                PERFORM pg_notify('vector_db_update', notification_payload::TEXT);
            END IF;

        -- UPDATE operation
        ELSIF TG_OP = 'UPDATE' THEN
            EXECUTE format('SELECT ($1).%I::TEXT', col_name) INTO old_value USING OLD;
            EXECUTE format('SELECT ($1).%I::TEXT', col_name) INTO new_value USING NEW;

            IF (old_value IS DISTINCT FROM new_value) THEN
                -- Remove old value
                IF old_value IS NOT NULL AND trim(old_value) != '' AND NOT (old_value ~ '^[0-9]+\.?[0-9]*$') THEN
                    notification_payload := json_build_object(
                        'operation', 'DELETE',
                        'table_name', TG_TABLE_NAME,
                        'column_name', col_name,
                        'primary_key_column', primary_key_column,
                        'primary_key_value', primary_key_value,
                        'old_value', old_value,
                        'new_value', NULL
                    );
                    PERFORM pg_notify('vector_db_update', notification_payload::TEXT);
                END IF;

                -- Add new value
                IF new_value IS NOT NULL AND trim(new_value) != '' AND NOT (new_value ~ '^[0-9]+\.?[0-9]*$') THEN
                    notification_payload := json_build_object(
                        'operation', 'INSERT',
                        'table_name', TG_TABLE_NAME,
                        'column_name', col_name,
                        'primary_key_column', primary_key_column,
                        'primary_key_value', primary_key_value,
                        'old_value', NULL,
                        'new_value', new_value
                    );
                    PERFORM pg_notify('vector_db_update', notification_payload::TEXT);
                END IF;
            END IF;
        END IF;
    END LOOP;

    -- Return the appropriate record
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    ELSE
        RETURN NEW;
    END IF;
END;
$$ LANGUAGE plpgsql;
