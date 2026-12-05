"""Fake-clock tests: no database, worker, or paid inference."""
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import TypeAdapter, ValidationError

from agent_platform.workflow_triggers import (
    CalendarTrigger, IntervalTrigger, OneShotTrigger, TimeTrigger,
    next_fire, occurrence_id,
)


def dt(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def test_one_shot_and_exclusive_expiration():
    trigger = OneShotTrigger(at=dt("2026-12-06T14:00:00Z"))
    due = dt("2026-12-06T14:00:00Z")
    assert next_fire(trigger, dt("2026-12-06T13:59:00Z")) == due
    assert next_fire(trigger, due) is None
    assert next_fire(trigger, dt("2026-12-06T13:00:00Z"), expires_at=due) is None


def test_interval_stays_anchored_after_late_execution():
    trigger = IntervalTrigger(anchor=dt("2026-12-05T12:00:00Z"), seconds=3600)
    assert next_fire(trigger, dt("2026-12-05T11:00:00Z")) == trigger.anchor
    assert next_fire(trigger, dt("2026-12-05T12:01:01Z")) == dt("2026-12-05T13:00:00Z")
    assert next_fire(trigger, dt("2026-12-05T13:00:00Z")) == dt("2026-12-05T14:00:00Z")


def test_daily_local_time_tracks_dst():
    trigger = CalendarTrigger(zone="America/Chicago", local_time="08:00:00")
    assert next_fire(trigger, dt("2026-03-07T15:00:00Z")) == dt("2026-03-08T13:00:00Z")
    assert next_fire(trigger, dt("2026-10-31T15:00:00Z")) == dt("2026-11-01T14:00:00Z")


def test_dst_gap_skips_and_fold_fires_once():
    spring = CalendarTrigger(zone="America/Chicago", local_time="02:30:00")
    assert next_fire(spring, dt("2026-03-08T00:00:00Z")) == dt("2026-03-09T07:30:00Z")
    fall = CalendarTrigger(zone="America/Chicago", local_time="01:30:00")
    first = next_fire(fall, dt("2026-11-01T00:00:00Z"))
    assert first == dt("2026-11-01T06:30:00Z")
    assert next_fire(fall, first) == dt("2026-11-02T07:30:00Z")


def test_weekdays_and_missing_month_day():
    weekly = CalendarTrigger(zone="UTC", local_time="08:00:00", weekdays=(0, 4))
    assert next_fire(weekly, dt("2026-12-04T08:00:00Z")) == dt("2026-12-07T08:00:00Z")
    monthly = CalendarTrigger(zone="UTC", local_time="08:00:00", month_days=(31,))
    assert next_fire(monthly, dt("2027-01-31T08:00:00Z")) == dt("2027-03-31T08:00:00Z")


@pytest.mark.parametrize("kwargs", [
    {"zone":"Not/AZone","local_time":"08:00:00"},
    {"zone":"UTC","local_time":"08:00:00+01:00"},
    {"zone":"UTC","local_time":"08:00:00","weekdays":[1,1]},
    {"zone":"UTC","local_time":"08:00:00","weekdays":[7]},
    {"zone":"UTC","local_time":"08:00:00","month_days":[0]},
    {"zone":"UTC","local_time":"08:00:00","weekdays":[1],"month_days":[1]},
])
def test_invalid_calendar_rules(kwargs):
    with pytest.raises(ValidationError):
        CalendarTrigger(**kwargs)


def test_invalid_offsets_and_interval():
    with pytest.raises(ValidationError):
        OneShotTrigger(at=datetime(2026,12,5))
    with pytest.raises(ValidationError):
        IntervalTrigger(anchor=dt("2026-12-05T00:00:00Z"),seconds=59)
    with pytest.raises(ValueError):
        next_fire(OneShotTrigger(at=dt("2026-12-05T00:00:00Z")),datetime(2026,12,4))


def test_typed_serialization_and_occurrence_identity():
    adapter = TypeAdapter(TimeTrigger)
    trigger = CalendarTrigger(zone="America/Chicago", local_time="08:00:00")
    assert adapter.validate_json(adapter.dump_json(trigger)) == trigger
    sid = uuid4()
    a = dt("2026-12-05T14:00:00Z")
    b = dt("2026-12-05T08:00:00-06:00")
    assert occurrence_id(sid,a) == occurrence_id(sid,b)
    assert occurrence_id(sid,a) != occurrence_id(uuid4(),a)
    assert occurrence_id(sid,a) != occurrence_id(sid,dt("2026-12-06T14:00:00Z"))
