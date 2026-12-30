"""Neighborhood count and estimated restoration of the closest report."""

from datetime import UTC, datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import OutageEntry
from .entity import OutageEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OutageEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities(
        [
            OutageCount(entry.runtime_data, "outage_count"),
            Restoration(entry.runtime_data, "nearest_restoration"),
        ]
    )


class OutageCount(OutageEntity, SensorEntity):
    _attr_name = "Nearby outages"
    _attr_icon = "mdi:transmission-tower-off"

    @property
    def native_value(self) -> int | None:
        data = self.coordinator.data
        return data.count if data else None


class Restoration(OutageEntity, SensorEntity):
    _attr_name = "Nearest restoration"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    @property
    def native_value(self) -> datetime | None:
        data = self.coordinator.data
        if data and data.nearest:
            etr = data.nearest.info.etr
            if etr and etr > datetime.now(UTC):
                return etr
        return None

    @property
    def extra_state_attributes(self) -> dict:
        data = self.coordinator.data
        if not data or not (marker := data.nearest):
            return {}
        return {
            "distance_miles": round(marker.miles, 2),
            "town": marker.info.town,
            "outages": marker.count,
            "customers_affected": marker.info.customers,
            "crew_status": marker.info.crew,
            "cause": marker.info.cause,
            "started": marker.info.started,
        }
