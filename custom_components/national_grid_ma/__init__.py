"""National Grid Massachusetts outage monitoring."""

from dataclasses import asdict
from pathlib import Path
from time import monotonic

import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType

from .alerts import alert_store, async_setup_alerts
from .const import DOMAIN, PANEL
from .coordinator import OutageCoordinator, OutageEntry

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]
STATIC = f"/{DOMAIN}_static"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register immutable routes only once, including across options reloads."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC, str(Path(__file__).parent / "frontend"), False)]
    )
    websocket_api.async_register_command(hass, websocket_outages)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: OutageEntry) -> bool:
    coordinator = entry.runtime_data = OutageCoordinator(hass, entry)
    # Keep the sidebar and unavailable entities accessible during provider downtime.
    await coordinator.async_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL,
        webcomponent_name="national-grid-ma-panel",
        sidebar_title="Outage map",
        sidebar_icon="mdi:transmission-tower-off",
        module_url=f"{STATIC}/panel.js",
    )
    await async_setup_alerts(hass, entry)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: OutageEntry) -> None:
    """Remove saved notification state when deleting the integration."""
    await alert_store(hass, entry).async_remove()


async def async_unload_entry(hass: HomeAssistant, entry: OutageEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    frontend.async_remove_panel(hass, PANEL)
    return True


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/outages",
        vol.Optional("refresh", default=False): bool,
    }
)
@websocket_api.async_response
async def websocket_outages(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
):
    """Send a cached snapshot to an authenticated Home Assistant panel."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        connection.send_error(msg["id"], "not_loaded", "Monitor unavailable")
        return
    coordinator: OutageCoordinator = entries[0].runtime_data
    if msg["refresh"] and monotonic() - coordinator.last_attempt >= 60:
        await coordinator.async_request_refresh()
    client = coordinator.client
    data = coordinator.data
    connection.send_result(
        msg["id"],
        {
            "available": coordinator.last_update_success,
            "lat": client.lat,
            "lon": client.lon,
            "radius": client.radius,
            "count": data.count if data else None,
            **(asdict(data) if data else {"updated": None, "markers": []}),
        },
    )
