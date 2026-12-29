from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfMass

from .const import DOMAIN
from .entity import ST480CoalEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([CoalAmount(hass.data[DOMAIN][entry.entry_id], "coal_add_amount")])


class CoalAmount(ST480CoalEntity, NumberEntity):
    """Amount to be saved with the button; back to 0 after saving."""

    _attr_icon = "mdi:bucket"
    _attr_device_class = NumberDeviceClass.WEIGHT
    _attr_native_unit_of_measurement = UnitOfMass.KILOGRAMS
    _attr_native_min_value = 0
    _attr_native_max_value = 500
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    @property
    def native_value(self) -> float:
        return self.coordinator.form.kg

    async def async_set_native_value(self, value: float) -> None:
        self.coordinator.form.kg = value
        self.async_write_ha_state()
