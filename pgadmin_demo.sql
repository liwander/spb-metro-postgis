-- 1. Где пересесть с пятой линии на вторую?
SELECT a.line_id AS "С линии", src.name AS "Выйти на станции",
       b.line_id AS "На линию", dst.name AS "Перейти на станцию"
FROM metro.line_stop a
JOIN metro.station src ON src.id = a.station_id
JOIN metro.station dst ON dst.transfer_id = src.transfer_id
JOIN metro.line_stop b ON b.station_id = dst.id
WHERE a.line_id = 5 AND b.line_id = 2 AND a.line_id <> b.line_id
ORDER BY src.name;

-- 2. К каким станциям чаще всего ведут пути от вузов каждого района?
-- При равенстве сохраняем все станции с максимальным числом точек.
WITH counts AS (
    SELECT d.name AS district, s.name AS station, count(*) AS places
    FROM project.city_feature p
    JOIN project.district d ON ST_Covers(d.geom,p.geom)
    JOIN project.walk w ON w.feature_id = p.id
    JOIN project.door e ON e.id = w.door_id
    JOIN metro.station s ON s.id = e.station_id
    WHERE p.kind = 'poi' AND p.subtype = 'university'
    GROUP BY d.name,s.name
), ranked AS (
    SELECT *, rank() OVER (PARTITION BY district ORDER BY places DESC) AS place
    FROM counts
)
SELECT district AS "Район вуза", station AS "Станция", places AS "Точек вузов"
FROM ranked WHERE place = 1 ORDER BY district,station;

-- 3. Какой музей ближе всего к каждому входу «Адмиралтейской»?
-- Если в радиусе 500 м музеев нет, вход всё равно останется в выборке.
SELECT d.ref AS "Вход", d.id AS "OSM ID", m.name AS "Музей",
       round(ST_Distance(d.geom,m.geom)) AS "По прямой, м",
       ST_Transform(m.geom,4326) AS geom
FROM metro.station s
JOIN project.usable d ON d.station_id = s.id
LEFT JOIN LATERAL (
    SELECT p.name,p.geom FROM project.city_feature p
    WHERE p.kind='poi' AND p.subtype='museum' AND ST_DWithin(d.geom,p.geom,500)
    ORDER BY d.geom <-> p.geom,p.id LIMIT 1
) m ON true
WHERE s.name = 'Адмиралтейская'
ORDER BY d.ref,d.id;

-- 4. Самый большой связный участок вне зоны покрытия в каждом районе.
WITH pieces AS (
    SELECT d.name, part.path, part.geom
    FROM project.district d JOIN project.coverage c USING (id)
    CROSS JOIN LATERAL ST_Dump(ST_Difference(d.geom,c.geom)) part
), ranked AS (
    SELECT *, row_number() OVER (PARTITION BY name ORDER BY ST_Area(geom) DESC, path) AS rn
    FROM pieces WHERE ST_Dimension(geom) = 2 AND NOT ST_IsEmpty(geom)
)
SELECT name AS "Район", round((ST_Area(geom)/1e6)::numeric,3) AS "Площадь, км²",
       ST_Transform(geom,4326) AS geom
FROM ranked WHERE rn=1 ORDER BY ST_Area(ranked.geom) DESC;

-- 5. Сколько объектов попадает в радиус 1 км, но оказывается дальше по улицам?
-- Обе доли считаем по объектам с известным маршрутом.
WITH lengths AS (
    SELECT d.name AS district, ST_Length(w.geom) AS walk_m,
           EXISTS (
               SELECT 1 FROM project.usable u WHERE ST_DWithin(p.geom,u.geom,1000)
           ) AS in_circle
    FROM project.city_feature p
    JOIN project.district d ON ST_Covers(d.geom,p.geom)
    LEFT JOIN project.walk w ON w.feature_id=p.id
    WHERE p.kind='poi'
), totals AS (
    SELECT district, count(walk_m) AS matched, count(*) - count(walk_m) AS missing,
           count(walk_m) FILTER (WHERE in_circle) AS direct_1km,
           count(walk_m) FILTER (WHERE walk_m<=1000) AS walk_1km,
           count(*) FILTER (WHERE in_circle AND walk_m>1000) AS detours
    FROM lengths GROUP BY GROUPING SETS ((district),())
)
SELECT coalesce(district,'Все районы') AS "Район", matched AS "Есть путь",
       missing AS "Нет пути", direct_1km AS "По прямой", walk_1km AS "По сети",
       detours AS "Выбыло",
       round(100.0 * direct_1km / nullif(matched,0),2) AS "По прямой, %",
       round(100.0 * walk_1km / nullif(matched,0),2) AS "По сети, %"
FROM totals ORDER BY district NULLS LAST;

-- 6. Путь до метро по прямой и по улицам от «Авроры» и Зоологического музея.
SELECT a.name AS "Объект", r.method AS "Метод", r.station AS "Станция",
       round(r.metres) AS "Расстояние, м", ST_Transform(r.line,4326) AS geom
FROM project.access_comparison a
CROSS JOIN LATERAL (VALUES
    ('По прямой', a.direct_station, a.direct_m, ST_MakeLine(a.origin,a.nearest)),
    ('По сети', a.walk_station, a.walk_m, a.geom)
) AS r(method,station,metres,line)
WHERE a.osm_key IN ('r3272566','n12153910621')
ORDER BY a.name, r.method;
