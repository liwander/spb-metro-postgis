from collections.abc import Iterator
from typing import Annotated, Literal

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse
from psycopg.rows import dict_row
from pydantic import BaseModel

import queries


class Station(BaseModel):
    id: int
    name: str
    lines: list[int]


class DirectStation(BaseModel):
    station_id: int
    name: str
    line_id: int
    line_name: str
    stops: int


class MapPoint(BaseModel):
    id: int
    longitude: float
    latitude: float
    distance_m: int


class Entrance(MapPoint):
    station_id: int | None
    station: str | None
    ref: str | None


class Museum(MapPoint):
    name: str
    entrance_id: int
    entrance_ref: str | None


class TripLeg(BaseModel):
    line_id: int
    line_name: str
    from_station: str
    to_station: str
    toward: str
    stops: int


class Trip(BaseModel):
    transfers: int
    stops: int
    legs: list[TripLeg]


class Place(BaseModel):
    id: int
    name: str
    subtype: str
    longitude: float
    latitude: float
    has_walk: bool


class LineGeometry(BaseModel):
    type: Literal["LineString"]
    coordinates: list[tuple[float, float]]


class AccessRoute(BaseModel):
    entrance_id: int
    entrance_ref: str | None
    station: str | None
    distance_m: int
    geometry: LineGeometry


class PlaceAccess(BaseModel):
    id: int
    name: str
    straight: AccessRoute
    walking: AccessRoute | None


app = FastAPI(
    title="Метро Петербурга",
    version="1.1.0",
    description=(
        "Входы в метро, поездки с пересадкой и пешие пути от городских объектов. "
        "Данные снимка от 19.12.2026 © [участники OpenStreetMap]"
        "(https://www.openstreetmap.org/copyright), ODbL 1.0."
    ),
)


def get_db() -> Iterator[psycopg.Connection]:
    with psycopg.connect(
        connect_timeout=3,
        autocommit=True,
        row_factory=dict_row,
        options="-c default_transaction_read_only=on -c statement_timeout=5000",
    ) as connection:
        yield connection


Database = Annotated[psycopg.Connection, Depends(get_db)]
StationId = Annotated[int, Path(ge=1, le=2**63 - 1, description="ID из списка станций")]
PlaceId = Annotated[int, Path(ge=1, le=2**31 - 1, description="ID из /places")]
Radius = Annotated[int, Query(ge=1, le=5000, description="Радиус поиска в метрах")]


@app.exception_handler(psycopg.OperationalError)
@app.exception_handler(psycopg.errors.QueryCanceled)
async def database_unavailable(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": "База данных временно недоступна"})


def check_station(db: psycopg.Connection, station_id: int) -> None:
    if db.execute("SELECT id FROM metro.station WHERE id = %s", (station_id,)).fetchone() is None:
        raise HTTPException(status_code=404, detail="Станция не найдена")


@app.get("/", include_in_schema=False)
def home() -> RedirectResponse:
    return RedirectResponse("/docs")


@app.get("/health", tags=["Сервис"], summary="Готовность API и базы данных")
def health(db: Database) -> dict[str, str]:
    if db.execute("SELECT id FROM metro.station LIMIT 1").fetchone() is None:
        raise HTTPException(status_code=503, detail="Справочник станций пуст")
    return {"status": "ok"}


@app.get("/stations", tags=["Метро"], summary="Найти станцию по названию")
def stations(
    db: Database,
    name: Annotated[str, Query(max_length=100, description="Часть названия станции")] = "",
) -> list[Station]:
    return db.execute(queries.STATIONS, {"name": name.strip()}).fetchall()


@app.get(
    "/stations/{station_id}/direct",
    tags=["Метро"],
    summary="Куда доехать без пересадки",
    responses={404: {"description": "Станция не найдена"}},
)
def direct_stations(station_id: StationId, db: Database) -> list[DirectStation]:
    check_station(db, station_id)
    return db.execute(queries.DIRECT_STATIONS, {"station_id": station_id}).fetchall()


@app.get("/entrances/nearby", tags=["Метро"], summary="Входы рядом с координатами")
def nearby_entrances(
    db: Database,
    lon: Annotated[float, Query(ge=29, le=31, description="Долгота в окрестностях Петербурга, WGS 84")],
    lat: Annotated[float, Query(ge=59, le=61, description="Широта в окрестностях Петербурга, WGS 84")],
    radius_m: Radius = 1000,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> list[Entrance]:
    return db.execute(
        queries.NEARBY_ENTRANCES, {"lon": lon, "lat": lat, "radius_m": radius_m, "limit": limit}
    ).fetchall()


@app.get(
    "/stations/{station_id}/museums",
    tags=["Город"],
    summary="Музеи рядом со станцией",
    responses={404: {"description": "Станция не найдена"}},
)
def museums(station_id: StationId, db: Database, radius_m: Radius = 500) -> list[Museum]:
    check_station(db, station_id)
    return db.execute(queries.MUSEUMS, {"station_id": station_id, "radius_m": radius_m}).fetchall()


@app.get(
    "/trips",
    tags=["Метро"],
    summary="Поездки между станциями",
    description="До одной пересадки. Варианты отсортированы по числу пересадок и перегонов.",
    responses={404: {"description": "Станция не найдена"}},
)
def trips(
    db: Database,
    from_station_id: Annotated[int, Query(ge=1, le=2**63 - 1, description="ID станции отправления")],
    to_station_id: Annotated[int, Query(ge=1, le=2**63 - 1, description="ID станции назначения")],
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> list[Trip]:
    check_station(db, from_station_id)
    if from_station_id == to_station_id:
        return []
    check_station(db, to_station_id)
    return db.execute(
        queries.TRIPS, {"from_id": from_station_id, "to_id": to_station_id, "limit": limit}
    ).fetchall()


@app.get("/places", tags=["Город"], summary="Поиск городских объектов")
def places(
    db: Database,
    name: Annotated[str, Query(max_length=100, description="Часть названия объекта")] = "",
    subtype: Annotated[str, Query(max_length=50, description="Тип OSM, например museum или theatre")] = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[Place]:
    return db.execute(
        queries.PLACES, {"name": name.strip(), "subtype": subtype.strip().lower(), "limit": limit}
    ).fetchall()


@app.get(
    "/places/{place_id}/metro-access",
    tags=["Город"],
    summary="От объекта до метро по прямой и пешком",
    description=(
        "Сравнивает ближайший вход по прямой и вход в конце кратчайшего найденного маршрута. "
        "Обе линии возвращаются в GeoJSON. Если пеший путь в базе отсутствует, walking равен null."
    ),
    responses={404: {"description": "Объект не найден"}},
)
def place_access(place_id: PlaceId, db: Database) -> PlaceAccess:
    result = db.execute(queries.PLACE_ACCESS, {"place_id": place_id}).fetchone()
    if result is None:
        raise HTTPException(status_code=404, detail="Объект не найден")
    return result
