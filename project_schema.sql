-- UTM 36N (EPSG:32636), расстояния в метрах.
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA project;
SET search_path = project, public;

-- Одна станция может относиться к нескольким линиям.
CREATE SCHEMA metro;
CREATE TABLE metro.line (
    id smallint PRIMARY KEY CHECK (id > 0),
    osm_id bigint NOT NULL UNIQUE,
    name text NOT NULL UNIQUE,
    colour text NOT NULL
);
CREATE TABLE metro.station (
    id bigint PRIMARY KEY CHECK (id > 0),
    name text NOT NULL UNIQUE,
    transfer_id bigint CHECK (transfer_id > 0)
);
COMMENT ON COLUMN metro.station.transfer_id IS
    'Общее отношение OSM stop_area_group для пересадки между линиями метро';
CREATE INDEX station_transfer_idx ON metro.station(transfer_id);
CREATE TABLE metro.line_stop (
    line_id smallint REFERENCES metro.line(id),
    station_id bigint REFERENCES metro.station(id),
    seq smallint NOT NULL CHECK (seq > 0),
    PRIMARY KEY (line_id, station_id),
    UNIQUE (line_id, seq)
);
CREATE INDEX line_stop_station_idx ON metro.line_stop(station_id);

CREATE TABLE district (
    id bigint PRIMARY KEY CHECK (id > 0),
    name text NOT NULL UNIQUE CHECK (btrim(name) <> ''),
    geom geometry(MultiPolygon, 32636) NOT NULL
        CHECK (ST_IsValid(geom) AND NOT ST_IsEmpty(geom) AND ST_Area(geom) > 0)
);

CREATE TABLE door (
    id bigint PRIMARY KEY CHECK (id > 0),
    district_id bigint REFERENCES district(id),
    name text CHECK (btrim(name) <> ''),
    ref text,
    entrance text CHECK (entrance IN ('yes', 'entrance', 'exit')),
    access text CHECK (access IN ('no', 'customers')),
    geom geometry(Point, 32636) NOT NULL
        CHECK (ST_IsValid(geom) AND NOT ST_IsEmpty(geom))
);
ALTER TABLE project.door
    ADD COLUMN station_id bigint REFERENCES metro.station(id),
    ADD COLUMN station_source text CHECK (station_source IN ('stop_area','name','inferred')),
    ADD CHECK ((station_id IS NULL) = (station_source IS NULL));
CREATE INDEX door_station_idx ON project.door(station_id);
COMMENT ON COLUMN door.district_id IS
    'NULL за пределами четырёх районов. На общей границе выбирается меньший OSM ID.';
CREATE INDEX door_district_idx ON door(district_id);
CREATE INDEX district_geom_gist ON district USING gist(geom);
CREATE INDEX door_geom_gist ON door USING gist(geom);

-- Входы за границей района тоже могут покрывать часть его территории.
CREATE VIEW usable AS
SELECT * FROM door
WHERE entrance IS DISTINCT FROM 'exit' AND access IS DISTINCT FROM 'no';

-- Пересечения буферов должны учитываться один раз.
CREATE FUNCTION covered_at(radius_m integer, explicit_only boolean DEFAULT false)
RETURNS TABLE(id bigint, geom geometry(MultiPolygon, 32636))
LANGUAGE sql STABLE AS $$
    SELECT d.id, ST_Multi(ST_CollectionExtract(
        ST_Intersection(d.geom, COALESCE(
            ST_Union(ST_Buffer(u.geom, radius_m, 16)),
            ST_GeomFromText('POLYGON EMPTY', 32636)
        )), 3))::geometry(MultiPolygon, 32636)
    FROM project.district d
    LEFT JOIN project.usable u ON ST_DWithin(d.geom, u.geom, radius_m)
        AND (NOT explicit_only OR u.entrance IN ('yes', 'entrance'))
    GROUP BY d.id
$$;

CREATE MATERIALIZED VIEW coverage AS
SELECT id, geom::geometry(MultiPolygon, 32636) AS geom
FROM covered_at(1000) WITH NO DATA;
CREATE UNIQUE INDEX coverage_pk ON coverage(id);
CREATE INDEX coverage_geom_gist ON coverage USING gist(geom);

CREATE VIEW map_entrance AS
SELECT u.id, u.district_id, u.name, u.ref, u.entrance, u.access, u.geom,
       coalesce(s.name, CASE WHEN u.id = 4271098476 THEN 'Фрунзенская*' END, u.name) AS station,
       u.name IS NULL AS inferred, u.station_id, u.station_source
FROM usable u LEFT JOIN metro.station s ON s.id = u.station_id
WHERE EXISTS (
    SELECT 1 FROM district d WHERE ST_DWithin(d.geom, u.geom, 1000)
);

CREATE VIEW summary AS
SELECT d.id, d.name, n.entrances,
       ST_Area(d.geom) / 1e6 AS area_km2,
       ST_Area(c.geom) / 1e6 AS covered_km2,
       100 * ST_Area(c.geom) / ST_Area(d.geom) AS pct,
       d.geom
FROM district d JOIN coverage c USING (id)
JOIN (SELECT d.id, count(u.id) AS entrances
      FROM district d LEFT JOIN usable u ON u.district_id = d.id
      GROUP BY d.id) n USING (id);
