"""Расчёт кратчайших пеших путей до входов в метро."""
import csv
import gzip
import heapq
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import osmium as osm
import shapely as shp
from pyproj import Transformer

project = Transformer.from_crs(4326, 32636, always_xy=True).transform
SNAP = 50
DENIED = {'no', 'private', 'customers', 'military', 'delivery', 'agricultural'}
WAYS = {'footway', 'pedestrian', 'steps', 'path', 'living_street', 'residential',
        'service', 'unclassified', 'tertiary', 'secondary', 'primary', 'track'}


def allowed(t):
    if t.get('foot', t.get('access')) in DENIED:
        return False
    if t.get('area') == 'yes' or t.get('indoor') == 'yes' or t.get('sidewalk') == 'separate':
        return False
    return t.get('highway') in WAYS or (t.get('highway') == 'cycleway'
                                         and t.get('foot') in ('yes', 'designated'))


def graph(pbf):
    # По обратным рёбрам можно запустить один поиск сразу от всех входов.
    coords, edges = {}, defaultdict(list)
    blocked = {n.id for n in osm.FileProcessor(pbf, osm.osm.NODE)
               .with_filter(osm.filter.KeyFilter('barrier', 'foot', 'access'))
               if n.tags.get('foot', n.tags.get('access')) in DENIED
               or n.tags.get('barrier') in ('wall', 'fence')}
    for w in (osm.FileProcessor(pbf).with_locations()
              .with_filter(osm.filter.EntityFilter(osm.osm.WAY))
              .with_filter(osm.filter.KeyFilter('highway'))):
        if not allowed(w.tags):
            continue
        direction = w.tags.get('oneway:foot')
        previous = None
        for n in w.nodes:
            if (n.ref in blocked or not n.location.valid() or
                    not (30.12 < n.lon < 30.48 and 59.86 < n.lat < 60.02)):
                previous = None
                continue
            if n.ref not in coords:
                coords[n.ref] = project(n.lon, n.lat)
            if previous is not None and previous != n.ref:
                distance = math.dist(coords[previous], coords[n.ref])
                if direction != '-1':
                    edges[n.ref].append((previous, distance))
                if direction not in ('yes', '1', 'true'):
                    edges[previous].append((n.ref, distance))
            previous = n.ref
    return coords, edges


def features(filename):
    return json.loads(Path('data', filename + '.geojson').read_text(encoding='utf8'))['features']


def main(pbf):
    coords, edges = graph(pbf)
    # В индекс входят и вершины из несвязанных частей графа.
    grid = defaultdict(list)
    vertices = set(edges) | {v for neighbors in edges.values() for v, _ in neighbors}
    for v in vertices:
        x, y = coords[v]
        grid[int(x // SNAP), int(y // SNAP)].append(v)

    def snap(point):
        i, j = (int(t // SNAP) for t in point)
        d, v = min(((math.dist(point, coords[v]), v)
                    for x in range(i - 1, i + 2) for y in range(j - 1, j + 2)
                    for v in grid.get((x, y), ())), default=(math.inf, None))
        return v if d <= SNAP else None

    queue, best, parent, destinations = [], {}, {}, {}
    for item in features('doors'):
        tags = item['properties']
        if tags['access'] == 'no' or tags['entrance'] == 'exit':
            continue
        key = tags['osm_id']
        point = project(*item['geometry']['coordinates'])
        v = snap(point)
        if v is not None:
            destinations[key] = point
            heapq.heappush(queue, (math.dist(point, coords[v]), key, v, -1))
    while queue:
        distance, key, v, via = heapq.heappop(queue)
        if v in best:
            continue
        best[v], parent[v] = (distance, key), via
        for u, weight in edges.get(v, ()):
            if u not in best:
                heapq.heappush(queue, (distance + weight, key, u, v))

    area = shp.union_all([shp.geometry.shape(f['geometry']) for f in features('districts')])
    shp.prepare(area)
    routes, missing = 0, 0
    with gzip.open('data/city.csv.gz', 'rt', encoding='utf8') as src, \
         gzip.open('data/walk.csv.gz', 'wt', encoding='utf8', newline='') as dest:
        out = csv.writer(dest)
        for osm_key, kind, _, _, _, geometry in csv.reader(src):
            if kind != 'poi':
                continue
            origin = shp.from_geojson(geometry)
            if not area.covers(origin):
                continue
            xy = project(origin.x, origin.y)
            v = snap(xy)
            if v not in best:
                missing += 1
                continue
            length, key = best[v]
            route = [xy]
            while v != -1:
                route.append(coords[v])
                v = parent[v]
            route.append(destinations[key])
            assert abs(shp.LineString(route).length - length - math.dist(xy, route[1])) < 1e-5
            out.writerow([osm_key, key, shp.to_wkt(shp.LineString(route), rounding_precision=4)])
            routes += 1
    print(len(vertices), 'vertices,', len(destinations), 'entrances,', routes,
          'routes,', missing, 'unmatched POIs')


if __name__ == '__main__':
    main(sys.argv[1])
