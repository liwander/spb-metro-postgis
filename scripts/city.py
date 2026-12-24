"""Фоновые слои карты из выгрузки BBBike."""
import csv
import gzip
import sys
from collections import Counter

import osmium as osm
import shapely as shp
from shapely.ops import polygonize, unary_union

# Рамка в координатах WGS 84.
frame = shp.box(30.145, 59.882, 30.443, 59.997)
shp.prepare(frame)
factory = osm.geom.GeoJSONFactory()
kinds = Counter()
roads = {"motorway", "trunk", "primary", "secondary", "tertiary", "residential",
         "living_street", "unclassified", "pedestrian"}
places = {"school", "university", "college", "hospital", "clinic", "library",
          "theatre", "cinema", "pharmacy", "cafe", "restaurant", "kindergarten"}
tourism = {"museum", "attraction", "gallery", "viewpoint"}


def emit(kind, key, subtype, name, addr, geom):
    if geom.is_empty or not frame.intersects(geom):
        return
    if not geom.is_valid:
        geom = shp.make_valid(geom)
    if kind in ("water", "park", "building"):
        parts = [g for g in shp.get_parts(geom) if g.geom_type == "Polygon"]
        if not parts:
            return
        geom = shp.MultiPolygon(parts)
    output.writerow([key, kind, subtype, name, addr, shp.to_geojson(geom)])
    kinds[kind] += 1


def poi(tags):
    for k, options in (("amenity", places), ("tourism", tourism),
                       ("shop", {"supermarket", "mall"})):
        if tags.get(k) in options:
            return tags[k]


def extract(pbf):
    # Русло Невы выходит за рамку выгрузки, поэтому замыкаем берега по её краям.
    # Нужный полигон определяем по осевой линии реки.
    banks, axes = [], []
    members = set()
    for r in osm.FileProcessor(pbf, osm.osm.RELATION).with_filter(osm.filter.IdFilter([2599821])):
        members.update(m.ref for m in r.members if m.type == 'w')
    stream = (osm.FileProcessor(pbf).with_areas()
              .with_filter(osm.filter.KeyFilter("highway", "building", "natural", "leisure",
                                                "amenity", "tourism", "shop", "waterway")))
    for o in stream:
        t = o.tags
        name = t.get('name:ru') or t.get('name') or ''
        addr = ', '.join(filter(None, (t.get('addr:street'), t.get('addr:housenumber'))))
        if o.is_way():
            if len(o.nodes) < 2 or not (t.get('highway') in roads or t.get('waterway') == 'river'):
                continue
            if not all(n.location.valid() for n in o.nodes):
                continue
            g = shp.from_geojson(factory.create_linestring(o))
            if t.get('highway') in roads:
                emit("road", f'w{o.id}', t["highway"], name, "", g)
            if t.get('waterway') == 'river' and name == 'Нева':
                axes.append(g)
            continue
        category = poi(t) if name else None
        if o.is_node():
            if category:
                emit("poi", f'n{o.id}', category, name, addr, shp.Point(o.location.lon, o.location.lat))
            continue
        if not o.is_area():
            continue
        key = ('w' if o.from_way() else 'r') + str(o.orig_id())
        if key == 'r2599821':
            continue
        if 'building' in t and t['building'] != 'no':
            kind, subtype = "building", t["building"]
        elif t.get('natural') == 'water' or t.get('waterway') == 'riverbank':
            kind, subtype = "water", t.get("water", "water")
        elif t.get('leisure') in ('park', 'garden'):
            kind, subtype = 'park', t['leisure']
        elif category:
            kind = None
        else:
            continue
        if o.num_rings()[0] == 0:
            continue  # Неполный мультиполигон на краю выгрузки.
        g = shp.from_geojson(factory.create_multipolygon(o))
        if not frame.intersects(g):
            continue
        if kind:
            emit(kind, key, subtype, name, addr, g)
        if category:
            emit("poi", key, category, name, addr, g.representative_point())

    ways = (osm.FileProcessor(pbf).with_locations()
            .with_filter(osm.filter.EntityFilter(osm.osm.WAY))
            .with_filter(osm.filter.IdFilter(list(members))))
    for w in ways:
        if len(w.nodes) > 1 and all(n.location.valid() for n in w.nodes):
            banks.append(shp.from_geojson(factory.create_linestring(w)).intersection(frame))
    channel = unary_union(axes)
    for poly in polygonize(unary_union([frame.boundary, *banks])):
        if poly.area < frame.area * .15 and poly.intersection(channel).length > .001:
            print("Neva", poly.bounds, poly.area)
            emit("water", "r2599821", "river", "Нева", "", poly)


if __name__ == '__main__':
    with gzip.open("data/city.csv.gz", "wt", encoding="utf-8", newline="") as file:
        output = csv.writer(file)
        extract(sys.argv[1])
    print(kinds)
