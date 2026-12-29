from __future__ import annotations

from datetime import datetime

from homeassistant.components.datetime import DateTimeEntity

from .const import DOMAIN
from .entity import ST480CoalEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([CoalTime(hass.data[DOMAIN][entry.entry_id], "coal_add_time")])


class CoalTime(ST480CoalEntity, DateTimeEntity):
    """When the coal was added; follows the current time until edited."""

    _attr_icon = "mdi:clock-edit-outline"

    @property
    def native_value(self) -> datetime:
        return self.coordinator.form.shown_time()

    async def async_set_value(self, value: datetime) -> None:
        self.coordinator.form.set_time(value)
        self.async_write_ha_state()
