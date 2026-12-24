SET search_path = project, public;

-- Для объектов без маршрута записи в walk нет.
CREATE TABLE walk (
    feature_id integer PRIMARY KEY REFERENCES city_feature(id),
    door_id bigint NOT NULL REFERENCES door(id),
    geom geometry(LineString,32636) NOT NULL
        CHECK (ST_IsValid(geom) AND ST_NPoints(geom) >= 3 AND ST_Length(geom) > 0)
);
CREATE INDEX walk_door_idx ON walk(door_id);
CREATE INDEX walk_geom_gist ON walk USING gist(geom);

-- Ближайшие входы по прямой и по сети могут различаться.
CREATE VIEW access_comparison AS
SELECT p.id, p.osm_key, p.name, p.subtype, d.name AS district,
       direct.id AS direct_id, direct.distance_m AS direct_m,
       coalesce(md.station, direct.name) AS direct_station,
       w.door_id AS walk_id, coalesce(mw.station, dest.name) AS walk_station,
       ST_Length(w.geom) AS walk_m, w.geom, p.geom AS origin, direct.geom AS nearest
FROM city_feature p
JOIN district d ON ST_Covers(d.geom,p.geom)
CROSS JOIN LATERAL (
    SELECT u.id, u.name, u.geom, ST_Distance(u.geom,p.geom) AS distance_m
    FROM usable u ORDER BY u.geom <-> p.geom, u.id LIMIT 1
) direct
LEFT JOIN walk w ON w.feature_id = p.id
LEFT JOIN door dest ON dest.id = w.door_id
LEFT JOIN map_entrance md ON md.id = direct.id
LEFT JOIN map_entrance mw ON mw.id = w.door_id
WHERE p.kind = 'poi';

-- Знаменатель обеих долей — число точек с маршрутом.
CREATE VIEW access_by_district AS
SELECT district, count(*) AS total, count(walk_m) AS matched,
       count(*) FILTER (WHERE walk_m IS NULL) AS missing,
       count(*) FILTER (WHERE walk_m IS NOT NULL AND direct_m <= 1000) AS direct_1km,
       count(*) FILTER (WHERE walk_m <= 1000) AS walk_1km,
       count(*) FILTER (WHERE direct_m <= 1000 AND walk_m > 1000) AS detours
FROM access_comparison GROUP BY GROUPING SETS ((district),());
