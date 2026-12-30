"""Shared polling for the sidebar and Home Assistant entities."""

import logging
from datetime import timedelta
from time import monotonic

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import OutageClient, Snapshot
from .const import CONF_LOCATION, CONF_RADIUS, DOMAIN

_LOGGER = logging.getLogger(__name__)


class OutageCoordinator(DataUpdateCoordinator[Snapshot]):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=timedelta(minutes=5),
        )
        settings = entry.options or entry.data
        location = settings[CONF_LOCATION]
        self.client = OutageClient(
            async_get_clientsession(hass),
            location["latitude"],
            location["longitude"],
            settings[CONF_RADIUS],
        )
        self.last_attempt = 0.0

    async def _async_update_data(self) -> Snapshot:
        self.last_attempt = monotonic()
        try:
            return await self.client.fetch()
        except (
            ClientError,
            TimeoutError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            AttributeError,
            OverflowError,
        ) as err:
            raise UpdateFailed(f"Could not read National Grid map: {err}") from err


type OutageEntry = ConfigEntry[OutageCoordinator]
