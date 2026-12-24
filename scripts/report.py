"""Отчёт по снимку OSM от 19.12.2026."""
import psycopg2
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import simpleSplit

for alias, font in [("R", "DejaVuSans"), ("B", "DejaVuSans-Bold"), ("M", "DejaVuSansMono")]:
    pdfmetrics.registerFont(TTFont(alias, f"/usr/share/fonts/truetype/dejavu/{font}.ttf"))
c = canvas.Canvas("results/report.pdf", pagesize=A4)
c.setTitle("Близость к метро в четырёх районах Санкт-Петербурга")
c.setAuthor("Курсовой проект • СПбГУ")
W, H = A4
L, R = 44, W - 44
ink, teal, gray, pale = "#123148", "#006e70", "#496576", "#e7f4f1"


def line(x, y, value, size=10.5, font="R", color=ink, right=False):
    c.setFillColor(HexColor(color))
    c.setFont(font, size)
    (c.drawRightString if right else c.drawString)(x, H-y, value)


def box(x, y, w, h, color=pale):
    c.setFillColor(HexColor(color))
    c.rect(x, H-y-h, w, h, fill=1, stroke=0)


def para(y, value, size=10.3, x=L, width=R-L, leading=15, color=ink):
    for part in simpleSplit(value, "R", size, width):
        line(x, y, part, size, "R", color)
        y += leading
    return y


def head(number, title):
    line(L, 39, "СПбГУ    /    ГЕОПРОСТРАНСТВЕННЫЕ БАЗЫ ДАННЫХ", 8.5, "B", teal)
    line(R, 39, "КУРСОВОЙ ПРОЕКТ     •     2026", 8.5, "B", gray, True)
    box(L, 51, R-L, 1, ink)
    line(L, 88, title, 21, "B")
    box(L, 792, R-L, 0.6, gray)
    line(L, 811, "Санкт-Петербург    /    Метрополитен    /    Снимок OSM от 19.12.2026", 8.4, "R", gray)
    line(R, 811, f"0{number}   /   04", 8.4, "B", teal, True)


def section(y, value):
    line(L, y, value, 13.2, "B", teal)


def table(y, rows, offsets, row_h=22):
    for i, row in enumerate(rows):
        if i == 0 or i % 2 == 0:
            box(L, y, R-L, row_h, ink if i == 0 else "#f0f5f5")
        for j, (v, offset) in enumerate(zip(row, offsets)):
            line(L + offset, y + row_h/2 + 3.3, v, 9.2, "B" if i == 0 else "R",
                 "#ffffff" if i == 0 else ink, j != 0)
        y += row_h
    return y


head(1, "Насколько близко метро?")
para(117, "Какая доля площади четырёх районов Санкт-Петербурга находится в пределах 1 км по прямой от входа в метро? Входы одной станции могут быть разнесены по разным улицам. Поэтому единицей наблюдения служит отдельный узел входа.", 11, leading=16)
box(L, 180, R-L, 68)
line(L+12, 222, "62,77 %", 26, "B", teal)
para(204, "В радиусе 1 км лежит 45,665 из 72,751 км². Доля меняется от 43,89 % в Василеостровском районе до 74,34 % в Центральном.", 10.1, L+159, R-L-167, 14)
section(278, "Территория и источник")
y = para(300, "Выбраны четыре смежных района по обе стороны Невы. Их границы целиком входят в выгрузку BBBike SanktPetersburg. Время снимка из заголовка PBF — 19 декабря 2026 г., 00:00 UTC. Автор данных — участники OpenStreetMap. Лицензия ODbL 1.0 распространяется и на приложенную выборку.")
y = para(y+8, "Из PBF извлечены четыре отношения административных границ уровня 5 и все 288 узлов railway=subway_entrance в пределах выгрузки. Исходные GeoJSON хранят долготу и широту в градусах WGS 84 (EPSG:4326). При загрузке ST_Transform переводит геометрию в UTM 36N (EPSG:32636), где единицей длины служит метр.")
section(y+17, "Модель данных")
y += 31
for x, w, title, lines in [
    (L, 203, "district  ·  4 района", ["id  ·  bigint, PK, OSM relation", "name  ·  text, UNIQUE", "geom  ·  MultiPolygon, 32636"]),
    (L+258, 249, "door  ·  288 узлов", ["id  ·  bigint, PK, OSM node", "district_id  ·  FK → district.id", "station_id  ·  FK → metro.station.id", "geom  ·  Point, 32636"])]:
    box(x, y, w, 101, "#eff5f5")
    line(x+10, y+19, title, 10.5, "B", ink)
    for i, s in enumerate(lines):
        line(x+10, y+39+i*15, s, 9, "R", gray)
line(L+213, y+53, "1 → N", 10, "B", teal)
y = para(y+121, "В схеме project четыре таблицы. Районы и входы связаны по district_id. У входов за пределами районов это поле пустое. Таблица city_feature хранит 56 197 городских объектов, а walk связывает объект с входом через пешеходный маршрут.")
box(L, y+1, R-L, 31)
line(L+10, y+21, "metro.station   1  →  N   metro.line_stop (seq)   N  ←  1   metro.line", 10.4, "B", teal)
y = para(y+51, "Из маршрутов OSM получены 72 станции и 6 линий. В line_stop есть 73 записи, так как «Технологический институт» относится к двум линиям. Разность позиций seq даёт число перегонов. Из 288 узлов со станцией связаны 287. У «Фрунзенской» связь не подтверждена.")
for i, (caption, url) in enumerate([("Выгрузка BBBike", "https://download.bbbike.org/osm/bbbike/SanktPetersburg/"), ("Условия OSM", "https://www.openstreetmap.org/copyright")]):
    line(L, 754+16*i, caption, 8.6, "B", gray)
    line(L+100, 754+16*i, url, 8.6, "R", teal)
    c.linkURL(url, (L+100, H-758-16*i, R, H-743-16*i))
assert y < 751, y
c.showPage()

head(2, "От узлов к площади")
section(120, "01    Какие точки считать входами")
y = para(143, "Из 288 узлов исключены 74 с пометкой entrance=exit и два с access=no. В основном сценарии оставлены 212 возможных входов, включая узлы без тега entrance. Статус работы в день поездки по этим данным установить нельзя.")
y = para(y+6, "ST_Covers связывает точку с районом и включает границу. Для общей границы предусмотрен выбор меньшего ID. Проверка через ST_Intersects и ST_Contains не нашла пограничных точек. Внутри четырёх районов лежат 90 узлов, из них 59 прошли фильтр. Ещё 27 входов снаружи находятся в пределах 1 км от границ.")
section(y+16, "02    Как вычислить долю")
y = para(y+38, "Радиус 1 км соответствует 12,5 минуты ходьбы при 4,8 км/ч по прямой. Для каждого района ST_DWithin находит входы в пределах радиуса от его полигона. ST_Buffer строит круги с 16 отрезками на четверть окружности. ST_Union объединяет их, поэтому пересечения учитываются один раз. ST_Intersection обрезает результат по границе района.")
box(L, y+3, R-L, 37)
line(L+12, y+26, "Доля = 100 × площадь объединённых зон в районе / площадь района", 10.7, "B", teal)
y = para(y+63, "ST_Area возвращает м². Для перевода в км² результат делится на миллион. Общая доля вычисляется по суммам площадей, чтобы каждый квадратный метр имел равный вес. Материализованное представление coverage хранит четыре итоговых полигона для QGIS.")
section(y+16, "03    Контроль и план запроса")
y = para(y+38, "Все геометрии валидны, SRID равен 32636. Повторов ID, совпадающих точек и нарушений внешнего ключа нет. У четырёх узлов отсутствует название. Столбец district_id пуст у 198 внешних узлов. Повторный расчёт по единому контуру четырёх районов дал ту же площадь с расхождением менее 1 м².")
y = para(y+6, "В запросе 7 поиск соседей узла 92715802 у «Садовой» вернул восемь других узлов. EXPLAIN ANALYZE показал поиск по первичному ключу и GiST-индексу door_geom_gist. После отбора по прямоугольнику ST_DWithin проверяет точное расстояние.")
section(y+16, "04    Как повторить расчёт")
y = para(y+38, "Из корня распакованного проекта запустите Docker Compose. При первом запуске init.sql создаёт схему и загружает GeoJSON и фоновые слои через load.sql. Затем выполните запросы и проверку.")
for command in ["docker compose up -d --wait db", "docker compose exec -T db psql -U reader -d metro -f /work/project_queries.sql", "docker compose exec -T db psql -U reader -d metro -f /work/verify.sql"]:
    line(L, y+5, command, 9, "M", teal)
    y += 15
assert y < 787, y
c.showPage()

head(3, "Различия между районами")
c.drawImage("results/map.png", L-9, H-101-(R-L+18)*210/297, R-L+18, (R-L+18)*210/297)
y = table(478, [
    ["Район", "Входы внутри", "Всего, км²", "В зоне, км²", "Доля, %"],
    ["Центральный", "21", "17,695", "13,155", "74,34"],
    ["Петроградский", "16", "19,639", "13,823", "70,39"],
    ["Адмиралтейский", "12", "13,792", "9,196", "66,68"],
    ["Василеостровский", "10", "21,626", "9,491", "43,89"],
    ["Все четыре района", "59", "72,751", "45,665", "62,77"]], [8, 217, 313, 411, 496], 20)
y = para(y+20, "В Центральном районе покрыто почти три четверти площади, в Василеостровском — меньше половины. Без 27 внешних входов площадь покрытия сократилась бы на 2,605 км². На карте подпись «Фрунзенская» предположительная, работа входа не подтверждена.")
y = para(y+6, "При 500 м доля составляет 24,98 %, при 800 м — 48,32 %. Если при 1 км оставить только явно обозначенные входы (entrance=yes или entrance=entrance), получится 62,00 %. Выбор радиуса влияет на результат сильнее, чем способ обработки пропусков.")
y = para(y+6, "В площадь входят акватории и промышленные зоны. До ближайшего входа через Неву может потребоваться обход по мосту. На следующей странице сравним расстояния от отдельных объектов. Выводы о жителях потребовали бы данных о населении домов.")
assert y < 790, y
c.showPage()


def aurora():
    """Фрагмент карты с двумя путями от «Авроры»."""
    with psycopg2.connect(host="127.0.0.1", port=55432, dbname="metro",
                          user="reader", password="map-demo") as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT ST_AsGeoJSON(geom)::json, ST_AsGeoJSON(nearest)::json
                FROM project.access_comparison WHERE osm_key='r3272566'
            """)
            route, target = (v["coordinates"] for v in cur.fetchone())
            cur.execute("""
                SELECT kind, ST_AsGeoJSON(geom)::json
                FROM project.city_feature WHERE kind IN ('water','road','park')
                AND geom && ST_MakeEnvelope(350000,6649120,352600,6649850,32636)
                ORDER BY CASE kind WHEN 'park' THEN 1 WHEN 'water' THEN 2 ELSE 3 END
            """)
            context = cur.fetchall()

    def xy(pt):
        return L + (pt[0]-350000)*(R-L)/2600, H-278+(pt[1]-6649120)*(R-L)/2600

    def path(coords, color, width=0):
        shape = c.beginPath()
        for ring in coords:
            shape.moveTo(*xy(ring[0]))
            for point in ring[1:]:
                shape.lineTo(*xy(point))
            if not width:
                shape.close()
        c.setFillColor(HexColor(color))
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(width)
        c.drawPath(shape, stroke=int(bool(width)), fill=int(not width))

    box(L,136,R-L,142,"#eeeee8")
    c.saveState()
    clip = c.beginPath()
    clip.rect(L,H-278,R-L,142)
    c.clipPath(clip,stroke=0)
    for kind, geometry in context:
        if kind == "road":
            path([geometry["coordinates"]],"#ffffff",1.3)
        else:
            for polygon in geometry["coordinates"]:
                path(polygon,"#a2d0ec" if kind=="water" else "#cee2bb")
    c.setDash(4,3)
    path([[route[0],target]],"#a63a22",2)
    c.setDash()
    path([route],"#284fb0",2.3)
    for pt, color in [(route[0],ink),(route[-1],"#284fb0"),(target,"#a63a22")]:
        c.setFillColor(HexColor(color))
        c.circle(*xy(pt),3.7,fill=1,stroke=0)
    c.restoreState()
    line(L+12,174,"Горьковская",9,"B","#203b84")
    line(L+215,203,"«Аврора»",9,"B",ink)
    line(R-10,232,"Площадь Ленина",9,"B","#8b301a",True)
    box(L+12,264,500*(R-L)/2600,1.8,ink)
    line(L+12,259,"500 м",8,"B",ink)


head(4, "Километр по карте и по улицам")
section(119, "От крейсера «Аврора» до метро")
aurora()
line(L,294,"Пунктир  ·  995 м по прямой",9.5,"B","#a63a22")
line(R,294,"Синий  ·  1 498 м по сети",9.5,"B","#284fb0",True)
y = para(316, "По прямой ближе всего вход на «Площадь Ленина» на другом берегу Большой Невки. По улицам кратчайший найденный путь ведёт к «Горьковской» на том же берегу. Выбор станции меняется, а путь выходит за пределы километра.")
section(y+15, "Как построены маршруты")
y = para(y+36, "Скрипт walk.py связывает соседние узлы пешеходных путей OSM. Вес ребра равен длине в метрах. Алгоритм Дейкстры на обратном графе от всех привязанных входов находит кратчайший путь для каждого объекта. Начало и конец соединены с ближайшими узлами сети отрезками до 50 м. Их длина входит в итог.")
y = para(y+6, "Таблица walk связывает city_feature и door. Для 432 из 4 928 точек нет привязки или связного пути. Обе оценки ниже относятся к одним и тем же 4 496 точкам с маршрутом. Последний столбец показывает, сколько точек попало в радиус, но выбыло при расчёте по сети.")
y = table(y+2, [
    ["Район", "С путём", "≤ 1 км по прямой", "≤ 1 км по сети", "Выбыло"],
    ["Центральный","1 798","1 667","1 487","180"],
    ["Петроградский","901","802","704","98"],
    ["Адмиралтейский","1 046","794","647","147"],
    ["Василеостровский","751","543","440","103"],
    ["Все четыре района","4 496","3 806","3 278","528"]], [8,190,310,422,496], 19)
y = para(y+18, "Доля объектов в пределах километра составила 84,65 % по прямой и 72,91 % по сети. Показатель 62,77 % на предыдущей странице относится к площади. Точки OSM распределены неравномерно, в центре их особенно много.")
y = para(y+4, "Модель упрощает проходы через дворы, привязку к зданиям и режим работы входов. Время ожидания на переходах не учитывается. Данные © участники OpenStreetMap, ODbL 1.0.")
assert y < 790, y
c.save()
