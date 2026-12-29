from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import ST480Coordinator


class ST480CoalEntity(CoordinatorEntity[ST480Coordinator]):
    """Base of the entities that work with coal accounting."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: ST480Coordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.api.host}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.api.host)},
            name="TECH ST-480",
            manufacturer="TECH Controllers",
            model="ST-480 + ST-500",
        )
