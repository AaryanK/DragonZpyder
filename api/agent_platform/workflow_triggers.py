"""Deterministic workflow trigger primitives (no dispatch or authority grants).

Persist subscriptions separately from immutable per-occurrence execution plans.
These functions do not create a Hatchet schedule or authorize unattended work.
All timestamps passed to the dispatcher are UTC; calendar rules use IANA zones.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, model_validator


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("An explicit timezone offset is required")
    return value.astimezone(timezone.utc)


class OneShotTrigger(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: Literal["once"] = "once"
    at: datetime

    @model_validator(mode="after")
    def validate_time(self):
        _utc(self.at)
        return self


class IntervalTrigger(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: Literal["interval"] = "interval"
    anchor: datetime
    seconds: int = Field(ge=60, le=31_536_000, strict=True)

    @model_validator(mode="after")
    def validate_time(self):
        _utc(self.anchor)
        return self


class CalendarTrigger(BaseModel):
    """Daily, selected weekdays, or selected month days at a local time.

    Weekdays use Monday=0. Missing month days (e.g. February 31) and
    nonexistent DST wall times are skipped. During a fold only the earlier
    instant fires; a repeated wall-clock time must not create two occurrences.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)
    kind: Literal["calendar"] = "calendar"
    zone: str = Field(min_length=1, max_length=128)
    local_time: time
    weekdays: tuple[Annotated[int, Field(ge=0, le=6, strict=True)], ...] = ()
    month_days: tuple[Annotated[int, Field(ge=1, le=31, strict=True)], ...] = ()

    @model_validator(mode="after")
    def validate_rule(self):
        if self.local_time.tzinfo is not None:
            raise ValueError("Calendar time must be local; zone is separate")
        if self.local_time.microsecond or self.local_time.fold:
            raise ValueError("Calendar time must be an unambiguous whole second")
        if self.weekdays and self.month_days:
            raise ValueError("Choose weekdays or month days, not both")
        if len(set(self.weekdays)) != len(self.weekdays) or len(set(self.month_days)) != len(self.month_days):
            raise ValueError("Duplicate calendar selectors")
        try:
            ZoneInfo(self.zone)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("Unknown IANA time zone") from exc
        return self


TimeTrigger = Annotated[OneShotTrigger | IntervalTrigger | CalendarTrigger, Field(discriminator="kind")]


def _calendar_instant(rule: CalendarTrigger, day: date, zone: ZoneInfo) -> datetime | None:
    if rule.weekdays and day.weekday() not in rule.weekdays:
        return None
    if rule.month_days and day.day not in rule.month_days:
        return None
    wall = datetime.combine(day, rule.local_time)
    candidates = set()
    for fold in (0, 1):
        candidate = wall.replace(tzinfo=zone, fold=fold).astimezone(timezone.utc)
        if candidate.astimezone(zone).replace(tzinfo=None) == wall:
            candidates.add(candidate)
    return min(candidates) if candidates else None


def next_fire(trigger: TimeTrigger, after: datetime, *, expires_at: datetime | None = None) -> datetime | None:
    """Earliest scheduled instant strictly after the supplied cursor.

    Expiration is exclusive. Interval rules are anchored, never drift with
    actual execution duration. No replay/backfill policy is implied: a durable
    caller must choose whether the cursor is the previous due time or now.
    """
    after = _utc(after)
    expiry = _utc(expires_at) if expires_at is not None else None
    if expiry is not None and after >= expiry:
        return None
    if isinstance(trigger, OneShotTrigger):
        due = _utc(trigger.at)
        if due <= after:
            return None
    elif isinstance(trigger, IntervalTrigger):
        anchor = _utc(trigger.anchor)
        period = timedelta(seconds=trigger.seconds)
        due = anchor if after < anchor else anchor + ((after - anchor) // period + 1) * period
    elif isinstance(trigger, CalendarTrigger):
        zone = ZoneInfo(trigger.zone)
        day = after.astimezone(zone).date()
        due = None
        # Daily/weekday/month-day rules always recur inside this bounded
        # search, even across skipped month days or DST gaps.
        for offset in range(367):
            candidate = _calendar_instant(trigger, day + timedelta(days=offset), zone)
            if candidate is not None and candidate > after:
                due = candidate
                break
        if due is None:
            raise ValueError("No calendar occurrence found within search bound")
    else:
        raise TypeError("Unsupported time trigger")
    return due if expiry is None or due < expiry else None


def occurrence_id(subscription_id: UUID, due_at: datetime) -> UUID:
    """Stable occurrence identity across offsets, retries, and worker restarts."""
    return uuid5(subscription_id, "dz-workflow-occurrence:" + _utc(due_at).isoformat())
