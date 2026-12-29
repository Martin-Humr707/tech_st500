"""Simulated hopper, fed through the same readings the controller gives."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from custom_components.st480.coal import (
    BeforeFullError,
    CoalSettings,
    CoalTracker,
    FutureError,
)

START = datetime(2026, 12, 1, tzinfo=timezone.utc)
STEP = 10  # seconds
DUTY = 6  # the feeder runs in every 6th reading


class Sim:
    """1 kg/h boiler. `real` is the coal physically in the hopper."""

    def __init__(self, level=1.0, resolution=51200):
        self.t = CoalTracker(CoalSettings(225, 25, 20, 24))
        self.res, self.now, self.n = resolution, START, 0
        self.ctrl = level * 225
        self.real = self.ctrl + 25
        self.read()

    def read(self, feeder=False):
        level = int(max(0, self.ctrl) / 225 * self.res) / self.res
        self.t.process(level, feeder, self.now.timestamp(), self.now.date())

    def run(self, hours, watch=True):
        for _ in range(int(hours * 3600 / STEP)):
            self.now += timedelta(seconds=STEP)
            self.n += 1
            feeder = self.n % DUTY == 0
            if feeder:
                burnt = STEP * DUTY / 3600
                self.ctrl -= burnt
                self.real -= burnt
            if watch:
                self.read(feeder)

    def full(self):
        self.ctrl, self.real = 225, 250
        for _ in range(3):
            self.now += timedelta(seconds=STEP)
            self.read()


@pytest.mark.parametrize("resolution", [51200, 200, 100])
def test_consumption_and_rate(resolution):
    s = Sim(resolution=resolution)
    s.run(48)
    step = 225 / resolution
    assert s.t.total == pytest.approx(48, abs=step + 0.1)
    assert s.t.remaining == pytest.approx(s.real, abs=step + 0.1)
    assert s.t.rate == pytest.approx(1, abs=step / 24 + 0.02)
    assert s.t.consumed_today(START.date()) == pytest.approx(24, abs=step + 0.1)
    assert s.t.consumed_7_days(s.now.date()) == pytest.approx(s.t.total)


@pytest.mark.parametrize("resolution", [51200, 100])
def test_reserve_counts_down_below_zero(resolution):
    s = Sim(level=0.1, resolution=resolution)  # 22.5 kg above the empty point
    s.run(22.5 + 10)
    assert s.t.level == 0
    assert s.t.remaining == pytest.approx(15, abs=2.5)
    assert s.t.reserve_reached
    assert s.t.hours_to_reserve == 0


def test_buckets_entered_later_give_same_result():
    a, b = Sim(level=0.1), Sim(level=0.1)
    for s in (a, b):
        s.run(20)
    when = a.now
    a.real += 40
    b.real += 40
    a.t.add(40, when.timestamp(), when.timestamp())
    for s in (a, b):
        s.run(30)
    assert b.t.remaining < a.t.remaining  # not entered yet: warns early, never late
    b.t.add(40, when.timestamp(), b.now.timestamp())
    assert b.t.remaining == pytest.approx(a.t.remaining)
    assert a.t.remaining == pytest.approx(a.real, abs=1)
    assert a.t.total == pytest.approx(b.t.total)  # adding coal is not consumption


def test_late_entry_after_estimate_hit_zero():
    s = Sim(level=0.1)
    s.run(20)
    when, s.real = s.now, s.real + 40
    s.run(35)
    assert s.t.remaining == 0
    s.t.add(40, when.timestamp(), s.now.timestamp())
    assert s.t.remaining == pytest.approx(s.real, abs=1)


def test_full_resets_and_ignores_older_buckets():
    s = Sim(level=0.1)
    s.run(10)
    s.t.add(20, s.now.timestamp(), s.now.timestamp())
    before = s.now
    s.run(5)
    left = s.t.remaining
    s.full()
    assert s.t.remaining == pytest.approx(250, abs=0.1)
    assert s.t.last_refill_kg == pytest.approx(250 - left, abs=0.1)
    assert s.t.undo() is None
    with pytest.raises(BeforeFullError):
        s.t.add(20, before.timestamp(), s.now.timestamp())
    with pytest.raises(FutureError):
        s.t.add(20, s.now.timestamp() + 3600, s.now.timestamp())


def test_undo():
    s = Sim(level=0.5)
    kg = s.t.remaining
    s.t.add(40, s.now.timestamp(), s.now.timestamp())
    assert s.t.remaining == kg + 40
    assert s.t.undo()["kg"] == 40
    assert s.t.remaining == kg


def test_glitch_is_ignored():
    s = Sim(level=0.6)
    s.run(1)
    kg, total = s.t.remaining, s.t.total
    for level in (0.0, 0.6, 1.0, 1.0):
        s.now += timedelta(seconds=STEP)
        s.t.process(level, False, s.now.timestamp(), s.now.date())
    s.now += timedelta(seconds=STEP)
    s.read()
    assert s.t.remaining == pytest.approx(kg, abs=0.05)
    assert s.t.total == pytest.approx(total, abs=0.05)
    assert s.t.last_full is None


def test_outage_catches_up_without_spoiling_learning():
    s = Sim(level=0.9)
    s.run(24)
    per_second = s.t.kg_per_feeder_second
    s.run(10, watch=False)
    s.run(1)
    assert s.t.remaining == pytest.approx(s.real, abs=0.2)
    assert s.t.kg_per_feeder_second == pytest.approx(per_second, rel=0.02)


def test_warning_and_buckets():
    s = Sim(level=0.25)  # 56 kg above the empty point, 1 kg/h
    s.run(10)
    assert not s.t.refill_soon
    s.run(24)
    assert s.t.refill_soon and not s.t.reserve_reached
    s.full()
    assert not s.t.refill_soon
    s.t.level = 0.0
    assert s.t.buckets_to_full == 12


def test_state_survives_restart():
    import json

    s = Sim(level=0.5)
    s.run(12)
    s.t.add(20, s.now.timestamp(), s.now.timestamp())
    restored = CoalTracker(s.t.settings, json.loads(json.dumps(s.t.as_dict())))
    assert restored.remaining == s.t.remaining
    assert restored.rate == s.t.rate
    assert restored.kg_per_feeder_second == s.t.kg_per_feeder_second


def test_reserve_counts_down_even_before_anything_is_learnt():
    s = Sim(level=0.0)  # installed while the controller already says "empty"
    s.run(5)
    assert s.t.remaining == pytest.approx(20, abs=0.5)
