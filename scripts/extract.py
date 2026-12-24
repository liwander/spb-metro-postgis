"""Границы районов и входы в метро из OSM PBF."""
import json
import sys
from pathlib import Path

import osmium as osm

DISTRICTS = {1114193, 1114252, 1114902, 1114905}
factory = osm.geom.GeoJSONFactory()


def save(name, features):
    collection = {"type": "FeatureCollection", "features": sorted(
        features, key=lambda x: x["properties"]["osm_id"])}
    Path("data", name + ".geojson").write_text(
        json.dumps(collection, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(name, len(features))


def feature(geometry, osm_id, tags, keys):
    return {"type": "Feature", "geometry": json.loads(geometry),
            "properties": {"osm_id": osm_id, **{k: tags.get(k) for k in keys}}}


def main(pbf):
    districts, doors = [], []
    stream = (osm.FileProcessor(pbf)
              .with_areas(osm.filter.IdFilter(list(DISTRICTS)))
              .with_filter(osm.filter.EntityFilter(osm.osm.AREA | osm.osm.NODE))
              .with_filter(osm.filter.TagFilter(("railway", "subway_entrance"),
                                                ("admin_level", "5"))))
    for obj in stream:
        if obj.is_node() and obj.tags.get("railway") == "subway_entrance":
            doors.append(feature(factory.create_point(obj), obj.id, obj.tags,
                                 ["name", "entrance", "access", "ref"]))
        elif obj.is_area() and not obj.from_way() and obj.orig_id() in DISTRICTS:
            districts.append(feature(factory.create_multipolygon(obj), obj.orig_id(),
                                     obj.tags, ["name"]))
    if len(districts) != 4 or not doors:
        raise ValueError("Incomplete OSM extract")
    save("districts", districts)
    save("doors", doors)


if __name__ == "__main__":
    main(sys.argv[1])
