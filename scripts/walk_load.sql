SET search_path = project, public;
CREATE TEMP TABLE walk_import (osm_key text PRIMARY KEY, door_id bigint, shape text) ON COMMIT DROP;
COPY walk_import FROM PROGRAM 'gzip -dc /work/data/walk.csv.gz' WITH (FORMAT csv);
INSERT INTO walk(feature_id, door_id, geom)
SELECT c.id, r.door_id, ST_GeomFromText(r.shape,32636)
FROM walk_import r LEFT JOIN city_feature c ON c.kind='poi' AND c.osm_key=r.osm_key;
ANALYZE walk;
