\set ON_ERROR_STOP on
BEGIN;
\i /work/project_schema.sql
\i /work/scripts/city_schema.sql
\i /work/scripts/walk_schema.sql
\i /work/load.sql
CREATE ROLE reader LOGIN PASSWORD 'map-demo';
GRANT USAGE ON SCHEMA project TO reader;
GRANT SELECT ON ALL TABLES IN SCHEMA project TO reader;
GRANT USAGE ON SCHEMA metro TO reader;
GRANT SELECT ON ALL TABLES IN SCHEMA metro TO reader;
COMMIT;
