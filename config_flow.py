from __future__ import annotations
import voluptuous as vol
import aiohttp

from homeassistant import config_entries
from homeassistant.core import HomeAssistant, callback
from homeassistant.config_entries import ConfigEntry, OptionsFlow

from .const import (
    DOMAIN,
    CONF_HOST,
    CONF_USERNAME,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    CONF_OUTDOOR_TEMP_OFFSET,
    DEFAULT_OUTDOOR_TEMP_OFFSET,
)
from .api import ST480Api

STEP_USER = vol.Schema({
    vol.Required(CONF_HOST): str,
    vol.Required(CONF_USERNAME): str,
    vol.Required(CONF_PASSWORD): str,
    vol.Optional(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): int,
    vol.Optional(CONF_OUTDOOR_TEMP_OFFSET, default=DEFAULT_OUTDOOR_TEMP_OFFSET): vol.Coerce(float),
})


async def _test_connection(hass: HomeAssistant, host: str, user: str, pwd: str) -> None:
    api = ST480Api(host, user, pwd)
    async with aiohttp.ClientSession() as s:
        txt = await api.post(s, "500")
        if not txt:
            raise ValueError("Empty response")


class ST480ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                await _test_connection(
                    self.hass,
                    user_input[CONF_HOST],
                    user_input[CONF_USERNAME],
                    user_input[CONF_PASSWORD],
                )
                return self.async_create_entry(
                    title=f"ST-480 {user_input[CONF_HOST]}",
                    data=user_input,
                )
            except Exception:
                errors["base"] = "cannot_connect"

        return self.async_show_form(step_id="user", data_schema=STEP_USER, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return ST480OptionsFlow(config_entry)


class ST480OptionsFlow(OptionsFlow):
    def __init__(self, config_entry: ConfigEntry) -> None:
        self._config_entry = config_entry

    async def async_step_init(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        # current value: options override data
        current_offset = self._config_entry.options.get(
            CONF_OUTDOOR_TEMP_OFFSET,
            self._config_entry.data.get(CONF_OUTDOOR_TEMP_OFFSET, DEFAULT_OUTDOOR_TEMP_OFFSET),
        )
        current_interval = self._config_entry.options.get(
            CONF_SCAN_INTERVAL,
            self._config_entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        )

        schema = vol.Schema({
            vol.Optional(CONF_SCAN_INTERVAL, default=current_interval): int,
            vol.Optional(CONF_OUTDOOR_TEMP_OFFSET, default=current_offset): vol.Coerce(float),
        })

        return self.async_show_form(step_id="init", data_schema=schema)
