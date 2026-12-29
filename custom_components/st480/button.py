from __future__ import annotations

from homeassistant.components.button import ButtonEntity

from .const import DOMAIN
from .entity import ST480CoalEntity


async def async_setup_entry(hass, entry, async_add_entities):
    coord = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([SaveCoal(coord, "coal_add_save"), UndoCoal(coord, "coal_add_undo")])


class SaveCoal(ST480CoalEntity, ButtonEntity):
    _attr_icon = "mdi:content-save"

    async def async_press(self) -> None:
        form = self.coordinator.form
        await self.coordinator.async_add_coal(form.kg, form.chosen_time())
        form.reset()
        self.coordinator.async_update_listeners()


class UndoCoal(ST480CoalEntity, ButtonEntity):
    _attr_icon = "mdi:undo"

    async def async_press(self) -> None:
        await self.coordinator.async_undo_coal()
