-- Проверки для снимка OSM от 19.12.2026.
SET search_path = project, public;
DO $$
DECLARE
    combined geometry;
    clipping geometry;
    total_m2 double precision;
    local_m2 double precision;
BEGIN
    -- Нумерация остановок на каждой линии начинается с 1 и идёт без пропусков.
    IF (SELECT count(*) FROM metro.line) <> 6
       OR (SELECT count(*) FROM metro.station) <> 72
       OR (SELECT count(*) FROM metro.line_stop) <> 73
       OR (SELECT count(DISTINCT station_id) FROM metro.line_stop) <> 72
       OR EXISTS (
           SELECT l.id FROM metro.line l
           LEFT JOIN metro.line_stop ls ON ls.line_id = l.id
           GROUP BY l.id
           HAVING count(ls.seq) = 0 OR min(ls.seq) <> 1 OR max(ls.seq) <> count(ls.seq)
       ) OR (SELECT count(*) FROM (
           SELECT s.transfer_id FROM metro.station s
           JOIN metro.line_stop ls ON ls.station_id = s.id
           WHERE s.transfer_id IS NOT NULL GROUP BY s.transfer_id
           HAVING count(DISTINCT ls.line_id) > 1
       ) hubs) <> 8 THEN
        RAISE EXCEPTION 'Metro lines, stations or transfers differ from the snapshot';
    END IF;
    IF (SELECT count(station_id) FROM door) <> 287
       OR NOT EXISTS (SELECT FROM door WHERE id = 4271098476 AND station_id IS NULL)
       OR NOT EXISTS (
           SELECT FROM door d JOIN metro.station s ON s.id = d.station_id
           JOIN metro.line_stop ls ON ls.station_id = s.id
           WHERE d.id = 92715802 AND s.name = 'Садовая' AND ls.line_id = 5
       ) THEN
        RAISE EXCEPTION 'Unexpected mapping of entrances to stations';
    END IF;
    IF (SELECT count(*) FROM walk) <> 4496 OR NOT EXISTS (
        SELECT FROM access_by_district WHERE district IS NULL AND total=4928
          AND matched=4496 AND missing=432 AND direct_1km=3806
          AND walk_1km=3278 AND detours=528
    ) THEN
        RAISE EXCEPTION 'Unexpected route totals';
    END IF;
    IF EXISTS (
        SELECT FROM access_comparison a JOIN door d ON d.id=a.walk_id
        WHERE a.walk_m + 0.001 < a.direct_m
           OR NOT ST_DWithin(a.origin,ST_StartPoint(a.geom),0.001)
           OR NOT ST_DWithin(d.geom,ST_EndPoint(a.geom),0.001)
           OR NOT ST_DWithin(a.origin,ST_PointN(a.geom,2),50.001)
           OR NOT ST_DWithin(d.geom,ST_PointN(a.geom,-2),50.001)
    ) OR NOT EXISTS (
        SELECT FROM access_comparison WHERE osm_key='r3272566'
          AND round(direct_m)=995 AND round(walk_m)=1498 AND direct_id<>walk_id
    ) THEN
        RAISE EXCEPTION 'Route geometry or comparison failed';
    END IF;
    IF (SELECT count(*) FROM city_feature) <> 56197
       OR (SELECT count(*) FROM city_feature WHERE kind = 'poi') <> 6721
       OR EXISTS (SELECT 1 FROM map_entrance WHERE station IS NULL)
       OR (SELECT count(*) FROM district) <> 4 OR (SELECT count(*) FROM door) <> 288
       OR (SELECT count(*) FROM usable) <> 212
       OR (SELECT count(*) FROM map_entrance) <> 86
       OR (SELECT count(*) FROM map_entrance WHERE district_id IS NULL) <> 27
       OR (SELECT count(*) FROM coverage) <> 4
       OR (SELECT count(*) FROM door WHERE district_id IS NOT NULL) <> 90 THEN
        RAISE EXCEPTION 'Unexpected number of records';
    END IF;
    IF EXISTS (SELECT 1 FROM door p WHERE p.district_id IS DISTINCT FROM
               (SELECT min(d.id) FROM district d WHERE ST_Intersects(d.geom,p.geom)))
       OR EXISTS (SELECT 1 FROM coverage WHERE geom IS NULL OR ST_IsEmpty(geom)
                  OR NOT ST_IsValid(geom) OR ST_SRID(geom) <> 32636) THEN
        RAISE EXCEPTION 'Invalid district link or coverage geometry';
    END IF;

    -- Сверка суммы площадей по районам с расчётом по общему контуру.
    SELECT ST_Union(geom) INTO clipping FROM district;
    SELECT ST_Intersection(clipping, ST_Union(ST_Buffer(geom,1000,16)))
    INTO combined FROM usable;
    SELECT sum(ST_Area(geom)) INTO total_m2 FROM coverage;
    SELECT ST_Area(ST_Intersection(clipping, ST_Union(ST_Buffer(geom,1000,16))))
    INTO local_m2 FROM usable WHERE district_id IS NOT NULL;
    IF abs(ST_Area(combined) - total_m2) > 1 OR
       abs(ST_Area(clipping) - (SELECT sum(ST_Area(geom)) FROM district)) > 1 OR
       abs(total_m2 - 45664534.93) > 1 OR abs(local_m2 / 1e6 - 43.0593) > 0.0001 OR
       (SELECT sum(entrances) FROM summary) <> 59 THEN
        RAISE EXCEPTION 'Area or count cross-check failed';
    END IF;
    -- Покрытие при других радиусах и при строгом отборе входов.
    IF EXISTS (
        SELECT 1
        FROM (VALUES (500,false,24.98), (800,false,48.32), (1000,true,62.00))
             AS scenario(radius_m, explicit_only, expected)
        CROSS JOIN LATERAL project.covered_at(radius_m, explicit_only) c
        GROUP BY radius_m, explicit_only, expected
        HAVING round((100 * sum(ST_Area(c.geom)) / ST_Area(clipping))::numeric,2)
               IS DISTINCT FROM expected
    ) THEN
        RAISE EXCEPTION 'Coverage scenarios differ from the report';
    END IF;
    RAISE NOTICE 'OK. Coverage in m²: %, using only internal entrances: %', total_m2, local_m2;
END $$;
