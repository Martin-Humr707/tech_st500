from __future__ import annotations
import asyncio
import aiohttp
from datetime import timedelta
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from .api import ST480Api, parse_pairs
from .const import DEFAULT_SCAN_INTERVAL

class ST480Coordinator(DataUpdateCoordinator[dict[str, str]]):
    def __init__(self, hass: HomeAssistant, api: ST480Api, scan_interval: int, request_gts: list[str]):
        super().__init__(
            hass,
            logger=__import__("logging").getLogger(__name__),
            name="st480",
            update_interval=timedelta(seconds=scan_interval or DEFAULT_SCAN_INTERVAL),
        )
        self.api = api
        self._session = aiohttp.ClientSession()
        self._request_gts = request_gts

    async def async_shutdown(self):
        await self._session.close()

    async def _async_update_data(self) -> dict[str, str]:
        try:
            # 1) bulk request (comma-separated)
            bulk = ",".join(self._request_gts)
            text = await self.api.post(self._session, bulk)
            data = parse_pairs(text)

            # If totally empty, treat as failure (host down / auth fail / etc.)
            if not data:
                raise UpdateFailed("Empty response")

            return data
        except Exception as err:
            raise UpdateFailed(str(err)) from err
