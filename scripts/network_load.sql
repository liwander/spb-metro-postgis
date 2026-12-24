COPY metro.line FROM '/work/data/lines.csv' WITH (FORMAT csv, HEADER MATCH);
COPY metro.station FROM '/work/data/stations.csv' WITH (FORMAT csv, HEADER MATCH);
COPY metro.line_stop FROM '/work/data/line_stops.csv' WITH (FORMAT csv, HEADER MATCH);
CREATE TEMP TABLE door_station_link (
    door_id bigint PRIMARY KEY,
    station_id bigint NOT NULL,
    source text NOT NULL
) ON COMMIT DROP;
COPY door_station_link FROM '/work/data/door_stations.csv' WITH (FORMAT csv, HEADER MATCH);
UPDATE project.door d SET station_id = l.station_id, station_source = l.source
FROM door_station_link l WHERE d.id = l.door_id;
ANALYZE metro.line;
ANALYZE metro.station;
ANALYZE metro.line_stop;
