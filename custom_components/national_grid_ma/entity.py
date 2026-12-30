"""Shared neighborhood device metadata."""

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MAP_URL, NAME
from .coordinator import OutageCoordinator


class OutageEntity(CoordinatorEntity[OutageCoordinator]):
    _attr_has_entity_name = True
    _attr_attribution = "Data provided by National Grid Massachusetts"

    def __init__(self, coordinator: OutageCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            entry_type=DeviceEntryType.SERVICE,
            name=NAME,
            configuration_url=MAP_URL,
            manufacturer="National Grid",
        )
