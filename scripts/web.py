"""Экспорт слоёв PostGIS в автономную HTML-карту."""
import base64
import gzip
import json
from pathlib import Path

import psycopg2

query = """
SELECT kind, subtype, name, address, osm_key, ST_AsGeoJSON(geom, 1)::json
FROM (
  SELECT kind, subtype, name, address, osm_key, geom FROM project.city_feature
  UNION ALL SELECT 'district', round(pct::numeric,2)::text, name,
                   entrances::text, 'r'||id, geom FROM project.summary
  UNION ALL SELECT 'coverage', '', '', '', '', geom FROM project.coverage
  UNION ALL SELECT 'metro', CASE WHEN inferred THEN 'inferred' ELSE '' END,
                   station, ref, 'n'||id, geom FROM project.map_entrance
) AS features ORDER BY kind, osm_key
"""
with psycopg2.connect(host="127.0.0.1", port=55432, dbname="metro",
                      user="reader", password="map-demo") as conn:
    with conn.cursor() as cur:
        cur.execute(query)
        data = [[kind, sub, name or "", address or "", key, shape["coordinates"]]
                for kind, sub, name, address, key, shape in cur]
        cur.execute("""
            SELECT osm_key, direct_station, round(direct_m), walk_station, round(walk_m),
                   ST_AsGeoJSON(nearest,1)::json->'coordinates',
                   ST_AsGeoJSON(ST_Simplify(geom,0.8),1)::json->'coordinates'
            FROM project.access_comparison ORDER BY osm_key
        """)
        routes = {key: values for key, *values in cur}
        cur.execute("SELECT 100*sum(covered_km2)/sum(area_km2) FROM project.summary")
        pct = f"{cur.fetchone()[0]:.2f}".replace(".", ",")
raw = json.dumps([data, routes], ensure_ascii=False, separators=(",", ":")).encode()
payload = base64.b64encode(gzip.compress(raw, compresslevel=6, mtime=0)).decode()
html = Path("scripts/map.html").read_text(encoding="utf-8")
Path("results/metro.html").write_text(
    html.replace("__PAYLOAD__", payload).replace("__PCT__", pct), encoding="utf-8")
print("Standalone map:", len(data), "features")
