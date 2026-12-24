"""Линии, станции и привязка входов по данным OSM."""
import csv
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import osmium as osm


def save(name, fields, rows):
    with Path("data", name + ".csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(sorted(rows))


def main(pbf):
    rels = {}
    for r in osm.FileProcessor(pbf, osm.osm.RELATION).with_filter(
            osm.filter.KeyFilter("route", "route_master", "public_transport")):
        if (r.tags.get("route") == "subway" or r.tags.get("route_master") == "subway"
                or r.tags.get("public_transport") in {"stop_area", "stop_area_group"}):
            rels[r.id] = (dict(r.tags), [(m.type, m.ref, m.role) for m in r.members])

    routes = {rid: [ref for k, ref, role in ms if k == "n" and role.startswith("stop")]
              for rid, (t, ms) in rels.items() if t.get("route") == "subway"}
    stops = {ref for seq in routes.values() for ref in seq}
    area_for_stop, stations, by_door = {}, {}, defaultdict(set)
    # Оба зала «Технологического института» объединяем по общему stop_area_group.
    for rid, (tags, members) in rels.items():
        if tags.get("public_transport") != "stop_area":
            continue
        nodes = {ref for k, ref, _ in members if k == "n"}
        if not nodes.intersection(stops):
            continue
        sid = 7590938 if rid in (2612951, 2612952) else rid
        name = rels[sid][0]["name"]
        if sid in (7590966, 7590967):
            name = name.replace("Невского ", "Невского-")
        stations[sid] = name
        for node in nodes:
            if node in stops:
                area_for_stop[node] = sid
            else:
                by_door[node].add(sid)

    hubs = {}
    lines, sequence = [], []
    for rid, (t, members) in rels.items():
        if t.get("public_transport") == "stop_area_group":
            ids = {ref for k, ref, _ in members if k == "r" and ref in stations}
            if len(ids) > 1:
                hubs.update({sid: rid for sid in ids})
        if t.get("route_master") == "subway":
            refs = sorted(ref for k, ref, _ in members if k == "r" and ref in routes)
            paths = [[area_for_stop[node] for node in routes[r]] for r in refs]
            if len(paths) != 2 or not paths[0] or paths[0] != paths[1][::-1]:
                raise ValueError(f"Check directions of {rid} before importing")
            line = int(t["ref"])
            lines.append((line, rid, t["name"], t["colour"]))
            sequence.extend((line, sid, n) for n, sid in enumerate(paths[0], 1))

    hubs[7590938] = 7590938
    save("lines", ["id", "osm_id", "name", "colour"], lines)
    save("stations", ["id", "name", "transfer_id"],
         [(sid, name, hubs.get(sid)) for sid, name in stations.items()])
    save("line_stops", ["line_id", "station_id", "seq"], sequence)

    # Если вход относится к двум станциям, сверяем название на входе.
    names = {name: sid for sid, name in stations.items()}
    mapping = []
    for feature in json.loads(Path("data/doors.geojson").read_text(encoding="utf-8"))["features"]:
        props = feature["properties"]
        key, name = props["osm_id"], props["name"] or ""
        candidates = by_door[key]
        signed = names.get(name) or names.get(re.sub(r"\s*-\s*\d+$", "", name))
        if len(candidates) == 1:
            sid, source = next(iter(candidates)), "stop_area"
        elif signed and (not candidates or signed in candidates):
            sid, source = signed, "name"
        elif key == 1206756228:
            sid, source = names["Петроградская"], "inferred"
        else:
            print("No unique station:", key, name, candidates)
            continue
        mapping.append((key, sid, source))
    save("door_stations", ["door_id", "station_id", "source"], mapping)
    print(len(lines), "lines,", len(stations), "stations,", len(sequence), "stops,", len(mapping), "doors")


if __name__ == "__main__":
    main(sys.argv[1])
