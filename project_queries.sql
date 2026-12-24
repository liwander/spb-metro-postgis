-- 1. Куда можно доехать от «Садовой» без пересадки?
-- Разница между позициями на линии даёт число перегонов.
SELECT l.name AS "Линия", dst.name AS "Куда",
       abs(b.seq - a.seq) AS "Остановок"
FROM metro.station src
JOIN metro.line_stop a ON a.station_id = src.id
JOIN metro.line l ON l.id = a.line_id
JOIN metro.line_stop b ON b.line_id = l.id AND b.station_id <> a.station_id
JOIN metro.station dst ON dst.id = b.station_id
WHERE src.name = 'Садовая'
ORDER BY "Остановок", dst.name;

-- 2. Где можно сменить линию?
-- У «Технологического института» одна запись в station на две линии.
SELECT string_agg(DISTINCT s.name, ' / ' ORDER BY s.name) AS "Станции",
       array_to_string(array_agg(DISTINCT ls.line_id ORDER BY ls.line_id), ', ') AS "Линии",
       count(DISTINCT ls.line_id) AS "Число линий"
FROM metro.station s
JOIN metro.line_stop ls ON ls.station_id = s.id
WHERE s.transfer_id IS NOT NULL
GROUP BY s.transfer_id
HAVING count(DISTINCT ls.line_id) > 1
ORDER BY "Число линий" DESC, "Станции";

-- 3. Какие музеи есть в радиусе 500 м от «Садовой»?
-- Если рядом несколько входов, оставляем ближайший к музею.
WITH nearest AS (
    SELECT DISTINCT ON (p.id) p.id, p.name, d.ref,
           ST_Distance(p.geom,d.geom) AS metres
    FROM metro.station s
    JOIN project.usable d ON d.station_id = s.id
    JOIN project.city_feature p ON ST_DWithin(d.geom,p.geom,500)
    WHERE s.name = 'Садовая' AND p.kind = 'poi' AND p.subtype = 'museum'
    ORDER BY p.id, metres, d.id
)
SELECT name AS "Музей", coalesce(ref,'без номера') AS "Ближайший вход",
       round(metres) AS "По прямой, м"
FROM nearest ORDER BY metres, id;

-- 4. Сколько входов в каждом районе и какая часть площади в пределах 1 км от метро?
-- Считаем входы отдельно, иначе площадь района повторится для каждого входа.
WITH entrances AS (
    SELECT district_id, count(*) AS n FROM project.usable GROUP BY district_id
), districts AS (
    SELECT d.name, coalesce(e.n,0) AS entrances,
           ST_Area(d.geom) AS area_m2, ST_Area(c.geom) AS covered_m2
    FROM project.district d
    JOIN project.coverage c ON c.id = d.id
    LEFT JOIN entrances e ON e.district_id = d.id
)
SELECT coalesce(name,'Все четыре района') AS "Район", sum(entrances) AS "Входы",
       round((sum(area_m2)/1e6)::numeric,3) AS "Площадь, км²",
       round((sum(covered_m2)/1e6)::numeric,3) AS "В зоне 1 км, км²",
       round((100*sum(covered_m2)/sum(area_m2))::numeric,2) AS "Покрытие, %"
FROM districts
GROUP BY GROUPING SETS ((name),())
ORDER BY grouping(name), "Покрытие, %" DESC;

-- 5. От каких музеев до метро по прямой не больше километра, а пешком дальше?
-- Три самых больших расхождения в каждом районе.
WITH ranked AS (
    SELECT district, name, direct_station, walk_station, direct_m, walk_m,
           row_number() OVER (
               PARTITION BY district ORDER BY walk_m - direct_m DESC, osm_key
           ) AS position
    FROM project.access_comparison
    WHERE subtype = 'museum' AND direct_m <= 1000 AND walk_m > 1000
)
SELECT district AS "Район", position AS "Место", name AS "Музей",
       direct_station AS "Ближе по прямой", walk_station AS "Ближе пешком",
       round(direct_m) AS "Прямая, м", round(walk_m) AS "Путь, м",
       round(walk_m - direct_m) AS "Разница, м"
FROM ranked WHERE position <= 3 ORDER BY district, position;

-- 6. Сколько входов без станции и есть ли ошибки в привязке к району?
-- За пределами четырёх районов district_id остаётся NULL.
WITH checks AS (
    SELECT p.id, p.station_id, p.geom, count(d.id) AS hits,
           bool_or(ST_Contains(d.geom,p.geom)) AS inside,
           min(d.id) IS DISTINCT FROM p.district_id AS wrong_district
    FROM project.door p
    LEFT JOIN project.district d ON ST_Intersects(d.geom,p.geom)
    GROUP BY p.id
)
SELECT count(*) AS "Всего узлов", count(*) - count(station_id) AS "Без станции",
       count(*) FILTER (WHERE hits = 0) AS "Вне районов",
       count(*) FILTER (WHERE hits > 0 AND NOT inside) AS "На границе",
       count(*) FILTER (WHERE hits > 1) AS "Несколько районов",
       count(*) FILTER (WHERE wrong_district) AS "Ошибка района",
       count(*) FILTER (WHERE NOT ST_IsValid(geom) OR ST_IsEmpty(geom)
                          OR ST_SRID(geom) <> 32636) AS "Ошибка геометрии"
FROM checks;

-- 7. План поиска входов в радиусе 1 км от входа № 4 «Садовой».
EXPLAIN (ANALYZE, BUFFERS)
SELECT coalesce(s.name,u.name) AS "Станция", u.ref AS "Вход",
       round(ST_Distance(u.geom,ref.geom)) AS "Расстояние, м"
FROM project.door ref
JOIN project.usable u ON ST_DWithin(u.geom,ref.geom,1000) AND u.id <> ref.id
LEFT JOIN metro.station s ON s.id = u.station_id
WHERE ref.id = 92715802
ORDER BY "Расстояние, м", u.id;
