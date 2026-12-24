-- Повторная загрузка заменяет данные во всех семи таблицах.
SET search_path = project, public;
TRUNCATE walk, city_feature, door, district, metro.line_stop, metro.station, metro.line RESTART IDENTITY;

-- Исходные координаты GeoJSON в EPSG:4326.
INSERT INTO district (id, name, geom)
SELECT (item->'properties'->>'osm_id')::bigint,
       item->'properties'->>'name',
       ST_Transform(ST_GeomFromGeoJSON(item->'geometry'), 32636)
FROM jsonb_array_elements(
    pg_read_file('/work/data/districts.geojson')::jsonb->'features'
) AS item;

WITH src AS (
    SELECT item->'properties' AS p,
           ST_Transform(ST_GeomFromGeoJSON(item->'geometry'), 32636) AS geom
    FROM jsonb_array_elements(
        pg_read_file('/work/data/doors.geojson')::jsonb->'features'
    ) AS item
)
INSERT INTO door (id, district_id, name, ref, entrance, access, geom)
SELECT (p->>'osm_id')::bigint,
       (SELECT min(d.id) FROM district d WHERE ST_Covers(d.geom, s.geom)),
       p->>'name', p->>'ref', p->>'entrance', p->>'access', s.geom
FROM src s;

\i /work/scripts/network_load.sql

ANALYZE district;
ANALYZE door;
REFRESH MATERIALIZED VIEW coverage;
ANALYZE coverage;
\i /work/scripts/city_load.sql
\i /work/scripts/walk_load.sql
