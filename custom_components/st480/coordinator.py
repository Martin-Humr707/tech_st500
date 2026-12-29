from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import ST480Api, parse_pairs
from .coal import BeforeFullError, CoalSettings, CoalTracker, FutureError
from .const import (
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    FUEL_FULL_RAW,
    GT_FEEDER,
    GT_FUEL,
    STALE_AFTER,
)

_LOGGER = logging.getLogger(__name__)

SAVE_DELAY = 300  # seconds
FORM_REFRESH = timedelta(minutes=30)
FORM_KEEP = timedelta(hours=2)


class CoalForm:
    """Values the user is filling in before pressing Save."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.kg = 0.0
        self._time = dt_util.utcnow()
        self._edited: datetime | None = None

    def set_time(self, value: datetime) -> None:
        self._time = value
        self._edited = dt_util.utcnow()

    def shown_time(self) -> datetime:
        now = dt_util.utcnow()
        if self._edited and now - self._edited > FORM_KEEP:
            self._edited = None  # forgotten edit
        if not self._edited and abs(now - self._time) > FORM_REFRESH:
            self._time = now
        return self._time

    def chosen_time(self) -> datetime | None:
        """Edited time, or None for now."""
        shown = self.shown_time()
        return shown if self._edited else None


class ST480Coordinator(DataUpdateCoordinator[dict[str, str]]):
    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        api: ST480Api,
        scan_interval: int,
        request_gts: list[str],
    ) -> None:
        super().__init__(
            hass,
            logger=_LOGGER,
            config_entry=entry,
            name="st480",
            update_interval=timedelta(seconds=scan_interval or DEFAULT_SCAN_INTERVAL),
        )
        self.api = api
        self._session = async_get_clientsession(hass)
        self._request_gts = request_gts
        # register -> (value, monotonic time it was last received)
        self._seen: dict[str, tuple[str, float]] = {}
        self._store: Store[dict] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.coal")
        self.coal: CoalTracker
        self.form = CoalForm()

    async def async_load_coal(self, settings: CoalSettings) -> None:
        self.coal = CoalTracker(settings, await self._store.async_load())

    async def async_save_coal(self) -> None:
        await self._store.async_save(self.coal.as_dict())

    def _track_coal(self, fresh: dict[str, str]) -> None:
        fuel, feeder = fresh.get(GT_FUEL), fresh.get(GT_FEEDER)
        self.coal.process(
            None if fuel is None else int(fuel) / FUEL_FULL_RAW,
            None if feeder is None else int(feeder) != 0,
            dt_util.utcnow().timestamp(),
            dt_util.now().date(),
        )
        self._store.async_delay_save(self.coal.as_dict, SAVE_DELAY)

    async def async_add_coal(self, kg: float, when: datetime | None = None) -> None:
        """Record coal added to the hopper without confirming "full"."""
        now = dt_util.utcnow()
        if kg <= 0:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="coal_no_amount"
            )
        try:
            self.coal.add(kg, (when or now).timestamp(), now.timestamp())
        except FutureError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="coal_future"
            ) from err
        except BeforeFullError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="coal_before_full"
            ) from err
        await self.async_save_coal()
        self.async_update_listeners()

    async def async_undo_coal(self) -> None:
        if self.coal.undo() is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="coal_nothing_to_undo"
            )
        await self.async_save_coal()
        self.async_update_listeners()

    async def _async_update_data(self) -> dict[str, str]:
        try:
            text = await self.api.post(self._session, ",".join(self._request_gts))
        except Exception as err:
            raise UpdateFailed(f"{type(err).__name__}: {err}") from err

        fresh = parse_pairs(text)
        # If totally empty, treat as failure (host down / auth fail / etc.)
        if not fresh:
            raise UpdateFailed("Empty response")

        # The web module sometimes leaves registers out of a response. Bridge short
        # gaps with the last value, but drop it once it is older than STALE_AFTER.
        try:
            self._track_coal(fresh)
        except Exception:  # accounting must never take the boiler sensors down
            _LOGGER.exception("Coal accounting failed")

        now = time.monotonic()
        self._seen.update({gt: (value, now) for gt, value in fresh.items()})
        self._seen = {
            gt: (value, seen)
            for gt, (value, seen) in self._seen.items()
            if now - seen <= STALE_AFTER
        }
        return {gt: value for gt, (value, _) in self._seen.items()}
