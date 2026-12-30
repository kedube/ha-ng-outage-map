"""Read National Grid MA's public KUBRA StormCenter snapshot and sparse map tiles."""

import asyncio
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import aiohttp

STATE_URL = (
    "https://kubra.io/stormcenter/api/v1/stormcenters/"
    "9cb2e5b7-d321-4575-a552-4ae7078cbc31/views/"
    "ec79df5b-2c54-4fb9-a86a-b20775678236/currentState"
)
EARTH_MI = 3958.76
MAX_AGE = timedelta(minutes=20)

type Point = tuple[float, float]
type Ring = tuple[Point, ...]


@dataclass(frozen=True)
class Incident:
    """Details published for one incident or a group of outages."""

    town: str | None
    customers: str | None
    crew: str | None
    cause: str | None
    started: datetime | None
    etr: datetime | None


@dataclass(frozen=True)
class Marker:
    """A plotted location can represent several distinct outages."""

    lat: float
    lon: float
    miles: float
    count: int
    info: Incident
    incidents: tuple[Incident, ...]
    boundaries: tuple[Ring, ...] = ()


@dataclass(frozen=True)
class Snapshot:
    updated: datetime
    markers: tuple[Marker, ...]

    @property
    def count(self) -> int:
        return sum(m.count for m in self.markers)

    @property
    def nearest(self) -> Marker | None:
        return self.markers[0] if self.markers else None


def _timestamp(value: str | None) -> datetime | None:
    if not value or value.startswith("ETR-"):
        return None
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError:
        return None
    return stamp.astimezone(UTC) if stamp.tzinfo else None


def _label(value: dict | str | None) -> str | None:
    if isinstance(value, dict):
        value = value.get("EN-US") or value.get("orig")
    return value if isinstance(value, str) and value not in ("Null", "") else None


def _incident(desc: dict) -> Incident:
    affected = desc.get("cust_a") or {}
    customers = None
    if affected.get("mask"):
        customers = f"<{affected['mask']}"
    elif affected.get("val") is not None:
        customers = str(affected["val"])
    return Incident(
        town=_label(desc.get("town")),
        customers=customers,
        crew=_label(desc.get("crew_status")),
        cause=_label(desc.get("cause")),
        started=_timestamp(desc.get("start_time")),
        etr=_timestamp(desc.get("etr")),
    )


def _decode_path(encoded: str) -> tuple[Point, ...]:
    """Decode KUBRA's precision-5 coordinate deltas in latitude, longitude order."""
    index = 0

    def delta() -> int:
        nonlocal index
        number = 0
        for shift in range(0, 30, 5):
            if index >= len(encoded):
                raise ValueError("Incomplete outage coordinate")
            value = ord(encoded[index]) - 63
            index += 1
            if not 0 <= value <= 63:
                raise ValueError("Malformed outage coordinate")
            number |= (value & 31) << shift
            if value < 32:
                return (number >> 1) ^ -(number & 1)
        raise ValueError("Outage coordinate too long")

    lat = lon = 0
    points = []
    while index < len(encoded):
        lat += delta()
        lon += delta()
        if not (-9000000 <= lat <= 9000000 and -18000000 <= lon <= 18000000):
            raise ValueError("Invalid outage location")
        points.append((lat / 100000, lon / 100000))
    if not points:
        raise ValueError("Empty outage geometry")
    return tuple(points)


def _point(encoded: str) -> Point:
    return _decode_path(encoded)[0]


def _boundaries(geom: dict) -> tuple[Ring, ...]:
    """Keep valid area rings independently. A report may have only a pin."""
    areas = geom.get("a")
    if not isinstance(areas, list):
        return ()
    rings = []
    for encoded in areas:
        if not isinstance(encoded, str):
            continue
        try:
            ring = _decode_path(encoded)
        except ValueError:
            continue
        if len(set(ring)) >= 3:
            rings.append(ring)
    return tuple(rings)


def _distance(lat: float, lon: float, other_lat: float, other_lon: float) -> float:
    a, b = math.radians(lat), math.radians(other_lat)
    h = math.sin((b - a) / 2) ** 2 + (
        math.cos(a) * math.cos(b) * math.sin(math.radians(other_lon - lon) / 2) ** 2
    )
    return 2 * EARTH_MI * math.asin(math.sqrt(h))


def _tiles(lat: float, lon: float, radius: float) -> list[str]:
    """Cover the search circle's bounding box with Web Mercator quadkeys."""
    # At street scale KUBRA separates nearby incidents with different ETAs.
    # Bound the number of tiles for wider searches.
    zoom = next(
        z for limit, z in ((0.5, 15), (1, 14), (2.5, 13), (5, 12)) if radius <= limit
    )
    scale = 1 << zoom
    arc = radius / EARTH_MI
    dy = math.degrees(arc)
    dx = math.degrees(math.asin(math.sin(arc) / math.cos(math.radians(lat))))

    def column(longitude):
        return int((longitude + 180) / 360 * scale)

    def row(latitude):
        return int(
            (1 - math.asinh(math.tan(math.radians(latitude))) / math.pi) * scale / 2
        )

    return [
        "".join(str(((x >> i) & 1) + 2 * ((y >> i) & 1)) for i in reversed(range(zoom)))
        for x in range(column(lon - dx), column(lon + dx) + 1)
        for y in range(row(lat + dy), row(lat - dy) + 1)
    ]


def _markers(
    tiles: list[list[dict]], lat: float, lon: float, radius: float
) -> tuple[Marker, ...]:
    markers = []
    for tile in tiles:
        for item in tile:
            geom = item["geom"]
            y, x = _point(geom["p"][0])
            miles = _distance(lat, lon, y, x)
            if miles > radius:
                continue
            desc = item["desc"]
            count = int(desc["n_out"])
            if count < 1:
                raise ValueError("Invalid outage count")
            children = tuple(_incident(o) for o in desc.get("outages") or ())
            markers.append(
                Marker(y, x, miles, count, _incident(desc), children, _boundaries(geom))
            )
    return tuple(sorted(markers, key=lambda m: m.miles))


class OutageClient:
    """Fetch only local tiles. Reuse a complete result until the generation changes."""

    def __init__(
        self, session: aiohttp.ClientSession, lat: float, lon: float, radius: float
    ):
        self.session = session
        self.lat, self.lon, self.radius = lat, lon, radius
        self._keys = _tiles(lat, lon, radius)
        self._limit = asyncio.Semaphore(4)
        self._generation = None
        self._snapshot: Snapshot | None = None

    async def _get(self, url: str, *, tile: bool = False) -> dict:
        async with (
            self._limit,
            self.session.get(url, allow_redirects=False) as response,
        ):
            # Only absent map tiles are normal. Missing metadata is a failed update.
            if (
                tile
                and response.status == 404
                and b"<Code>NoSuchKey</Code>" in await response.read()
            ):
                return {"file_data": []}
            response.raise_for_status()
            return await response.json(content_type=None)

    async def _tile(self, path: str, key: str) -> list[dict]:
        path = path.replace("{qkh}", key[-3:][::-1])
        tile = await self._get(
            f"https://kubra.io/{path}/public/cluster-1/{key}.json", tile=True
        )
        if tile.get("file_title", key) != key or not isinstance(
            tile["file_data"], list
        ):
            raise ValueError("Unexpected map tile")
        return tile["file_data"]

    async def fetch(self) -> Snapshot:
        async with asyncio.timeout(35):
            state = await self._get(STATE_URL)
            data = state["data"]
            generation = data["interval_generation_data"]
            if not re.fullmatch(r"data/[0-9a-f-]{36}", generation):
                raise ValueError("Unexpected generation path")
            if self._snapshot is not None and generation == self._generation:
                self._check_age(self._snapshot.updated)
                return self._snapshot

            summary = (
                await self._get(
                    f"https://kubra.io/{generation}/public/summary-1/data.json"
                )
            )["summaryFileData"]
            updated = _timestamp(summary["date_generated"])
            if updated is None or summary["page_mode"].get("pausePublish"):
                raise ValueError("No current map timestamp or publication paused")
            self._check_age(updated)
            total = int(summary["totals"][0]["total_outages"])
            if total < 0:
                raise ValueError("Invalid state outage count")
            markers = ()
            if total:
                path = data["cluster_interval_generation_data"]
                if not re.fullmatch(
                    r"cluster-data/\{qkh\}/[0-9a-f-]{36}/" + generation[5:], path
                ):
                    raise ValueError("Unexpected cluster path")
                tiles = await asyncio.gather(
                    *(self._tile(path, key) for key in self._keys)
                )
                markers = _markers(tiles, self.lat, self.lon, self.radius)
            self._snapshot = Snapshot(updated, markers)
            self._generation = generation
            return self._snapshot

    @staticmethod
    def _check_age(updated: datetime) -> None:
        if not -timedelta(minutes=5) <= datetime.now(UTC) - updated <= MAX_AGE:
            raise ValueError("National Grid map timestamp out of date")
