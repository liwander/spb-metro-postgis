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
