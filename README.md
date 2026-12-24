# Метро Петербурга

API на FastAPI и PostGIS помогает найти вход в метро, выбрать поездку между станциями и посмотреть пеший путь от городского объекта.

## Запуск

Нужны Docker и Docker Compose. Запустите сервисы из каталога репозитория.

```sh
docker compose up -d --build --wait
```

Откройте [Swagger UI](http://127.0.0.1:8000/docs). Выберите запрос, нажмите **Try it out**, задайте параметры и нажмите **Execute**. PostgreSQL при первом запуске загрузит данные из `data/`.

Если стандартные порты заняты, укажите свободные в локальном `.env`. Например, `METRO_DB_PORT=55433` для базы и `METRO_API_PORT=8001` для API.

## Что попробовать

| Вопрос | Запрос |
|---|---|
| Где ближайшие входы? | `GET /entrances/nearby?lon=30.3203&lat=59.9269&radius_m=500` |
| Как доехать от «Садовой» до «Площади Ленина»? | `GET /trips?from_station_id=2627502&to_station_id=7590942` |
| Какие музеи рядом с «Садовой»? | `GET /stations/2627502/museums?radius_m=500` |
| Как дойти от «Авроры» до метро? | Найдите крейсер через `GET /places?name=Аврора`, затем подставьте его `id` в `GET /places/{place_id}/metro-access` |

Идентификаторы станций можно найти через `GET /stations?name=Садовая`. Поездки учитывают до одной пересадки. Пешие пути рассчитаны заранее для четырёх районов. Для остальных объектов доступно расстояние по прямой.

## База и карта

QGIS и pgAdmin подключаются к базе `metro` на `127.0.0.1:55432` под пользователем `reader` с паролем `map-demo`. Если изменили `METRO_DB_PORT`, укажите новый порт в настройках подключения.

[Карта в браузере](results/metro.html) · [Проект QGIS](results/metro.qgz) · [Отчёт](results/report.pdf) · [Пространственные запросы](spatial_queries.sql)

Данные © [участники OpenStreetMap](https://www.openstreetmap.org/copyright), [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Источник — [BBBike SanktPetersburg](https://download.bbbike.org/osm/bbbike/SanktPetersburg/), снимок от 19.12.2026, 00:00 UTC. API использует этот снимок и не показывает расписание или текущее состояние входов.
