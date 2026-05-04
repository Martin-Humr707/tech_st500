from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .api import apply_transform
from .coordinator import ST480Coordinator


async def async_setup_entry(hass, entry, async_add_entities):
    coord: ST480Coordinator = hass.data[DOMAIN][entry.entry_id]
    regs = getattr(coord, "regs", [])
    async_add_entities([ST480Sensor(coord, r) for r in regs], True)


class ST480Sensor(CoordinatorEntity[ST480Coordinator], SensorEntity):
    def __init__(self, coordinator: ST480Coordinator, reg: dict):
        super().__init__(coordinator)
        self._reg = reg
        self._gt = reg["gt"]
        self._transform = reg.get("transform", {"type": "raw"})
        self._value_type = reg.get("value_type")
        self._enum_map = reg.get("enum_map")
        self._last_good = None

        self._attr_name = reg.get("name_en") or reg.get("name_cs") or str(self._gt)
        self._attr_unique_id = f"{coordinator.api.host}_{self._gt}_{reg.get('key', self._gt)}"

        self._attr_device_class = reg.get("device_class")
        self._attr_state_class = reg.get("state_class")
        self._attr_native_unit_of_measurement = reg.get("unit")
        self._attr_icon = reg.get("icon")

    @property
    def available(self) -> bool:
        raw = self.coordinator.data.get(self._gt) if self.coordinator.data else None
        return bool(getattr(self.coordinator, "last_update_success", False)) and (
            raw is not None or self._last_good is not None
        )

    def _render_enum_text(self, raw):
        try:
            code = int(raw)
        except (TypeError, ValueError):
            return None

        maps = getattr(self.coordinator, "state_maps", {}) or {}
        mapping = maps.get(self._enum_map or "", {}) or {}
        item = mapping.get(code)

        if isinstance(item, dict):
            return item.get("cs") or item.get("en") or f"Unknown ({code})"
        return f"Unknown ({code})"

    @property
    def extra_state_attributes(self):
        if self._value_type == "enum_text":
            raw = self.coordinator.data.get(self._gt) if self.coordinator.data else None
            try:
                if raw is not None:
                    return {"code": int(raw)}
            except (TypeError, ValueError):
                return {}
        return {}

    @property
    def icon(self):
        if self._value_type == "enum_text":
            raw = self.coordinator.data.get(self._gt) if self.coordinator.data else None
            try:
                code = int(raw) if raw is not None else None
            except (TypeError, ValueError):
                code = None

            if code in (2, 46):       # operation / modulation
                return "mdi:fire"
            if code in (75, 80):      # sustain
                return "mdi:fireplace"
            if code in (21, 22):      # errors
                return "mdi:alert"

        return self._attr_icon

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self.coordinator.api.host)},
            "name": "TECH ST-480",
            "manufacturer": "TECH Controllers",
            "model": "ST-480 + ST-500",
        }

    @property
    def native_value(self):
        raw = self.coordinator.data.get(self._gt) if self.coordinator.data else None

        if self._value_type == "enum_text":
            out = self._render_enum_text(raw) if raw is not None else None
        elif self._value_type == "int":
            try:
                out = int(raw) if raw is not None else None
            except (TypeError, ValueError):
                out = None
        else:
            out = apply_transform(raw, self._transform) if raw is not None else None

        # apply outdoor temperature offset
        if out is not None and self._reg.get("key") == "t_outdoor":
            offset = getattr(self.coordinator, "outdoor_temp_offset", 0.0)
            if offset:
                out = round(float(out) + offset, 1)

        if out is None:
            return self._last_good

        self._last_good = out
        return out
