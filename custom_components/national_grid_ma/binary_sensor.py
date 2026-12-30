"""Neighborhood outage indicator."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import OutageEntry
from .entity import OutageEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OutageEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([NearbyOutage(entry.runtime_data, "nearby_outage")])


class NearbyOutage(OutageEntity, BinarySensorEntity):
    _attr_name = "Nearby outage"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data
        return bool(data.count) if data else None
