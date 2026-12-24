"""Сборка проекта QGIS и экспорт карты в PDF и PNG."""
from pathlib import Path
import re
from qgis.core import (
    QgsApplication, QgsProject, QgsCoordinateReferenceSystem, QgsDataSourceUri,
    QgsVectorLayer, QgsFillSymbol, QgsMarkerSymbol, QgsPalLayerSettings,
    QgsTextFormat, QgsTextBufferSettings, QgsVectorLayerSimpleLabeling,
    QgsPrintLayout, QgsLayoutSize, QgsLayoutPoint, QgsLayoutItemMap,
    QgsLayoutItemLabel, QgsLayoutItemShape, QgsLayoutExporter, QgsReferencedRectangle,
    QgsRectangle, QgsWkbTypes, QgsLineSymbol,
)
from qgis.PyQt.QtGui import QFont, QColor
from qgis.PyQt.QtCore import Qt, QSize

QgsApplication.setPrefixPath("/usr", True)
app = QgsApplication([], False)
app.initQgis()
project = QgsProject.instance()
project.setTitle("Санкт-Петербург • Метро в радиусе 1 км")
project.setCrs(QgsCoordinateReferenceSystem("EPSG:32636"))
navy, teal, muted = "#123148", "#006e70", "#496576"
aqua, sand, dot, rule = "#74d2c2", "#f0e5cd", "#9f2d13", "#d0dede"


def layer(table, name, symbol, kind=QgsWkbTypes.MultiPolygon, where="", group=None):
    uri = QgsDataSourceUri()
    uri.setConnection("127.0.0.1", "55432", "metro", "reader", "map-demo")
    spatial = kind != QgsWkbTypes.NoGeometry
    uri.setDataSource("" if group else "project", table, "geom" if spatial else "", where, "id")
    if spatial:
        uri.setSrid("32636")
    uri.setWkbType(kind)
    item = QgsVectorLayer(uri.uri(False), name, "postgres")
    if not item.isValid():
        raise RuntimeError(item.error().summary())
    if symbol:
        item.renderer().setSymbol(symbol)
    project.addMapLayer(item, group is None)
    if group:
        group.addLayer(item).setItemVisibilityChecked(False)
    return item


def fill(color):
    return QgsFillSymbol.createSimple({"color": color, "outline_style": "no"})


base = layer("district", "Территория районов", fill(sand))
cover = layer("coverage", "В радиусе 1 км", fill(aqua))
def city(kind, title, symbol, wkb=QgsWkbTypes.MultiPolygon, scale=None, extra=""):
    item = layer("city_feature", title, symbol, wkb, f"kind = '{kind}' " + extra)
    item.setDisplayExpression("coalesce(name, address, subtype)")
    if scale:
        item.setScaleBasedVisibility(True)
        item.setMinimumScale(scale)
    return item


def label(item, field, size, color, scale=None, along=False, priority=5, placement=None):
    pal = QgsPalLayerSettings()
    pal.fieldName = field
    pal.placement = QgsPalLayerSettings.Curved if along else QgsPalLayerSettings.AroundPoint
    if placement is not None:
        pal.placement = placement
    pal.priority = priority
    pal.dist = 1.3 if not along else 0
    pal.obstacle = False
    if scale:
        pal.scaleVisibility = True
        pal.minimumScale = scale
    style = QgsTextFormat()
    style.setFont(QFont("DejaVu Sans", 8, QFont.Bold if priority == 10 else QFont.Normal))
    style.setSize(size)
    style.setColor(QColor(color))
    buffer = QgsTextBufferSettings()
    buffer.setEnabled(True)
    buffer.setSize(0.48)
    buffer.setColor(QColor("white"))
    style.setBuffer(buffer)
    pal.setFormat(style)
    item.setLabeling(QgsVectorLayerSimpleLabeling(pal))
    item.setLabelsEnabled(True)


parks = city("park", "Парки и сады", fill("#a4c975"))
parks.setOpacity(0.52)
water = city("water", "Реки, каналы и водоёмы", fill("#8bc3ef"))
buildings = city("building", "Здания и адреса", QgsFillSymbol.createSimple({
    "color": "#e7dbd2", "outline_color": "#ac9d92", "outline_width": "0.12"}), scale=22000)
major = "('motorway','trunk','primary','secondary','tertiary')"
minor = city("road", "Местные улицы", QgsLineSymbol.createSimple({
    "line_color": "#ffffff", "line_width": "0.42"}), QgsWkbTypes.LineString, 33000,
    "AND subtype NOT IN " + major)
streets = city("road", "Основные улицы и мосты", QgsLineSymbol.createSimple({
    "line_color": "#ffffff", "line_width": "0.32"}), QgsWkbTypes.LineString,
    extra="AND subtype IN " + major)
label(streets, "name", 8, muted, 24000, True)
label(minor, "name", 7, muted, 10000, True)
places = city("poi", "Городские объекты", QgsMarkerSymbol.createSimple({
    "name": "circle", "size": "1.7", "color": "#7b4294", "outline_color": "white",
    "outline_width": "0.25"}), QgsWkbTypes.Point, 18000)
label(places, "name", 8, "#60326c", 1800)
border = layer("summary", "Границы и показатели районов", QgsFillSymbol.createSimple({
    "style": "no", "outline_color": navy, "outline_width": "0.36"}))
points = layer("map_entrance", "Входы в метро", QgsMarkerSymbol.createSimple({
    "name": "circle", "size": "1.85", "color": dot, "outline_color": "white",
    "outline_width": "0.26"}), QgsWkbTypes.Point)
points.setDisplayExpression("station || coalesce(' • ' || ref, '')")
stations = layer("station_label", "Названия станций", QgsMarkerSymbol.createSimple({
    "name": "circle", "size": "0", "outline_style": "no", "color": "0,0,0,0"}), QgsWkbTypes.Point)
label(stations, "station", 7.2, "#822d1e", priority=10)
routes = layer("access_comparison", "Пешие пути • Аврора и Зоологический музей",
               QgsLineSymbol.createSimple({"line_color": "#244cbb", "line_width": "1.1"}),
               QgsWkbTypes.LineString, "osm_key IN ('r3272566','n12153910621')")
routes.setDisplayExpression("name")
project.layerTreeRoot().findLayer(routes.id()).setItemVisibilityChecked(False)
labels = QgsPalLayerSettings()
labels.fieldName = """replace("name", ' район', '')"""
labels.isExpression = True
labels.placement = QgsPalLayerSettings.Horizontal
labels.displayAll = True
labels.scaleVisibility = True
labels.maximumScale = 26000
fmt = QgsTextFormat()
fmt.setFont(QFont("DejaVu Sans", 10, QFont.Bold))
fmt.setSize(9)
fmt.setColor(QColor(navy))
halo = QgsTextBufferSettings()
halo.setEnabled(True)
halo.setSize(0.85)
halo.setColor(QColor("white"))
fmt.setBuffer(halo)
labels.setFormat(fmt)
border.setLabeling(QgsVectorLayerSimpleLabeling(labels))
border.setLabelsEnabled(True)


def statements(filename):
    # В этих файлах разделитель запросов встречается только в конце блока.
    sql = Path(filename).read_text(encoding="utf-8")
    sql = re.sub(r"^--.*$", "", sql, flags=re.MULTILINE)
    return [s.strip() for s in sql.split(";") if s.strip()]


# SQL слоёв хранится в самом проекте QGIS.
demo = project.layerTreeRoot().insertGroup(0, "Результаты SQL")
queries = statements("qgis_queries.sql")
checks = statements("project_queries.sql")[5]
queries.insert(5, "SELECT 1 AS id, qa.* FROM (" + checks + ") qa")
specs = [
    ("№ 1 · Без пересадки от Садовой", QgsWkbTypes.Point, "#6035ac", 14),
    ("№ 2 · Пересадочные узлы", QgsWkbTypes.Point, "#bc2165", 8),
    ("№ 3 · Музеи у Садовой", QgsWkbTypes.Point, "#173ea1", 4),
    ("№ 4 · Покрытие по районам", QgsWkbTypes.MultiPolygon, "#075c65", 4),
    ("№ 5 · Пешком дальше километра", QgsWkbTypes.LineString, "#2141bf", 12),
    ("№ 6 · Проверка входов (таблица)", QgsWkbTypes.NoGeometry, None, 1),
    ("№ 7 · Соседние входы", QgsWkbTypes.Point, "#a52053", 8),
    ("Вузы · Пути к самым частым станциям", QgsWkbTypes.LineString, "#7332b2", 40),
]
assert len(queries) == len(specs)
spatial = project.layerTreeRoot().insertGroup(1, "PostGIS · Пространственные запросы")
spatial_queries = statements("spatial_queries.sql")
spatial_specs = [
    ("№ 1 · Объекты в Александровском парке", QgsWkbTypes.Point, "#163baf", 15),
    ("№ 2 · Входы у Невского проспекта", QgsWkbTypes.Point, "#992366", 7),
    ("№ 3 · От театров до ближайших входов", QgsWkbTypes.LineString, "#712590", 11, "dash"),
    ("№ 4 · Пешие маршруты до Горьковской", QgsWkbTypes.LineString, "#2047bc", 5),
    ("№ 5 · Часть пути в Александровском парке", QgsWkbTypes.MultiLineString, "#8b217c", 17),
    ("№ 6 · По прямой через Большую Невку", QgsWkbTypes.LineString, "#b1320a", 1, "dash"),
]
assert len(spatial_queries) == len(spatial_specs)


def add_result(group, sql, title, kind, color, count, line_style="solid"):
    symbol = None
    if kind == QgsWkbTypes.Point:
        symbol = QgsMarkerSymbol.createSimple({
            "name": "circle", "size": "4", "color": color,
            "outline_color": "white", "outline_width": "0.55"})
    elif kind == QgsWkbTypes.MultiPolygon:
        symbol = QgsFillSymbol.createSimple({
            "style": "no", "outline_color": color, "outline_width": "0.75"})
    elif kind in (QgsWkbTypes.LineString, QgsWkbTypes.MultiLineString):
        symbol = QgsLineSymbol.createSimple({
            "line_color": color, "line_width": "1.1", "line_style": line_style})
    item = layer("(" + sql + ")", title, symbol, kind, group=group)
    if item.fields().indexOf("label") >= 0:
        item.setDisplayExpression('"label"')
        placement = {QgsWkbTypes.MultiPolygon: QgsPalLayerSettings.Horizontal,
                     QgsWkbTypes.LineString: QgsPalLayerSettings.Line,
                     QgsWkbTypes.MultiLineString: QgsPalLayerSettings.Line}.get(kind)
        label(item, "label", 9, color, priority=10, placement=placement)
    elif kind == QgsWkbTypes.LineString:
        item.setDisplayExpression('"name" || \' → \' || "station"')

for group, blocks, styles in [(demo, queries, specs), (spatial, spatial_queries, spatial_specs)]:
    for sql, style in zip(blocks, styles):
        add_result(group, sql, *style)

rows = sorted(border.getFeatures(), key=lambda row: -row["pct"])
pct = 100 * sum(r["covered_km2"] for r in rows) / sum(r["area_km2"] for r in rows)
extent = QgsRectangle(base.extent())
extent.combineExtentWith(points.extent())
extent.scale(1.075)
project.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(extent, project.crs()))

layout = QgsPrintLayout(project)
layout.initializeDefaults()
layout.setName("Метро • 1 км")
layout.pageCollection().pages()[0].setPageSize(QgsLayoutSize(297, 210))
project.layoutManager().addLayout(layout)


def place(item, x, y, w, h):
    layout.addLayoutItem(item)
    item.attemptResize(QgsLayoutSize(w, h))
    item.attemptMove(QgsLayoutPoint(x, y))
    return item


def text(x, y, width, height, value, size, bold=False, color=navy, align=Qt.AlignLeft):
    item = QgsLayoutItemLabel(layout)
    item.setText(value)
    font = QFont("DejaVu Sans")
    font.setPointSizeF(size)
    font.setBold(bold)
    item.setFont(font)
    item.setFontColor(QColor(color))
    item.setHAlign(align)
    item.setVAlign(Qt.AlignVCenter)
    place(item, x, y, width, height)


def rect(x, y, w, h, color, circle=False):
    item = QgsLayoutItemShape(layout)
    if circle:
        item.setShapeType(QgsLayoutItemShape.Ellipse)
    item.setSymbol(fill(color))
    place(item, x, y, w, h)


def percent(value):
    return f"{value:.2f} %".replace(".", ",")


frame = place(QgsLayoutItemMap(layout), 8, 29, 190, 160)
frame.setCrs(project.crs())
frame.setLayers([stations, points, border, streets, water, parks, cover, base])
frame.setKeepLayerSet(True)
frame.zoomToExtent(extent)
text(10, 5, 194, 6, "САНКТ-ПЕТЕРБУРГ     /     ЧЕТЫРЕ РАЙОНА", 9, True, teal)
text(10, 11, 222, 14, "Где до метро не больше 1 км?", 23, True)
text(221, 12, 65, 10, "19 декабря 2026 г.", 10, False, muted, Qt.AlignRight)
rect(10, 26, 277, 0.32, navy)
rect(201, 32, 0.32, 154, rule)
text(210, 31, 78, 16, percent(pct), 29, True, teal)
text(210, 48, 79, 6, "площади четырёх районов", 10, True)
text(210, 54, 79, 6, "в пределах 1 км от входа по прямой", 9, False, muted)
rect(210, 65, 77, 0.3, rule)
text(210, 69, 78, 7, "Доля площади по районам", 10, True)
for i, row in enumerate(rows):
    y = 79 + 13 * i
    text(210, y, 56, 6, row["name"].replace(" район", ""), 9.5)
    text(265, y, 22, 6, percent(row["pct"]), 9.5, True, navy, Qt.AlignRight)
    rect(210, y + 7, 77, 2.3, "#e4ecec")
    rect(210, y + 7, 77 * row["pct"] / 100, 2.3, teal)
rect(210, 134, 77, 0.3, rule)
text(210, 138, 78, 7, "Обозначения", 10, True)
for i, (color, caption) in enumerate([(dot, "Вход в метро по данным OSM"),
                                     (aqua, "До 1 км включительно"),
                                     (sand, "Дальше 1 км"), ("#8bc3ef", "Водоёмы"), ("#b4d38a", "Парки и сады")]):
    y = 146 + i * 6.5
    if i == 0:
        rect(212, y + 1.5, 3, 3, color, True)
    else:
        rect(210, y + 0.9, 7, 4.2, color)
    text(220, y, 68, 6, caption, 9.2)
text(210, 179, 79, 6, "* Название уточнено по расположению.", 8, False, muted)
text(210, 184, 79, 6, "Статус работы входов требует проверки.", 8, False, muted)
text(12, 34, 10, 6, "С", 10, True, navy, Qt.AlignHCenter)
text(12, 39, 10, 11, "↑", 20, True, navy, Qt.AlignHCenter)
# Длина отрезка в миллиметрах на макете для 1 км на местности.
km = 1000000 / frame.scale()
for i, color in enumerate([navy, teal]):
    rect(13 + i * km, 181, km, 1.6, color)
for i, label in enumerate(["0", "1", "2 км"]):
    text(7 + i * km, 174.5, 12, 6, label, 8.3, False, navy, Qt.AlignHCenter)
rect(10, 191, 277, 0.3, rule)
text(10, 194, 195, 7, "© Участники OpenStreetMap  •  ODbL 1.0  •  Выгрузка BBBike  •  openstreetmap.org/copyright", 8.3, False, muted)
text(203, 194, 84, 7, "WGS 84 / UTM 36N   ·   EPSG:32636   ·   м", 8.3, False, muted, Qt.AlignRight)
layout.refresh()
out = Path("results").resolve()
out.mkdir(exist_ok=True)
path = str(out / "metro.qgz")
if not project.write(path):
    raise RuntimeError(project.error())
# Проверяем подключения после повторного открытия проекта.
project.clear()
if not project.read(path):
    raise RuntimeError(project.error())
layers = list(project.mapLayers().values())
assert all(v.isValid() and v.providerType() == "postgres" for v in layers)
assert len(layers) == 12 + len(specs) + len(spatial_specs) and all(v.featureCount() > 0 for v in layers)
for title, kind, color, count, *_ in specs + spatial_specs:
    item = project.mapLayersByName(title)[0]
    features = list(item.getFeatures())
    assert len(features) == len({f["id"] for f in features}) == count, (title, len(features))
    if kind != QgsWkbTypes.NoGeometry:
        assert item.crs().authid() == "EPSG:32636" and not item.extent().isEmpty(), title
        assert all(f.hasGeometry() and not f.geometry().isEmpty() for f in features), title
    print(title, len(features))
assert len(list(project.mapLayersByName("Пешие пути • Аврора и Зоологический музей")[0].getFeatures())) == 2
assert project.mapLayersByName("Входы в метро")[0].featureCount() == 86
layout = project.layoutManager().printLayouts()[0]
exporter = QgsLayoutExporter(layout)
page = exporter.renderPageToImage(0, QSize(), 240)
if not page.save(str(out / "map.png"), "PNG"):
    raise RuntimeError("PNG export failed")
if exporter.exportToPdf(str(out / "map.pdf"), QgsLayoutExporter.PdfExportSettings()) != QgsLayoutExporter.Success:
    raise RuntimeError("PDF export failed")
print(f"Project reloaded, {len(layers)} PostGIS layers checked, both maps exported.")
