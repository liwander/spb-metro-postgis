-- Расстояния в метрах (EPSG:32636).

-- 1. Что находится внутри Александровского парка?
-- Точки на самой границе парка не учитываются.
SELECT p.id, p.name, p.subtype, p.name AS label,
       p.geom::geometry(Point,32636) AS geom
FROM project.city_feature park
JOIN project.city_feature p ON ST_Contains(park.geom, p.geom)
WHERE park.kind = 'park' AND park.name = 'Александровский парк'
  AND p.kind = 'poi'
ORDER BY p.subtype, p.name, p.id;

-- 2. У каких станций есть вход в пределах 150 м от Невского проспекта?
-- В OSM проспект разбит на участки. Для каждой станции берём минимальное расстояние.
SELECT DISTINCT ON (s.id) d.id, s.name AS station, d.ref,
       round(ST_Distance(d.geom, r.geom)) AS distance_m,
       s.name || ' · ' || round(ST_Distance(d.geom, r.geom)) || ' м' AS label,
       d.geom
FROM project.city_feature r
JOIN project.usable d ON ST_DWithin(d.geom, r.geom, 150)
JOIN metro.station s ON s.id = d.station_id
WHERE r.kind = 'road' AND r.name = 'Невский проспект'
ORDER BY s.id, ST_Distance(d.geom, r.geom), d.id, r.id;

-- 3. Какой вход ближе всего к каждому театру Василеостровского района?
-- При равных расстояниях выбираем вход с меньшим id.
SELECT t.id, t.name, d.id AS door_id, coalesce(s.name, d.name) AS station, d.ref,
       round(ST_Distance(t.geom, d.geom)) AS distance_m,
       round(ST_Distance(t.geom, d.geom)) || ' м' AS label,
       ST_ShortestLine(t.geom, d.geom)::geometry(LineString,32636) AS geom
FROM project.district area
JOIN project.city_feature t ON ST_Contains(area.geom, t.geom)
CROSS JOIN LATERAL (
    SELECT u.id, u.station_id, u.name, u.ref, u.geom
    FROM project.usable u
    ORDER BY u.geom <-> t.geom, u.id
    LIMIT 1
) d
LEFT JOIN metro.station s ON s.id = d.station_id
WHERE area.name = 'Василеостровский район'
  AND t.kind = 'poi' AND t.subtype = 'theatre'
ORDER BY ST_Distance(t.geom, d.geom), t.id;

-- 4. Пять самых длинных пеших маршрутов от музеев до «Горьковской».
-- В walk хранится только кратчайший путь до метро для каждого объекта.
SELECT p.id, p.name, s.name AS station, d.ref, round(ST_Length(w.geom)) AS walk_m,
       round(ST_Length(w.geom)) || ' м' AS label, w.geom
FROM project.city_feature p
JOIN project.walk w ON w.feature_id = p.id
JOIN project.door d ON d.id = w.door_id
JOIN metro.station s ON s.id = d.station_id
WHERE p.kind = 'poi' AND p.subtype = 'museum' AND s.name = 'Горьковская'
ORDER BY ST_Length(w.geom) DESC, p.id
LIMIT 5;

-- 5. Сколько метров пути до метро проходит по Александровскому парку?
-- После обрезки оставляем только линии (тип 2). Касание в одной точке не учитываем.
WITH parts AS (
    SELECT p.id, p.name, ST_Length(w.geom) AS total_m,
           ST_Multi(ST_CollectionExtract(ST_Intersection(w.geom, park.geom), 2))
               ::geometry(MultiLineString,32636) AS geom
    FROM project.city_feature park
    JOIN project.walk w ON ST_Intersects(w.geom, park.geom)
    JOIN project.city_feature p ON p.id = w.feature_id
    WHERE park.kind = 'park' AND park.name = 'Александровский парк'
      AND p.kind = 'poi' AND p.subtype = 'museum'
)
SELECT id, name, round(total_m) AS total_m, round(ST_Length(geom)) AS park_m,
       round((100 * ST_Length(geom) / total_m)::numeric, 1) AS park_pct,
       round(ST_Length(geom)) || ' м в парке' AS label, geom
FROM parts
WHERE ST_Length(geom) > 0
ORDER BY ST_Length(geom) DESC, id;

-- 6. У каких музеев прямая до метро пересекает Большую Невку?
-- На карте виден весь отрезок, в water_m только его длина над водой.
WITH river AS (
    SELECT ST_Union(geom) AS geom
    FROM project.city_feature
    WHERE kind = 'water' AND name = 'Большая Невка'
), direct AS (
    SELECT id, name, direct_station, walk_station, walk_m,
           ST_MakeLine(origin, nearest)::geometry(LineString,32636) AS geom
    FROM project.access_comparison
    WHERE subtype = 'museum'
), crossings AS (
    SELECT d.*, ST_Length(ST_Intersection(d.geom, r.geom)) AS water_m
    FROM direct d JOIN river r ON ST_Intersects(d.geom, r.geom)
)
SELECT id, name, direct_station, walk_station, round(ST_Length(geom)) AS direct_m,
       round(water_m) AS water_m, round(walk_m) AS walk_m,
       round(water_m) || ' м над водой' AS label, geom
FROM crossings
WHERE water_m > 0
ORDER BY water_m DESC, id;
