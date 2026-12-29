"""Coal accounting. No Home Assistant imports, so it can be tested on its own.

The controller derives its fuel level from screw rotation: 100 % after the user
confirms "full", 0 % at the "empty" point the user calibrated. It knows nothing
about buckets added without confirming "full", and it stops at 0 % although the
reserve is still burning. Remaining coal is therefore

    span * level + reserve + buckets added since "full" - coal burnt below 0 %

Coal burnt below 0 % comes from feeder running time. How much coal one second of
feeding moves is learnt while the level is above 0 %.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta

CONFIRM_STEP = 0.01  # a bigger change of level has to be confirmed ...
CONFIRM_READS = 3  # ... by this many consecutive readings
FULL_LEVEL = 0.98
MAX_GAP = 60.0  # seconds between readings after which the feeder was not observed
LEARN_MIN_KG = 5.0
ASSUMED_RATE = 1.0  # kg/h below 0 % until the real rate is known
LEARN_MAX_KG = 100.0
SAMPLE_EVERY = 600.0
RATE_WINDOW = 24 * 3600.0
RATE_MIN = 6 * 3600.0
KEEP_DAYS = 400
KEEP_ADDITIONS = 50
LEAD_HYSTERESIS_H = 6.0


class BeforeFullError(ValueError):
    """The addition happened before the last confirmed "full"."""


class FutureError(ValueError):
    """The addition is in the future."""


@dataclass
class CoalSettings:
    span: float
    reserve: float
    bucket: float
    lead_hours: float

    @property
    def capacity(self) -> float:
        return self.span + self.reserve


class CoalTracker:
    def __init__(self, settings: CoalSettings, state: dict | None = None) -> None:
        self.settings = settings
        s = state or {}
        self.level: float | None = s.get("level")
        self.below: float = s.get("below", 0.0)
        self.total: float = s.get("total", 0.0)
        self.days: dict[str, float] = dict(s.get("days", {}))
        self.additions: list[dict] = list(s.get("additions", []))
        self.last_full: float | None = s.get("last_full")
        self.last_refill_kg: float | None = s.get("last_refill_kg")
        self.learn_kg: float = s.get("learn_kg", 0.0)
        self.learn_s: float = s.get("learn_s", 0.0)
        self.samples: list[list[float]] = [list(x) for x in s.get("samples", [])]
        self.last_ts: float | None = s.get("last_ts")
        self.refill_soon: bool = s.get("refill_soon", False)
        # not persisted
        self._pending: list[float] = []
        self._feeder_s = 0.0  # observed since the level last moved
        self._gap = True  # feeder not watched for the whole time since then

    def as_dict(self) -> dict:
        return {
            key: getattr(self, key)
            for key in (
                "level", "below", "total", "days", "additions", "last_full",
                "last_refill_kg", "learn_kg", "learn_s", "samples", "last_ts",
                "refill_soon",
            )
        }

    # ---- readings ----

    def process(self, level: float | None, feeder: bool | None, ts: float, day: date) -> None:
        """Take one reading. `None` means the register was missing."""
        elapsed = max(0.0, ts - self.last_ts) if self.last_ts is not None else 0.0
        self.last_ts = ts
        observed = feeder is not None and 0 < elapsed <= MAX_GAP
        if observed:
            if feeder:
                self._feeder_s += elapsed
        elif elapsed:
            self._gap = True

        if self.level == 0:
            self._burn_reserve(elapsed, feeder if observed else None, day)
        if level is not None:
            self._take_level(min(1.0, max(0.0, level)), ts, day)

        self._sample(ts)
        self._update_refill_soon()

    def _burn_reserve(self, elapsed: float, feeder: bool | None, day: date) -> None:
        per_second = self.kg_per_feeder_second
        if feeder is not None and per_second is not None:
            burnt = elapsed * per_second if feeder else 0.0
        else:
            burnt = elapsed / 3600 * (ASSUMED_RATE if self.rate is None else self.rate)
        self.below += burnt
        self._consume(burnt, day)

    def _take_level(self, level: float, ts: float, day: date) -> None:
        if self.level is None:
            self.level = level
            return
        change = level - self.level
        if abs(change) > CONFIRM_STEP:
            if self._pending and abs(level - self._pending[-1]) > CONFIRM_STEP:
                self._pending.clear()
            self._pending.append(level)
            if len(self._pending) < CONFIRM_READS:
                return
        self._pending.clear()

        if change < 0:
            burnt = -change * self.settings.span
            self._consume(burnt, day)
            if not self._gap:
                self._learn(burnt, self._feeder_s)
            self.level = level
            self._feeder_s, self._gap = 0.0, False
        elif change > CONFIRM_STEP:
            if level >= FULL_LEVEL:
                self.last_refill_kg = max(0.0, self.settings.capacity - self.remaining)
                self.last_full = ts
            self.below = 0.0
            self.level = level
            self._feeder_s, self._gap = 0.0, True
        # smaller rises are jitter: keep the lower level so nothing is counted twice

    def _learn(self, kg: float, seconds: float) -> None:
        self.learn_kg += kg
        self.learn_s += seconds
        if self.learn_kg > LEARN_MAX_KG:  # slowly forget, coal differs
            self.learn_kg /= 2
            self.learn_s /= 2

    def _consume(self, kg: float, day: date) -> None:
        if kg <= 0:
            return
        self.total += kg
        key = day.isoformat()
        self.days[key] = self.days.get(key, 0.0) + kg
        if len(self.days) > KEEP_DAYS:
            for old in sorted(self.days)[:-KEEP_DAYS]:
                del self.days[old]

    def _sample(self, ts: float) -> None:
        if self.samples and ts - self.samples[-1][0] < SAMPLE_EVERY:
            return
        self.samples.append([ts, self.total])
        while len(self.samples) > 2 and ts - self.samples[1][0] >= RATE_WINDOW:
            self.samples.pop(0)

    def _update_refill_soon(self) -> None:
        hours = self.hours_to_reserve
        if hours is None:
            return
        limit = self.settings.lead_hours
        self.refill_soon = hours <= limit + (LEAD_HYSTERESIS_H if self.refill_soon else 0)

    # ---- buckets ----

    def add(self, kg: float, ts: float, now: float) -> None:
        """Record coal added at `ts` without confirming "full"."""
        if ts > now + 60:
            raise FutureError
        if self.last_full is not None and ts <= self.last_full:
            raise BeforeFullError
        self.additions.append({"ts": ts, "kg": kg})
        del self.additions[:-KEEP_ADDITIONS]
        self._update_refill_soon()

    def undo(self) -> dict | None:
        """Drop the addition that was entered last, if it still counts."""
        if not self.additions or not self._counts(self.additions[-1]):
            return None
        removed = self.additions.pop()
        self._update_refill_soon()
        return removed

    def _counts(self, addition: dict) -> bool:
        return self.last_full is None or addition["ts"] > self.last_full

    # ---- results ----

    @property
    def added(self) -> float:
        return sum(a["kg"] for a in self.additions if self._counts(a))

    @property
    def remaining(self) -> float | None:
        if self.level is None:
            return None
        s = self.settings
        kg = s.span * self.level + s.reserve + self.added - self.below
        return min(s.capacity, max(0.0, kg))

    @property
    def kg_per_feeder_second(self) -> float | None:
        if self.learn_kg < LEARN_MIN_KG or self.learn_s <= 0:
            return None
        return self.learn_kg / self.learn_s

    @property
    def rate(self) -> float | None:
        """Average consumption in kg/h over the last day."""
        if not self.samples or self.last_ts is None:
            return None
        seconds = self.last_ts - self.samples[0][0]
        if seconds < RATE_MIN:
            return None
        return (self.total - self.samples[0][1]) / seconds * 3600

    def _hours(self, kg: float | None) -> float | None:
        if kg is None or not self.rate:
            return None
        return max(0.0, kg) / self.rate

    @property
    def hours_to_empty(self) -> float | None:
        return self._hours(self.remaining)

    @property
    def hours_to_reserve(self) -> float | None:
        kg = self.remaining
        if kg is not None and kg <= self.settings.reserve:
            return 0.0
        return self._hours(None if kg is None else kg - self.settings.reserve)

    @property
    def buckets_to_full(self) -> int | None:
        kg = self.remaining
        if kg is None:
            return None
        return math.ceil(round((self.settings.capacity - kg) / self.settings.bucket, 6))

    @property
    def reserve_reached(self) -> bool | None:
        kg = self.remaining
        return None if kg is None else kg <= self.settings.reserve

    def consumed_today(self, day: date) -> float:
        return self.days.get(day.isoformat(), 0.0)

    def consumed_7_days(self, day: date) -> float:
        return sum(self.consumed_today(day - timedelta(days=i)) for i in range(7))

    def consumed_month(self, day: date) -> float:
        prefix = day.isoformat()[:8]
        return sum(kg for key, kg in self.days.items() if key.startswith(prefix))
