from __future__ import annotations
import pathlib

import voluptuous as vol
import yaml

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .const import (
    DOMAIN,
    CONF_HOST,
    CONF_USERNAME,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    CONF_OUTDOOR_TEMP_OFFSET,
    DEFAULT_OUTDOOR_TEMP_OFFSET,
    CONF_ADMIN_PASSWORD,
    CONF_ADMIN_USERNAME,
    CONF_BUCKET,
    CONF_COAL_RESERVE,
    CONF_COAL_SPAN,
    CONF_REFILL_LEAD,
    DEFAULT_BUCKET,
    DEFAULT_COAL_RESERVE,
    DEFAULT_COAL_SPAN,
    DEFAULT_REFILL_LEAD,
)
from .api import ST480Api
from .coal import CoalSettings
from .coordinator import ST480Coordinator

PLATFORMS = ["binary_sensor", "button", "datetime", "number", "sensor"]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

ADD_COAL_SCHEMA = vol.Schema({
    vol.Required("amount"): vol.All(vol.Coerce(float), vol.Range(min=0, min_included=False, max=500)),
    vol.Optional("time"): cv.datetime,
})


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async def add_coal(call: ServiceCall) -> None:
        coordinators = list(hass.data.get(DOMAIN, {}).values())
        if len(coordinators) != 1:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="coal_one_boiler"
            )
        when = call.data.get("time")
        # times without a zone are local
        await coordinators[0].async_add_coal(
            call.data["amount"], dt_util.as_utc(when) if when else None
        )

    hass.services.async_register(DOMAIN, "add_coal", add_coal, schema=ADD_COAL_SCHEMA)
    return True


def _read_yaml_file(path: pathlib.Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


async def _load_yaml(hass: HomeAssistant, filename: str):
    p = pathlib.Path(__file__).with_name(filename)
    return await hass.async_add_executor_job(_read_yaml_file, p)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    host = entry.data[CONF_HOST]
    user = entry.data[CONF_USERNAME]
    pwd = entry.data[CONF_PASSWORD]
    # options (Configure dialog) take priority over initial data
    interval = entry.options.get(
        CONF_SCAN_INTERVAL,
        entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
    )

    api = ST480Api(
        host,
        user,
        pwd,
        admin_username=entry.options.get(CONF_ADMIN_USERNAME),
        admin_password=entry.options.get(CONF_ADMIN_PASSWORD),
    )

    regs = await _load_yaml(hass, "registers.yaml")
    states_500 = await _load_yaml(hass, "states_500.yaml")

    # build request list from regs
    request_gts = []
    for r in regs:
        request_gts.append(r.get("source_gt") or r["gt"])
    # unique, keep order
    seen = set()
    request_gts = [x for x in request_gts if not (x in seen or seen.add(x))]

    coord = ST480Coordinator(hass, entry, api, interval, request_gts)

    # store parsed config on coordinator
    coord.regs = regs
    coord.state_maps = {"states_500": states_500}

    # outdoor temp offset: options take priority over initial data
    coord.outdoor_temp_offset = entry.options.get(
        CONF_OUTDOOR_TEMP_OFFSET,
        entry.data.get(CONF_OUTDOOR_TEMP_OFFSET, DEFAULT_OUTDOOR_TEMP_OFFSET),
    )

    await coord.async_load_coal(
        CoalSettings(
            span=entry.options.get(CONF_COAL_SPAN, DEFAULT_COAL_SPAN),
            reserve=entry.options.get(CONF_COAL_RESERVE, DEFAULT_COAL_RESERVE),
            bucket=entry.options.get(CONF_BUCKET, DEFAULT_BUCKET),
            lead_hours=entry.options.get(CONF_REFILL_LEAD, DEFAULT_REFILL_LEAD),
        )
    )

    await coord.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coord

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # reload coordinator when options change so offset takes effect immediately
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload entry when options are updated."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        coord: ST480Coordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coord.async_save_coal()
    return unloaded
