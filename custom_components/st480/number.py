from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.const import UnitOfMass, UnitOfTemperature

from .const import CONF_ALLOW_WRITE, DOMAIN
from .entity import ST480CoalEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coord = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([CoalAmount(coord, "coal_add_amount")])
    if entry.options.get(CONF_ALLOW_WRITE):
        async_add_entities(
            Setpoint(coord, key, gt)
            for key, gt in (("set_boiler", "502"), ("set_dhw", "654"), ("set_valve_p1", "759p1"))
        )


class Setpoint(ST480CoalEntity, NumberEntity):
    """Setpoint in the controller; limits come from the controller too."""

    _attr_icon = "mdi:thermometer-lines"
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, key: str, gt: str) -> None:
        super().__init__(coordinator, key)
        self._gt = gt

    @property
    def available(self) -> bool:
        return (
            super().available
            and self._gt in self.coordinator.data
            and self.coordinator.limits(self._gt) is not None
        )

    @property
    def native_min_value(self) -> float:
        return (self.coordinator.limits(self._gt) or (0, 0))[0]

    @property
    def native_max_value(self) -> float:
        return (self.coordinator.limits(self._gt) or (0, 0))[1]

    @property
    def native_value(self) -> float | None:
        raw = (self.coordinator.data or {}).get(self._gt)
        return None if raw is None else int(raw)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_write_setpoint(self._gt, value)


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
