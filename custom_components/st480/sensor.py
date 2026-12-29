from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfMass, UnitOfTime
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .api import apply_transform
from .coal import CoalTracker
from .coordinator import ST480Coordinator
from .entity import ST480CoalEntity


@dataclass(frozen=True, kw_only=True)
class CoalDescription(SensorEntityDescription):
    value: Callable[[CoalTracker, date], float | datetime | None]


def _weight(key, state_class, icon, value, precision=1):
    return CoalDescription(
        key=key,
        device_class=SensorDeviceClass.WEIGHT,
        native_unit_of_measurement=UnitOfMass.KILOGRAMS,
        state_class=state_class,
        suggested_display_precision=precision,
        icon=icon,
        value=value,
    )


def _hours(key, icon, value):
    return CoalDescription(
        key=key,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        icon=icon,
        value=value,
    )


COAL_SENSORS = (
    _weight("coal_remaining", SensorStateClass.MEASUREMENT, "mdi:storage-tank", lambda c, d: c.remaining, 0),
    _weight("coal_consumed_total", SensorStateClass.TOTAL_INCREASING, "mdi:counter", lambda c, d: c.total),
    _weight("coal_consumed_today", SensorStateClass.TOTAL_INCREASING, "mdi:fire", lambda c, d: c.consumed_today(d)),
    _weight("coal_consumed_7_days", SensorStateClass.MEASUREMENT, "mdi:fire", lambda c, d: c.consumed_7_days(d)),
    _weight("coal_consumed_month", SensorStateClass.TOTAL_INCREASING, "mdi:fire", lambda c, d: c.consumed_month(d)),
    _hours("coal_hours_to_reserve", "mdi:timer-sand", lambda c, d: c.hours_to_reserve),
    _hours("coal_hours_to_empty", "mdi:timer-sand-empty", lambda c, d: c.hours_to_empty),
    CoalDescription(
        key="coal_rate",
        native_unit_of_measurement="kg/h",
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        icon="mdi:speedometer",
        value=lambda c, d: c.rate,
    ),
    CoalDescription(
        key="coal_buckets_to_full",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:bucket",
        value=lambda c, d: c.buckets_to_full,
    ),
    CoalDescription(
        key="coal_last_full",
        device_class=SensorDeviceClass.TIMESTAMP,
        icon="mdi:calendar-check",
        value=lambda c, d: None if c.last_full is None else dt_util.utc_from_timestamp(c.last_full),
    ),
)


async def async_setup_entry(hass, entry, async_add_entities):
    coord: ST480Coordinator = hass.data[DOMAIN][entry.entry_id]
    regs = getattr(coord, "regs", [])
    async_add_entities([ST480Sensor(coord, r) for r in regs], True)
    async_add_entities([CoalSensor(coord, d) for d in COAL_SENSORS])


class CoalSensor(ST480CoalEntity, SensorEntity):
    entity_description: CoalDescription

    def __init__(self, coordinator: ST480Coordinator, description: CoalDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self):
        value = self.entity_description.value(self.coordinator.coal, dt_util.now().date())
        # one gram is plenty, and it keeps rounding noise out of the history
        return round(value, 3) if isinstance(value, float) else value

    @property
    def extra_state_attributes(self):
        coal = self.coordinator.coal
        if self.entity_description.key == "coal_remaining":
            return {"added_since_full_kg": coal.added}
        if self.entity_description.key == "coal_last_full":
            return {"refilled_kg": coal.last_refill_kg}
        return None


class ST480Sensor(CoordinatorEntity[ST480Coordinator], SensorEntity):
    def __init__(self, coordinator: ST480Coordinator, reg: dict):
        super().__init__(coordinator)
        self._reg = reg
        self._gt = reg["gt"]
        self._transform = reg.get("transform", {"type": "raw"})
        self._value_type = reg.get("value_type")
        self._enum_map = reg.get("enum_map")

        self._attr_name = reg.get("name_en") or reg.get("name_cs") or str(self._gt)
        self._attr_unique_id = f"{coordinator.api.host}_{self._gt}_{reg.get('key', self._gt)}"

        self._attr_device_class = reg.get("device_class")
        self._attr_state_class = reg.get("state_class")
        self._attr_native_unit_of_measurement = reg.get("unit")
        self._attr_icon = reg.get("icon")

    @property
    def available(self) -> bool:
        raw = self.coordinator.data.get(self._gt) if self.coordinator.data else None
        return super().available and raw is not None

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

        return out
