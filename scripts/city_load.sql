SET search_path = project, public;
CREATE TEMP TABLE city_import (
    osm_key text, kind text, subtype text, name text, address text, shape text
) ON COMMIT DROP;
COPY city_import FROM PROGRAM 'gzip -dc /work/data/city.csv.gz' WITH (FORMAT csv);
INSERT INTO city_feature(osm_key, kind, subtype, name, address, geom)
SELECT osm_key, kind, subtype, name, address,
       ST_Transform(ST_GeomFromGeoJSON(shape), 32636)
FROM city_import;
ANALYZE city_feature;
