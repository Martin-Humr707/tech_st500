from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity

from .const import DOMAIN
from .entity import ST480CoalEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coord = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([RefillSoon(coord, "coal_refill_soon"), ReserveReached(coord, "coal_reserve_reached")])


class RefillSoon(ST480CoalEntity, BinarySensorEntity):
    _attr_icon = "mdi:bucket-outline"

    @property
    def is_on(self) -> bool:
        return self.coordinator.coal.refill_soon


class ReserveReached(ST480CoalEntity, BinarySensorEntity):
    _attr_icon = "mdi:alert"

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.coal.reserve_reached
