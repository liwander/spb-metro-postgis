-- № 6 загружается из project_queries.sql как таблица без геометрии.

-- 1. Станции без пересадки от «Садовой». Координаты берём по центру группы входов.
WITH destinations AS (
    SELECT dst.id, dst.name, abs(b.seq - a.seq) AS stops
    FROM metro.station src
    JOIN metro.line_stop a ON a.station_id = src.id
    JOIN metro.line_stop b ON b.line_id = a.line_id AND b.station_id <> a.station_id
    JOIN metro.station dst ON dst.id = b.station_id
    WHERE src.name = 'Садовая'
)
SELECT s.id, s.name, min(s.stops) AS stops,
       s.name || ' · ' || min(s.stops) AS label,
       ST_Centroid(ST_Collect(d.geom))::geometry(Point,32636) AS geom
FROM destinations s JOIN project.usable d ON d.station_id = s.id
GROUP BY s.id, s.name;

-- 2. Одна точка на пересадочный узел.
SELECT s.transfer_id AS id, string_agg(DISTINCT s.name, ' / ' ORDER BY s.name) AS stations,
       count(DISTINCT ls.line_id) AS lines,
       'Линии ' || array_to_string(array_agg(DISTINCT ls.line_id ORDER BY ls.line_id), ', ') AS label,
       ST_Centroid(ST_Collect(DISTINCT d.geom))::geometry(Point,32636) AS geom
FROM metro.station s
JOIN metro.line_stop ls ON ls.station_id = s.id
JOIN project.usable d ON d.station_id = s.id
WHERE s.transfer_id IS NOT NULL
GROUP BY s.transfer_id
HAVING count(DISTINCT ls.line_id) > 1;

-- 3. Музеи у «Садовой» и ближайшие к ним входы.
WITH nearest AS (
    SELECT DISTINCT ON (p.id) p.id, p.name, d.ref, ST_Distance(p.geom,d.geom) AS metres,
           p.geom::geometry(Point,32636) AS geom
    FROM metro.station s
    JOIN project.usable d ON d.station_id = s.id
    JOIN project.city_feature p ON ST_DWithin(d.geom,p.geom,500)
    WHERE s.name = 'Садовая' AND p.kind = 'poi' AND p.subtype = 'museum'
    ORDER BY p.id, metres, d.id
)
SELECT id, name, ref, round(metres) AS distance_m,
       name || chr(10) || 'Вход ' || coalesce(ref,'б/н') || ' · ' || round(metres) || ' м' AS label, geom
FROM nearest;

-- 4. Покрытие по районам без итоговой строки.
SELECT id, name, entrances, round(area_km2::numeric,3) AS area_km2,
       round(covered_km2::numeric,3) AS covered_km2, round(pct::numeric,2) AS pct,
       replace(round(pct::numeric,2)::text,'.',',') || ' %' AS label,
       geom
FROM project.summary;

-- 5. По три маршрута с наибольшей разницей расстояний на район.
WITH ranked AS (
    SELECT id, district, name, direct_station, walk_station, direct_m, walk_m, geom,
           row_number() OVER (
               PARTITION BY district ORDER BY walk_m - direct_m DESC, osm_key
           ) AS position
    FROM project.access_comparison
    WHERE subtype = 'museum' AND direct_m <= 1000 AND walk_m > 1000
)
SELECT id, district, position, name, direct_station, walk_station,
       round(direct_m) AS direct_m, round(walk_m) AS walk_m,
       round(walk_m - direct_m) AS difference_m,
       name || ' · ' || round(walk_m) || ' м' AS label, geom
FROM ranked WHERE position <= 3;

-- 7. Входы в радиусе 1 км от входа № 4 «Садовой».
SELECT u.id, coalesce(s.name,u.name) AS station, u.ref,
       round(ST_Distance(u.geom,ref.geom)) AS distance_m,
       coalesce(s.name,u.name,'Вход') || ' · ' || round(ST_Distance(u.geom,ref.geom)) || ' м' AS label,
       u.geom
FROM project.door ref
JOIN project.usable u ON ST_DWithin(u.geom,ref.geom,1000) AND u.id <> ref.id
LEFT JOIN metro.station s ON s.id = u.station_id
WHERE ref.id = 92715802;

-- Пути от вузов к станциям, которые чаще всего встречаются в запросе № 2 из pgadmin_demo.sql.
WITH paths AS (
    SELECT p.id, p.name, d.name AS district, s.name AS station, w.geom
    FROM project.city_feature p
    JOIN project.district d ON ST_Covers(d.geom,p.geom)
    JOIN project.walk w ON w.feature_id = p.id
    JOIN project.door e ON e.id = w.door_id
    JOIN metro.station s ON s.id = e.station_id
    WHERE p.kind = 'poi' AND p.subtype = 'university'
), leaders AS (
    SELECT district, station, count(*) AS places,
           rank() OVER (PARTITION BY district ORDER BY count(*) DESC) AS place
    FROM paths GROUP BY district, station
)
SELECT p.id, p.name, p.district, p.station, l.places, p.geom
FROM paths p JOIN leaders l USING (district,station)
WHERE l.place = 1;
