from __future__ import annotations
import logging

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import HomeAssistant, callback
from homeassistant.config_entries import ConfigEntry, OptionsFlow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .const import (
    DOMAIN,
    CONF_HOST,
    CONF_USERNAME,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    CONF_OUTDOOR_TEMP_OFFSET,
    DEFAULT_OUTDOOR_TEMP_OFFSET,
    CONF_ADMIN_PASSWORD,
    CONF_ADMIN_USERNAME,
    CONF_ALLOW_WRITE,
    CONF_BUCKET,
    CONF_COAL_RESERVE,
    CONF_COAL_SPAN,
    CONF_REFILL_LEAD,
    DEFAULT_BUCKET,
    DEFAULT_COAL_RESERVE,
    DEFAULT_COAL_SPAN,
    DEFAULT_REFILL_LEAD,
)
from .api import ST480Api, parse_pairs

_LOGGER = logging.getLogger(__name__)

COAL_OPTIONS = {
    CONF_COAL_SPAN: (DEFAULT_COAL_SPAN, 1),
    CONF_COAL_RESERVE: (DEFAULT_COAL_RESERVE, 0),
    CONF_BUCKET: (DEFAULT_BUCKET, 1),
    CONF_REFILL_LEAD: (DEFAULT_REFILL_LEAD, 0),
}

SCAN_INTERVAL = vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL))

STEP_USER = vol.Schema({
    vol.Required(CONF_HOST): str,
    vol.Required(CONF_USERNAME): str,
    vol.Required(CONF_PASSWORD): str,
    vol.Optional(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): SCAN_INTERVAL,
    vol.Optional(CONF_OUTDOOR_TEMP_OFFSET, default=DEFAULT_OUTDOOR_TEMP_OFFSET): vol.Coerce(float),
})


async def _test_connection(hass: HomeAssistant, host: str, user: str, pwd: str) -> None:
    api = ST480Api(host, user, pwd)
    txt = await api.post(async_get_clientsession(hass), "500")
    if not parse_pairs(txt):
        raise ValueError("Empty or unexpected response")


class ST480ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            self._async_abort_entries_match({CONF_HOST: user_input[CONF_HOST]})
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
            except Exception as err:  # any failure means the module is unusable
                _LOGGER.warning("Cannot connect to ST-500 module: %s", err)
                errors["base"] = "cannot_connect"

        return self.async_show_form(step_id="user", data_schema=STEP_USER, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return ST480OptionsFlow()


class ST480OptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input=None):
        options = self.config_entry.options
        if user_input is not None:
            # the stored password is never shown, so an empty field means "keep it"
            if not user_input.get(CONF_ADMIN_PASSWORD):
                user_input.pop(CONF_ADMIN_PASSWORD, None)
                if user_input.get(CONF_ADMIN_USERNAME) and options.get(CONF_ADMIN_PASSWORD):
                    user_input[CONF_ADMIN_PASSWORD] = options[CONF_ADMIN_PASSWORD]
            return self.async_create_entry(title="", data=user_input)

        # current value: options override data
        current_offset = self.config_entry.options.get(
            CONF_OUTDOOR_TEMP_OFFSET,
            self.config_entry.data.get(CONF_OUTDOOR_TEMP_OFFSET, DEFAULT_OUTDOOR_TEMP_OFFSET),
        )
        current_interval = self.config_entry.options.get(
            CONF_SCAN_INTERVAL,
            self.config_entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        )

        schema = vol.Schema({
            vol.Optional(CONF_SCAN_INTERVAL, default=current_interval): SCAN_INTERVAL,
            vol.Optional(CONF_OUTDOOR_TEMP_OFFSET, default=current_offset): vol.Coerce(float),
            **{
                vol.Optional(key, default=self.config_entry.options.get(key, default)): vol.All(
                    vol.Coerce(float), vol.Range(min=minimum)
                )
                for key, (default, minimum) in COAL_OPTIONS.items()
            },
            vol.Optional(CONF_ALLOW_WRITE, default=options.get(CONF_ALLOW_WRITE, False)): bool,
            vol.Optional(
                CONF_ADMIN_USERNAME,
                description={"suggested_value": options.get(CONF_ADMIN_USERNAME)},
            ): str,
            vol.Optional(CONF_ADMIN_PASSWORD): TextSelector(
                TextSelectorConfig(type=TextSelectorType.PASSWORD)
            ),
        })

        return self.async_show_form(step_id="init", data_schema=schema)
