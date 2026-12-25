"""Host-injected clock, timezone, elapsed-time, and deadline circuit for MINTRA.

Wall-clock time and monotonic elapsed time are deliberately separate:
wall time can be adjusted; monotonic time is only comparable within the
same explicitly named clock domain. This module does not schedule jobs.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import time
from typing import Protocol
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


TIME_SCHEMA = "nebula.mintra_time_snapshot/1"
ELAPSED_SCHEMA = "nebula.mintra_elapsed_measurement/1"
DEADLINE_SCHEMA = "nebula.mintra_deadline_assessment/1"


class ClockAdapter(Protocol):
    """Host-provided clock interface."""

    def wall_time(self) -> datetime:
        """Return an aware datetime representing the host wall clock."""

    def monotonic_ns(self) -> int:
        """Return monotonic nanoseconds from the host runtime."""


class SystemClockAdapter:
    """Explicit adapter for the host operating-system clock."""

    def wall_time(self) -> datetime:
        return datetime.now(timezone.utc)

    def monotonic_ns(self) -> int:
        return time.monotonic_ns()


@dataclass(frozen=True)
class MintraTimeSnapshot:
    schema: str
    utc_time: str
    local_time: str
    timezone_name: str
    utc_offset_seconds: int
    unix_timestamp: float
    monotonic_ns: int
    clock_domain_id: str
    source_id: str
    time_quality: str
    timezone_database: str

    def to_dict(self) -> dict:
        return asdict(self)


class MintraTimeCircuit:
    """Read explicit time sources and make bounded temporal assessments."""

    def __init__(self, agent, clock: ClockAdapter, *, clock_domain_id: str):
        if not callable(getattr(agent, "process", None)):
            raise TypeError("agent must expose MINTRAAgent.process")
        if not callable(getattr(clock, "wall_time", None)) or not callable(
            getattr(clock, "monotonic_ns", None)
        ):
            raise TypeError("clock must implement wall_time and monotonic_ns")
        if not isinstance(clock_domain_id, str) or not clock_domain_id.strip():
            raise ValueError("clock_domain_id must be explicit non-empty text")
        self.agent = agent
        self.clock = clock
        self.clock_domain_id = clock_domain_id.strip()

    def read_time(self, timezone_name: str = "UTC") -> MintraTimeSnapshot:
        if not isinstance(timezone_name, str) or not timezone_name.strip():
            raise ValueError("timezone_name must be non-empty text")
        try:
            zone = ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError("timezone_name must be a known IANA timezone") from exc

        wall = self.clock.wall_time()
        if not isinstance(wall, datetime) or wall.tzinfo is None or wall.utcoffset() is None:
            raise ValueError("clock wall_time must return a timezone-aware datetime")
        utc = wall.astimezone(timezone.utc)
        local = utc.astimezone(zone)
        monotonic = self.clock.monotonic_ns()
        if isinstance(monotonic, bool) or not isinstance(monotonic, int) or monotonic < 0:
            raise ValueError("clock monotonic_ns must return a non-negative integer")

        offset = local.utcoffset()
        assert offset is not None
        return MintraTimeSnapshot(
            schema=TIME_SCHEMA,
            utc_time=utc.isoformat(),
            local_time=local.isoformat(),
            timezone_name=timezone_name,
            utc_offset_seconds=int(offset.total_seconds()),
            unix_timestamp=utc.timestamp(),
            monotonic_ns=monotonic,
            clock_domain_id=self.clock_domain_id,
            source_id="HOST_INJECTED_CLOCK_ADAPTER",
            time_quality="HOST_CLOCK_UNVERIFIED",
            timezone_database="PYTHON_ZONEINFO",
        )

    def measure_elapsed(
        self, start: MintraTimeSnapshot | dict,
        end: MintraTimeSnapshot | dict,
    ) -> dict:
        first = start.to_dict() if isinstance(start, MintraTimeSnapshot) else start
        last = end.to_dict() if isinstance(end, MintraTimeSnapshot) else end
        for name, item in (("start", first), ("end", last)):
            if not isinstance(item, dict) or item.get("schema") != TIME_SCHEMA:
                raise ValueError(name + " must be a MINTRA time snapshot")
            if item.get("clock_domain_id") != self.clock_domain_id:
                raise ValueError(name + " belongs to a different clock domain")
            value = item.get("monotonic_ns")
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(name + " has an invalid monotonic_ns")
        if last["monotonic_ns"] < first["monotonic_ns"]:
            raise ValueError("monotonic clock moved backwards within the supplied domain")
        elapsed_ns = last["monotonic_ns"] - first["monotonic_ns"]
        return {
            "schema": ELAPSED_SCHEMA,
            "clock_domain_id": self.clock_domain_id,
            "start_utc": first.get("utc_time"),
            "end_utc": last.get("utc_time"),
            "elapsed_nanoseconds": elapsed_ns,
            "elapsed_seconds": elapsed_ns / 1_000_000_000,
            "measurement_source": "MONOTONIC_CLOCK",
            "wall_clock_used_for_duration": False,
            "cross_process_comparability_guaranteed": False,
        }

    def assess_deadline(
        self, deadline: str, *, timezone_name: str = "UTC",
        snapshot: MintraTimeSnapshot | dict | None = None,
    ) -> dict:
        if not isinstance(deadline, str) or not deadline.strip():
            raise ValueError("deadline must be an ISO-8601 timestamp")
        try:
            due = datetime.fromisoformat(deadline.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("deadline must be a valid ISO-8601 timestamp") from exc
        if due.tzinfo is None or due.utcoffset() is None:
            raise ValueError("deadline must include a timezone offset")

        current = snapshot or self.read_time(timezone_name)
        now = current.to_dict() if isinstance(current, MintraTimeSnapshot) else current
        if not isinstance(now, dict) or now.get("schema") != TIME_SCHEMA:
            raise ValueError("snapshot must be a MINTRA time snapshot")
        if now.get("clock_domain_id") != self.clock_domain_id:
            raise ValueError("snapshot belongs to a different clock domain")
        try:
            observed = datetime.fromisoformat(now["utc_time"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("snapshot must contain a valid utc_time") from exc
        if observed.tzinfo is None or observed.utcoffset() is None:
            raise ValueError("snapshot utc_time must include a timezone offset")

        remaining = (due.astimezone(timezone.utc) - observed.astimezone(timezone.utc)).total_seconds()
        status = "OVERDUE" if remaining < 0 else ("DUE" if remaining == 0 else "NOT_DUE")
        return {
            "schema": DEADLINE_SCHEMA,
            "deadline_utc": due.astimezone(timezone.utc).isoformat(),
            "observed_utc": observed.astimezone(timezone.utc).isoformat(),
            "status": status,
            "seconds_until_deadline": max(remaining, 0.0),
            "seconds_overdue": max(-remaining, 0.0),
            "clock_domain_id": now.get("clock_domain_id"),
            "time_quality": now.get("time_quality", "UNKNOWN"),
            "notification_scheduled": False,
            "external_action_executed": False,
            "owner_review_required": True,
        }
