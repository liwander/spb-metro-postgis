STATIONS = """
    SELECT s.id, s.name, array_agg(ls.line_id ORDER BY ls.line_id) AS lines
    FROM metro.station s
    JOIN metro.line_stop ls ON ls.station_id = s.id
    WHERE strpos(lower(s.name), lower(%(name)s)) > 0 OR %(name)s = ''
    GROUP BY s.id
    ORDER BY s.name, s.id
"""

DIRECT_STATIONS = """
    SELECT s.id AS station_id, s.name, l.id AS line_id, l.name AS line_name,
           abs(b.seq - a.seq) AS stops
    FROM metro.line_stop a
    JOIN metro.line_stop b ON b.line_id = a.line_id AND b.station_id <> a.station_id
    JOIN metro.station s ON s.id = b.station_id
    JOIN metro.line l ON l.id = a.line_id
    WHERE a.station_id = %(station_id)s
    ORDER BY stops, s.name, l.id
"""

NEARBY_ENTRANCES = """
    WITH origin AS (
        SELECT ST_Transform(ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326), 32636) AS geom
    )
    SELECT d.id, d.station_id, coalesce(s.name, d.name) AS station, d.ref,
           ST_X(wgs.geom) AS longitude, ST_Y(wgs.geom) AS latitude,
           round(ST_Distance(d.geom, o.geom))::integer AS distance_m
    FROM origin o
    JOIN project.usable d ON ST_DWithin(d.geom, o.geom, %(radius_m)s)
    LEFT JOIN metro.station s ON s.id = d.station_id
    CROSS JOIN LATERAL (SELECT ST_Transform(d.geom, 4326) AS geom) wgs
    ORDER BY d.geom <-> o.geom, d.id
    LIMIT %(limit)s
"""

MUSEUMS = """
    WITH nearest AS (
        SELECT DISTINCT ON (p.id) p.id, p.name, d.id AS entrance_id, d.ref AS entrance_ref,
               ST_Distance(p.geom, d.geom) AS metres, ST_Transform(p.geom, 4326) AS geom
        FROM project.usable d
        JOIN project.city_feature p ON ST_DWithin(p.geom, d.geom, %(radius_m)s)
        WHERE d.station_id = %(station_id)s AND p.kind = 'poi' AND p.subtype = 'museum'
        ORDER BY p.id, metres, d.id
    )
    SELECT id, name, entrance_id, entrance_ref, round(metres)::integer AS distance_m,
           ST_X(geom) AS longitude, ST_Y(geom) AS latitude
    FROM nearest
    ORDER BY metres, id
"""


TRIPS = """
    WITH origins AS (
        SELECT line_id, station_id, seq FROM metro.line_stop
        WHERE station_id = %(from_id)s
    ), destinations AS (
        SELECT line_id, station_id, seq FROM metro.line_stop
        WHERE station_id = %(to_id)s
    ), options AS (
        SELECT a.line_id AS first_line, a.station_id AS first_start,
               b.station_id AS first_end, abs(b.seq - a.seq) AS first_stops,
               NULL::smallint AS second_line, NULL::bigint AS second_start,
               NULL::bigint AS second_end, 0 AS second_stops, 0 AS transfers
        FROM origins a JOIN destinations b USING (line_id)

        UNION ALL

        SELECT a.line_id, a.station_id, x.station_id, abs(x.seq - a.seq),
               b.line_id, y.station_id, b.station_id, abs(b.seq - y.seq), 1
        FROM origins a
        JOIN metro.line_stop x ON x.line_id = a.line_id AND x.station_id <> a.station_id
        JOIN metro.station sx ON sx.id = x.station_id
        JOIN metro.station sy ON sy.transfer_id = sx.transfer_id
        JOIN metro.line_stop y ON y.station_id = sy.id AND y.line_id <> x.line_id
        JOIN destinations b ON b.line_id = y.line_id AND b.station_id <> y.station_id
    ), ranked AS (
        SELECT *, first_stops + second_stops AS stops
        FROM options
        ORDER BY transfers, stops, first_line, second_line, first_end, second_start
        LIMIT %(limit)s
    )
    SELECT r.transfers, r.stops, journey.legs
    FROM ranked r
    CROSS JOIN LATERAL (
        SELECT jsonb_agg(jsonb_build_object(
            'line_id', l.id, 'line_name', l.name,
            'from_station', board.name, 'to_station', exit.name,
            'toward', terminal.name, 'stops', leg.stops
        ) ORDER BY leg.number) AS legs
        FROM (VALUES
            (1, r.first_line, r.first_start, r.first_end, r.first_stops),
            (2, r.second_line, r.second_start, r.second_end, r.second_stops)
        ) AS leg(number, line_id, start_id, end_id, stops)
        JOIN metro.line l ON l.id = leg.line_id
        JOIN metro.station board ON board.id = leg.start_id
        JOIN metro.station exit ON exit.id = leg.end_id
        JOIN metro.line_stop start_stop ON start_stop.line_id = l.id AND start_stop.station_id = board.id
        JOIN metro.line_stop end_stop ON end_stop.line_id = l.id AND end_stop.station_id = exit.id
        CROSS JOIN LATERAL (
            SELECT s.name
            FROM metro.line_stop ls JOIN metro.station s ON s.id = ls.station_id
            WHERE ls.line_id = l.id
            ORDER BY CASE WHEN start_stop.seq < end_stop.seq THEN -ls.seq ELSE ls.seq END
            LIMIT 1
        ) terminal
    ) journey
    ORDER BY r.transfers, r.stops, r.first_line, r.second_line, r.first_end, r.second_start
"""

PLACES = """
    SELECT p.id, p.name, p.subtype,
           ST_X(wgs.geom) AS longitude, ST_Y(wgs.geom) AS latitude,
           w.feature_id IS NOT NULL AS has_walk
    FROM project.city_feature p
    LEFT JOIN project.walk w ON w.feature_id = p.id
    CROSS JOIN LATERAL (SELECT ST_Transform(p.geom, 4326) AS geom) wgs
    WHERE p.kind = 'poi' AND p.name IS NOT NULL
      AND (%(name)s = '' OR strpos(lower(p.name), lower(%(name)s)) > 0)
      AND (%(subtype)s = '' OR p.subtype = %(subtype)s)
    ORDER BY (lower(p.name) = lower(%(name)s)) DESC, p.name, p.id
    LIMIT %(limit)s
"""

PLACE_ACCESS = """
    SELECT p.id, p.name, jsonb_build_object(
        'entrance_id', nearest.id, 'entrance_ref', nearest.ref,
        'station', coalesce(direct_station.name, nearest.name),
        'distance_m', round(ST_Distance(p.geom, nearest.geom))::integer,
        'geometry', ST_AsGeoJSON(ST_Transform(ST_MakeLine(p.geom, nearest.geom), 4326))::jsonb
    ) AS straight,
    CASE WHEN w.feature_id IS NOT NULL THEN jsonb_build_object(
        'entrance_id', destination.id, 'entrance_ref', destination.ref,
        'station', coalesce(walk_station.name, destination.name),
        'distance_m', round(ST_Length(w.geom))::integer,
        'geometry', ST_AsGeoJSON(ST_Transform(w.geom, 4326))::jsonb
    ) END AS walking
    FROM project.city_feature p
    CROSS JOIN LATERAL (
        SELECT u.id, u.station_id, u.name, u.ref, u.geom
        FROM project.usable u
        ORDER BY u.geom <-> p.geom, u.id
        LIMIT 1
    ) nearest
    LEFT JOIN metro.station direct_station ON direct_station.id = nearest.station_id
    LEFT JOIN project.walk w ON w.feature_id = p.id
    LEFT JOIN project.door destination ON destination.id = w.door_id
    LEFT JOIN metro.station walk_station ON walk_station.id = destination.station_id
    WHERE p.id = %(place_id)s AND p.kind = 'poi' AND p.name IS NOT NULL
"""
