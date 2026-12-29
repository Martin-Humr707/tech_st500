"""Tests against a simulated ST-500 web module."""
from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.st480.api import parse_pairs
from custom_components.st480.const import DOMAIN, STALE_AFTER

HOST = "192.0.2.10"
DATA = {
    "host": HOST,
    "username": "user",
    "password": "x",
    "scan_interval": 5,
    "outdoor_temp_offset": 0.0,
}
FULL = "500_2,501_690,511_1,761_65526,873_25712,874_36,502_73,790_20525,654_51,791_15400,759p1_41,827p1_25354,664_3129,826p1_40826p2_0"
POST = "custom_components.st480.api.ST480Api.post"
CLOCK = "custom_components.st480.coordinator.time.monotonic"


@pytest.fixture(autouse=True)
def _enable(enable_custom_integrations):
    yield


async def _setup(hass, options=None, text=FULL):
    entry = MockConfigEntry(domain=DOMAIN, data=DATA, options=options or {})
    entry.add_to_hass(hass)
    with patch(POST, return_value=text):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


def _state(hass, key):
    gt = {"fuel_level_percent": "873", "t_outdoor": "761", "boiler_state_text": "500",
          "t_boiler_out": "501", "flue_gas_temp": "559", "valve_opening_alt_p1": "826p1", "fuel_controller_kg": "873",
          "valve_setpoint_p1": "759p1", "clock_minutes": "664"}[key]
    eid = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{HOST}_{gt}_{key}")
    assert eid, f"unique_id of {key} changed"
    return hass.states.get(eid)


def test_parse_pairs():
    assert parse_pairs("500_2,501_690,761_-5") == {"500": "2", "501": "690", "761": "-5"}
    assert parse_pairs("826p1_65521826p2_0826p3_0") == {
        "826p1": "65521", "826p2": "0", "826p3": "0"
    }
    assert parse_pairs("548p1_40,826p1_100826p2_0,873_25600") == {
        "548p1": "40", "826p1": "100", "826p2": "0", "873": "25600"
    }


async def test_values(hass):
    await _setup(hass)
    assert _state(hass, "boiler_state_text").state == "Provoz"
    assert _state(hass, "t_boiler_out").state == "69.0"
    assert _state(hass, "t_outdoor").state == "-1.0"
    assert _state(hass, "valve_opening_alt_p1").state == "40"
    assert _state(hass, "fuel_controller_kg").state == "112"
    assert _state(hass, "valve_setpoint_p1").state == "41"
    assert _state(hass, "clock_minutes").state == str(12 * 60 + 57)
    fuel = _state(hass, "fuel_level_percent")
    assert fuel.state == "50"
    assert "device_class" not in fuel.attributes
    assert _state(hass, "flue_gas_temp").state == "unavailable"


async def test_existing_entity_ids_survive_update(hass):
    """Entities registered by v0.1.0 keep their IDs, so dashboards keep working."""
    old = {
        f"{HOST}_500_boiler_state_text": "sensor.boiler_state",
        f"{HOST}_511_feeder_running": "sensor.feeder_running",
        f"{HOST}_873_fuel_level_percent": "sensor.fuel_level",
    }
    registry = er.async_get(hass)
    for unique_id, eid in old.items():
        registry.async_get_or_create(
            "sensor", DOMAIN, unique_id, suggested_object_id=eid.split(".")[1]
        )
    await _setup(hass)
    for unique_id, eid in old.items():
        assert registry.async_get_entity_id("sensor", DOMAIN, unique_id) == eid
        assert hass.states.get(eid).state != "unavailable"


async def test_options_are_applied(hass):
    entry = await _setup(hass, {"scan_interval": 30, "outdoor_temp_offset": 1.5})
    assert hass.data[DOMAIN][entry.entry_id].update_interval == timedelta(seconds=30)
    assert _state(hass, "t_outdoor").state == "0.5"


async def test_options_flow_reloads(hass):
    entry = await _setup(hass)
    with patch(POST, return_value=FULL):
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            flow["flow_id"], {"scan_interval": 20, "outdoor_temp_offset": 0.0}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert hass.data[DOMAIN][entry.entry_id].update_interval == timedelta(seconds=20)


async def test_missing_register_expires(hass):
    with patch(CLOCK, return_value=1000.0):
        entry = await _setup(hass)
    coord = hass.data[DOMAIN][entry.entry_id]
    for elapsed, expected in ((STALE_AFTER, "50"), (STALE_AFTER + 1, "unavailable")):
        with patch(CLOCK, return_value=1000.0 + elapsed), patch(POST, return_value="500_2"):
            await coord.async_refresh()
            await hass.async_block_till_done()
        assert _state(hass, "fuel_level_percent").state == expected
    assert _state(hass, "boiler_state_text").state == "Provoz"


async def test_outage_and_unload(hass):
    entry = await _setup(hass)
    coord = hass.data[DOMAIN][entry.entry_id]
    with patch(POST, side_effect=TimeoutError):
        await coord.async_refresh()
        await hass.async_block_till_done()
    assert _state(hass, "t_boiler_out").state == "unavailable"
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_config_flow(hass):
    async def start():
        return await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )

    flow = await start()
    with patch(POST, side_effect=TimeoutError):
        result = await hass.config_entries.flow.async_configure(flow["flow_id"], DATA)
    assert result["errors"] == {"base": "cannot_connect"}
    with patch(POST, return_value=FULL):
        result = await hass.config_entries.flow.async_configure(flow["flow_id"], DATA)
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY

    flow = await start()
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], DATA)
    assert result["reason"] == "already_configured"


def _coal(hass, platform, key):
    eid = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{HOST}_{key}")
    assert eid, key
    return eid


async def test_coal_form(hass):
    entry = await _setup(hass)
    remaining = _coal(hass, "sensor", "coal_remaining")
    amount = _coal(hass, "number", "coal_add_amount")
    save = {"entity_id": _coal(hass, "button", "coal_add_save")}
    assert float(hass.states.get(remaining).state) == 137.5

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call("button", "press", save, blocking=True)

    await hass.services.async_call(
        "number", "set_value", {"entity_id": amount, "value": 40}, blocking=True
    )
    yesterday = dt_util.now() - timedelta(days=1)
    await hass.services.async_call(
        "datetime", "set_value",
        {"entity_id": _coal(hass, "datetime", "coal_add_time"), "datetime": yesterday},
        blocking=True,
    )
    await hass.services.async_call("button", "press", save, blocking=True)
    assert float(hass.states.get(remaining).state) == 177.5
    assert float(hass.states.get(amount).state) == 0
    coal = hass.data[DOMAIN][entry.entry_id].coal
    assert coal.additions[0]["ts"] == pytest.approx(yesterday.timestamp(), abs=1)

    # settings changes and reloads keep the record
    with patch(POST, return_value=FULL):
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    assert float(hass.states.get(remaining).state) == 177.5

    await hass.services.async_call(
        "button", "press", {"entity_id": _coal(hass, "button", "coal_add_undo")}, blocking=True
    )
    assert float(hass.states.get(remaining).state) == 137.5


async def test_coal_action(hass):
    entry = await _setup(hass)
    await hass.services.async_call(DOMAIN, "add_coal", {"amount": 20}, blocking=True)
    local = (dt_util.now() - timedelta(hours=3)).replace(microsecond=0)
    await hass.services.async_call(
        DOMAIN, "add_coal",
        {"amount": 20, "time": local.replace(tzinfo=None).isoformat(" ")}, blocking=True,
    )
    coal = hass.data[DOMAIN][entry.entry_id].coal
    assert coal.added == 40
    assert coal.additions[1]["ts"] == local.timestamp()


async def test_coal_failure_keeps_boiler_sensors(hass, caplog):
    entry = await _setup(hass)
    coord = hass.data[DOMAIN][entry.entry_id]
    with patch.object(coord.coal, "process", side_effect=ValueError), patch(POST, return_value=FULL):
        await coord.async_refresh()
    assert coord.last_update_success
    caplog.clear()


WRITE = "custom_components.st480.api.ST480Api.write"
DELAY = "custom_components.st480.coordinator.VERIFY_DELAY"


async def _set(hass, key, value):
    await hass.services.async_call(
        "number", "set_value", {"entity_id": _coal(hass, "number", key), "value": value},
        blocking=True,
    )


async def test_no_control_unless_allowed(hass):
    await _setup(hass)
    registry = er.async_get(hass)
    assert registry.async_get_entity_id("number", DOMAIN, f"{HOST}_set_boiler") is None


async def test_setpoints(hass):
    entry = await _setup(hass, {"allow_write": True})
    for key, value, low, high in (
        ("set_boiler", "73", 45, 80), ("set_dhw", "51", 40, 60), ("set_valve_p1", "41", 10, 99)
    ):
        state = hass.states.get(_coal(hass, "number", key))
        assert (state.state, state.attributes["min"], state.attributes["max"]) == (value, low, high)

    changed = FULL.replace("654_51", "654_52")
    with patch(DELAY, 0), patch(WRITE) as write, patch(POST, return_value=changed):
        await _set(hass, "set_dhw", 52)
        await hass.data[DOMAIN][entry.entry_id].async_refresh()
        await hass.async_block_till_done()
        assert write.call_args.args[1:] == ("654", 52)
        await _set(hass, "set_dhw", 52)  # nothing to change, nothing sent
        assert write.call_count == 1
    assert hass.states.get(_coal(hass, "number", "set_dhw")).state == "52"


async def test_setpoint_rejected(hass):
    entry = await _setup(hass, {"allow_write": True})
    coord = hass.data[DOMAIN][entry.entry_id]
    with patch(DELAY, 0), patch(WRITE) as write, patch(POST, return_value=FULL):
        with pytest.raises(ServiceValidationError):
            await _set(hass, "set_boiler", 81)
        with pytest.raises(ServiceValidationError):
            await coord.async_write_setpoint("502", 44)
        with pytest.raises(KeyError):
            await coord.async_write_setpoint("648", 1)
        assert write.call_count == 0
        with pytest.raises(HomeAssistantError):  # controller keeps the old value
            await _set(hass, "set_boiler", 70)


async def test_write_request(hass, aioclient_mock):
    url = f"http://{HOST}/admin/cgi-bin/edition.cgi"
    aioclient_mock.post(url, text="")
    entry = await _setup(
        hass, {"allow_write": True, "admin_username": "admin", "admin_password": "y"}
    )
    coord = hass.data[DOMAIN][entry.entry_id]
    await coord.api.write(coord._session, "502", 70)
    method, called, data, _ = aioclient_mock.mock_calls[0]
    assert (method, str(called), data) == ("POST", url, "st=502_70")
    aioclient_mock.clear_requests()
    aioclient_mock.post(url, status=401)
    with pytest.raises(HomeAssistantError) as err:
        await coord.async_write_setpoint("502", 70)
    assert err.value.translation_key == "write_denied"


async def test_password_kept_when_left_empty(hass):
    entry = await _setup(hass, {"admin_username": "admin", "admin_password": "y"})
    with patch(POST, return_value=FULL):
        flow = await hass.config_entries.options.async_init(entry.entry_id)
        assert "y" not in [k.default() for k in flow["data_schema"].schema if callable(k.default)]
        await hass.config_entries.options.async_configure(
            flow["flow_id"], {"allow_write": True, "admin_username": "admin"}
        )
        await hass.async_block_till_done()
    assert entry.options["admin_password"] == "y"
