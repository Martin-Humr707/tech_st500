from __future__ import annotations
import re
import aiohttp
from dataclasses import dataclass
from .const import PAIR_REGEX

_PAIR_RE = re.compile(PAIR_REGEX)

def parse_pairs(text: str) -> dict[str, str]:
    """Extract key/value pairs from any response form (CSV or concatenated)."""
    out: dict[str, str] = {}
    for m in _PAIR_RE.finditer(text or ""):
        out[m.group(1)] = m.group(2)
    return out

def to_int16(x: int) -> int:
    x &= 0xFFFF
    return x - 0x10000 if x & 0x8000 else x

def apply_transform(raw: str | None, t: dict) -> float | int | str | None:
    if raw is None:
        return None
    if t.get("type") == "raw" or not t:
        return raw

    if t.get("type") in ("clock", "bits"):
        try:
            packed = int(raw)
        except ValueError:
            return None
        if t["type"] == "clock":  # hour and minute bytes -> minutes since midnight
            return (packed >> 8 & 0xFF) * 60 + (packed & 0xFF)
        return packed >> t["shift"] & t["mask"]

    if t.get("type") != "scale":
        return raw

    try:
        n = int(float(raw))
    except ValueError:
        return None

    if t.get("signed16"):
        n = to_int16(n)

    div = t.get("div", 1) or 1
    offset = t.get("offset", 0)
    val = n / div + offset

    r = t.get("round")
    if isinstance(r, int):
        p = 10 ** r
        val = round(val * p) / p
        if r == 0:
            return int(round(val))
        return float(val)

    return float(val)

@dataclass
class ST480Api:
    host: str
    username: str
    password: str
    timeout_s: int = 8
    # the web module may want another login for changes
    admin_username: str | None = None
    admin_password: str | None = None

    def url(self, gt: str) -> str:
        return f"http://{self.host}/user/cgi-bin/edition.cgi?gt={gt}"

    async def post(self, session: aiohttp.ClientSession, gt: str) -> str:
        auth = aiohttp.BasicAuth(self.username, self.password)
        async with session.post(
            self.url(gt),
            data=b"",
            auth=auth,
            timeout=aiohttp.ClientTimeout(total=self.timeout_s),
        ) as resp:
            resp.raise_for_status()
            return (await resp.text(errors="ignore")).strip()

    async def write(self, session: aiohttp.ClientSession, gt: str, value: int) -> None:
        """Send a setpoint the way the module's own web page does."""
        async with session.post(
            f"http://{self.host}/admin/cgi-bin/edition.cgi",
            data=f"st={gt}_{value}",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            auth=aiohttp.BasicAuth(
                self.admin_username or self.username,
                self.admin_password or self.password,
            ),
            timeout=aiohttp.ClientTimeout(total=self.timeout_s),
        ) as resp:
            resp.raise_for_status()
