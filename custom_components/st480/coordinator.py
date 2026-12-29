from __future__ import annotations

import logging
import time
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ST480Api, parse_pairs
from .const import DEFAULT_SCAN_INTERVAL, STALE_AFTER

_LOGGER = logging.getLogger(__name__)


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
        now = time.monotonic()
        self._seen.update({gt: (value, now) for gt, value in fresh.items()})
        self._seen = {
            gt: (value, seen)
            for gt, (value, seen) in self._seen.items()
            if now - seen <= STALE_AFTER
        }
        return {gt: value for gt, (value, _) in self._seen.items()}
