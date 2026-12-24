-- Префикс osm_key различает узлы, линии и отношения OSM.
SET search_path = project, public;
CREATE TABLE city_feature (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    osm_key text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('road','building','park','water','poi')),
    subtype text NOT NULL,
    name text,
    address text,
    geom geometry(Geometry,32636) NOT NULL CHECK (NOT ST_IsEmpty(geom) AND ST_IsValid(geom)),
    UNIQUE (kind, osm_key),
    CHECK (GeometryType(geom) = CASE kind WHEN 'road' THEN 'LINESTRING'
             WHEN 'poi' THEN 'POINT' ELSE 'MULTIPOLYGON' END)
);
CREATE INDEX city_feature_geom_gist ON city_feature USING gist(geom);
CREATE VIEW station_label AS
SELECT min(id) AS id, station, count(*) AS doors,
       ST_Centroid(ST_Collect(geom))::geometry(Point,32636) AS geom
FROM map_entrance GROUP BY station;
