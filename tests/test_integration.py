"""Exercise the real HA flow, coordinator, WebSocket, entities and unload."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml
from homeassistant import bootstrap, core, loader
from homeassistant.components.automation.config import async_validate_config_item
from homeassistant.components.frontend import DATA_PANELS
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.helpers.json import json_bytes

from custom_components.national_grid_ma.api import (
    Incident,
    Marker,
    OutageClient,
    Snapshot,
)
from custom_components.national_grid_ma.config_flow import _schema
from custom_components.national_grid_ma.const import DOMAIN, PANEL

BINARY = "binary_sensor.national_grid_ma_nearby_outage"
COUNT = "sensor.national_grid_ma_nearby_outages"
ETA = "sensor.national_grid_ma_nearest_restoration"


def test_no_phone_configured():
    hass = MagicMock()
    hass.services.async_services_for_domain.return_value = {"notify": None}
    settings = {
        "location": {"latitude": 42.606, "longitude": -70.89},
        "radius_miles": 0.5,
    }
    schema = _schema(hass, settings)
    assert schema({})["mobile_targets"] == []
    assert schema({})["persistent_alerts"] is True


@pytest.mark.asyncio
async def test_monitor(tmp_path, unused_tcp_port):
    hass = core.HomeAssistant(str(tmp_path))
    loader.async_setup(hass)
    hass.config.skip_pip = True
    config = {
        "homeassistant": {
            "name": "Home",
            "time_zone": "America/New_York",
            "latitude": 42.606,
            "longitude": -70.89,
            "elevation": 5,
            "unit_system": "us_customary",
            "country": "US",
        },
        "http": {"server_host": ["127.0.0.1"], "server_port": unused_tcp_port},
        "frontend": {},
    }
    await bootstrap.async_from_config_dict(config, hass)
    try:
        readme = (Path(__file__).parents[1] / "README.md").read_text()
        example = yaml.safe_load(readme.split("```yaml")[1].split("```")[0])
        await async_validate_config_item(hass, "automation", example)
        pushes = []

        async def receive(call):
            pushes.append(call.data)

        hass.services.async_register("notify", "mobile_app_test_phone", receive)
        flow = hass.config_entries.flow
        result = await flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        settings = {
            "location": {"latitude": 42.606, "longitude": -70.89},
            "radius_miles": 2,
            "mobile_targets": ["mobile_app_test_phone"],
        }
        invalid = await flow.async_configure(
            result["flow_id"],
            {
                **settings,
                "location": {"latitude": 10, "longitude": -70.89},
            },
        )
        assert invalid["errors"] == {"location": "outside_ma"}
        now = datetime.now(UTC).replace(microsecond=0)
        eta = now + timedelta(hours=1)
        report = Incident("Wenham", "<5", "Assigned", "Weather", now, eta)
        ring = ((42.605, -70.89), (42.608, -70.891), (42.607, -70.889))
        marker = Marker(42.606, -70.89, 0, 1, report, (), (ring,))
        with patch.object(
            OutageClient, "fetch", return_value=Snapshot(now, (marker,))
        ) as fetch:
            result = await flow.async_configure(result["flow_id"], settings)
            await hass.async_block_till_done()
            entry = result["result"]
            assert entry.state == ConfigEntryState.LOADED
            assert hass.data[DATA_PANELS][PANEL].sidebar_title == "Outage map"
            assert hass.states.get(BINARY).state == "on"
            assert hass.states.get(COUNT).state == "1"
            assert hass.states.get(ETA).state == eta.isoformat()
            assert hass.states.get(ETA).attributes["crew_status"] == "Assigned"
            assert len(pushes) == 1
            assert "1 nearby outage" in pushes[0]["title"]
            assert "Crew assigned" in pushes[0]["message"]
            assert "Wenham" in pushes[0]["message"]
            assert pushes[0]["data"]["url"] == f"/{PANEL}"
            assert (
                "Estimated restoration"
                in hass.data["persistent_notification"][DOMAIN]["message"]
            )
            await entry.runtime_data.async_refresh()
            await hass.async_block_till_done()
            assert len(pushes) == 1
            assert await hass.config_entries.async_reload(entry.entry_id)
            await hass.async_block_till_done()
            assert len(pushes) == 1
            command = f"{DOMAIN}/outages"
            handler, schema = hass.data["websocket_api"][command]
            connection = MagicMock()
            handler(hass, connection, schema({"id": 1, "type": command}))
            payload = json.loads(json_bytes(connection.send_result.call_args.args[1]))
            assert payload["markers"][0]["boundaries"] == [[list(p) for p in ring]]
            assert (
                payload["available"]
                and payload["markers"][0]["info"]["town"] == "Wenham"
            )

            expired = Incident(
                "Wenham", "10", None, None, now, now - timedelta(minutes=5)
            )
            fetch.return_value = Snapshot(
                now, (Marker(42.606, -70.89, 0, 1, expired, ()),)
            )
            await entry.runtime_data.async_refresh()
            assert hass.states.get(ETA).state == "unknown"
            assert hass.states.get(BINARY).state == "on"
            await hass.async_block_till_done()
            assert len(pushes) == 2
            assert "revised estimate" in pushes[-1]["message"]

            fetch.side_effect = TimeoutError()
            await entry.runtime_data.async_refresh()
            await hass.async_block_till_done()
            assert len(pushes) == 2
            assert (
                "unavailable" in hass.data["persistent_notification"][DOMAIN]["title"]
            )
            assert hass.states.get(BINARY).state == "unavailable"
            assert hass.states.get(COUNT).state == "unavailable"
            handler(hass, connection, schema({"id": 2, "type": command}))
            assert connection.send_result.call_args.args[1]["available"] is False
            fetch.side_effect = None
            fetch.return_value = Snapshot(now, ())
            await entry.runtime_data.async_refresh()
            await hass.async_block_till_done()
            assert len(pushes) == 3
            assert "No nearby outages listed" in pushes[-1]["title"]
            assert "Check your own service" in pushes[-1]["message"]
            options = hass.config_entries.options
            result = await options.async_init(entry.entry_id)
            await options.async_configure(
                result["flow_id"], {**settings, "radius_miles": 3}
            )
            await hass.async_block_till_done()
            assert entry.runtime_data.client.radius == 3
            assert len(pushes) == 3
            assert hass.states.get(BINARY).state == "off"
            assert hass.states.get(COUNT).state == "0"
            assert hass.states.get(ETA).state == "unknown"
            result = await options.async_init(entry.entry_id)
            fetch.return_value = Snapshot(now, (marker,))
            await options.async_configure(
                result["flow_id"],
                {**settings, "persistent_alerts": False, "mobile_targets": []},
            )
            await hass.async_block_till_done()
            assert hass.states.get(BINARY).state == "on"
            assert DOMAIN not in hass.data["persistent_notification"]
            assert len(pushes) == 3
            assert await hass.config_entries.async_unload(entry.entry_id)
            assert PANEL not in hass.data[DATA_PANELS]

            # A provider outage during startup must not look like a clear neighborhood.
            fetch.side_effect = TimeoutError()
            assert await hass.config_entries.async_setup(entry.entry_id)
            await hass.async_block_till_done()
            assert hass.states.get(BINARY).state == "unavailable"
            assert PANEL in hass.data[DATA_PANELS]
            assert await hass.config_entries.async_unload(entry.entry_id)
    finally:
        await hass.async_stop(force=True)
