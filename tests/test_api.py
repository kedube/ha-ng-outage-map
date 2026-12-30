"""Offline tests for the map format and neighborhood filtering."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest
from homeassistant import core  # noqa: F401 - initialize HA's schema library first

from custom_components.national_grid_ma.api import (
    STATE_URL,
    OutageClient,
    _markers,
    _point,
    _tiles,
)

GENERATION = "47abfb53-9129-4dee-8e0b-a1f942e224f0"
LAYER = "18302e1f-f4dd-4b2d-8d2a-43dd011935f6"
STATE = {
    "data": {
        "interval_generation_data": f"data/{GENERATION}",
        "cluster_interval_generation_data": f"cluster-data/{{qkh}}/{LAYER}/{GENERATION}",
    }
}
LAT, LON = 42.606, -70.89


def summary(now, total=100):
    return {
        "summaryFileData": {
            "date_generated": now.isoformat(),
            "totals": [{"total_outages": total}],
            "page_mode": {"pausePublish": False},
        }
    }


def report(point="i__cG`epoL", **kwargs):
    return {"geom": {"p": [point]}, "desc": {"n_out": 1, "town": "Wenham", **kwargs}}


def test_markers():
    group = report(
        "_g`cGxovoL",
        n_out=2,
        town=None,
        outages=[
            {"etr": "ETR-NULL", "cust_a": {"mask": 5, "val": 4}},
            {"etr": "2027-01-01T00:30:00Z", "crew_status": {"EN-US": "Assigned"}},
        ],
    )
    other = report(cause={"EN-US": "Weather"}, etr="ETR-EXP")
    far = report("ei_aGb~xuL")
    assert _point("ei_aGb~xuL") == (42.27235, -71.8949)
    a, b = _markers([[other, far], [group]], LAT, LON, 2)
    assert a.count == 2 and a.miles < b.miles
    assert a.incidents[0].customers == "<5"
    assert a.incidents[0].etr is None
    assert a.incidents[1].etr == datetime(2027, 1, 1, 0, 30, tzinfo=UTC)
    assert a.incidents[1].crew == "Assigned"
    assert b.info.cause == "Weather" and b.info.etr is None
    assert a.boundaries == b.boundaries == ()


def test_outage_boundaries():
    # A closed Wenham ring from the MA feed. Each path starts from zero.
    ring = "qh~bGfupoLoBbDi[~PmCbAr@mxAfAwBjBpC~D~HtHzPhLnb@"
    marker = report()
    marker["geom"]["a"] = [ring, None, "??", "??????", ring[:-1], ring]
    (result,) = _markers([[marker]], LAT, LON, 2)
    first, second = result.boundaries
    assert first == second
    assert len(first) == 10
    assert first[0] == first[-1] == (42.59481, -70.86948)
    assert first[1] == (42.59537, -70.8703)
    assert first[-2] == (42.59694, -70.8638)
    assert result.count == 1


@pytest.mark.parametrize("areas", [None, [], "invalid", ["xx", {}, ""]])
def test_bad_or_absent_outlines_leave_pin_available(areas):
    marker = report()
    marker["geom"]["a"] = areas
    (result,) = _markers([[marker]], LAT, LON, 2)
    assert result.boundaries == ()
    assert result.info.town == "Wenham"


@pytest.mark.parametrize("point", ["", "xx", "?", "~~~~~~~~~~~"])
def test_malformed_point(point):
    with pytest.raises(ValueError):
        _point(point)


def test_boundary_coverage():
    assert {len(key) for key in _tiles(LAT, LON, 0.5)} == {15}
    assert {len(key) for key in _tiles(LAT, LON, 1)} == {14}
    keys = _tiles(LAT, LON, 2)
    assert "0302332112230" in keys
    assert "0302332112231" in keys
    assert len(keys) == len(set(keys))
    assert len(_tiles(LAT, LON, 5)) <= 16


@pytest.mark.asyncio
async def test_snapshot_and_cache():
    client = OutageClient(MagicMock(), LAT, LON, 2)
    now = datetime.now(UTC)

    async def get(url, *, tile=False):
        if url == STATE_URL:
            return STATE
        if not tile:
            return summary(now)
        if url.endswith("/0302332112230.json"):
            assert "/cluster-data/032/" in url
            return {"file_data": [report("_g`cGxovoL", n_out=2)]}
        return {"file_data": []}

    client._get = AsyncMock(side_effect=get)
    first = await client.fetch()
    assert first.count == 2
    assert first.updated == now
    client._get.reset_mock()
    assert await client.fetch() is first
    client._get.assert_awaited_once_with(STATE_URL)


@pytest.mark.asyncio
async def test_stale_and_zero():
    client = OutageClient(MagicMock(), LAT, LON, 2)
    now = datetime.now(UTC)
    client._get = AsyncMock(
        side_effect=[
            STATE,
            summary(now - timedelta(minutes=25), 0),
            STATE,
            summary(now, 0),
        ]
    )
    with pytest.raises(ValueError, match="out of date"):
        await client.fetch()
    snapshot = await client.fetch()
    assert snapshot.count == 0 and snapshot.nearest is None


@pytest.mark.asyncio
async def test_sparse_tiles_and_failure():
    session = MagicMock()
    client = OutageClient(session, LAT, LON, 2)
    response = session.get.return_value.__aenter__.return_value
    response.status = 404
    response.read = AsyncMock(return_value=b"<Error><Code>NoSuchKey</Code></Error>")
    response.raise_for_status = MagicMock(side_effect=aiohttp.ClientError("missing"))
    assert await client._get("https://kubra.io/tile", tile=True) == {"file_data": []}
    with pytest.raises(aiohttp.ClientError):
        await client._get(STATE_URL)
    response.read.return_value = b"Not Found"
    with pytest.raises(aiohttp.ClientError):
        await client._get("https://kubra.io/tile", tile=True)
