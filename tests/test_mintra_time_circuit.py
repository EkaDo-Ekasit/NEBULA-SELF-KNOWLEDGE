"""Tests for MINTRA time circuit."""
import unittest
from datetime import datetime, timezone, timedelta

from src.mintra_agent import MINTRAAgent
from src.mintra_time_circuit import MintraTimeCircuit


class FakeClock:
    def __init__(self, wall, monotonic=1_000_000_000):
        self.wall = wall
        self.monotonic = monotonic

    def wall_time(self):
        return self.wall

    def monotonic_ns(self):
        return self.monotonic


class MintraTimeCircuitTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent()
        self.clock = FakeClock(datetime(2026, 12, 25, 1, 0, tzinfo=timezone.utc))
        self.circuit = MintraTimeCircuit(
            self.agent, self.clock, clock_domain_id="test-process-clock"
        )

    def test_reads_utc_and_bangkok_local_time(self):
        result = self.circuit.read_time("Asia/Bangkok")
        self.assertEqual(result.utc_time, "2026-12-25T01:00:00+00:00")
        self.assertEqual(result.local_time, "2026-12-25T08:00:00+07:00")
        self.assertEqual(result.utc_offset_seconds, 25200)

    def test_snapshot_marks_host_clock_unverified(self):
        result = self.circuit.read_time()
        self.assertEqual(result.time_quality, "HOST_CLOCK_UNVERIFIED")
        self.assertEqual(result.source_id, "HOST_INJECTED_CLOCK_ADAPTER")

    def test_unknown_timezone_is_rejected(self):
        with self.assertRaises(ValueError):
            self.circuit.read_time("Mars/Olympus")

    def test_naive_wall_clock_is_rejected(self):
        bad = FakeClock(datetime(2026, 12, 25, 1, 0))
        circuit = MintraTimeCircuit(self.agent, bad, clock_domain_id="test")
        with self.assertRaises(ValueError):
            circuit.read_time()

    def test_invalid_monotonic_value_is_rejected(self):
        bad = FakeClock(datetime.now(timezone.utc), -1)
        circuit = MintraTimeCircuit(self.agent, bad, clock_domain_id="test")
        with self.assertRaises(ValueError):
            circuit.read_time()

    def test_elapsed_uses_monotonic_not_wall_clock(self):
        start = self.circuit.read_time()
        self.clock.wall = self.clock.wall - timedelta(hours=4)
        self.clock.monotonic += 2_500_000_000
        end = self.circuit.read_time()
        result = self.circuit.measure_elapsed(start, end)
        self.assertEqual(result["elapsed_nanoseconds"], 2_500_000_000)
        self.assertEqual(result["elapsed_seconds"], 2.5)
        self.assertFalse(result["wall_clock_used_for_duration"])

    def test_elapsed_rejects_different_clock_domain(self):
        start = self.circuit.read_time().to_dict()
        start["clock_domain_id"] = "other-process"
        end = self.circuit.read_time()
        with self.assertRaises(ValueError):
            self.circuit.measure_elapsed(start, end)

    def test_elapsed_rejects_monotonic_regression(self):
        start = self.circuit.read_time()
        self.clock.monotonic -= 1
        end = self.circuit.read_time()
        with self.assertRaises(ValueError):
            self.circuit.measure_elapsed(start, end)

    def test_deadline_not_due(self):
        result = self.circuit.assess_deadline("2026-12-25T02:00:00+00:00")
        self.assertEqual(result["status"], "NOT_DUE")
        self.assertEqual(result["seconds_until_deadline"], 3600)

    def test_deadline_due_and_overdue(self):
        self.assertEqual(
            self.circuit.assess_deadline("2026-12-25T01:00:00+00:00")["status"],
            "DUE",
        )
        self.assertEqual(
            self.circuit.assess_deadline("2026-12-25T00:00:00+00:00")["status"],
            "OVERDUE",
        )

    def test_naive_deadline_is_rejected(self):
        with self.assertRaises(ValueError):
            self.circuit.assess_deadline("2026-12-25T08:00:00")

    def test_deadline_rejects_snapshot_from_another_clock_domain(self):
        snapshot = self.circuit.read_time().to_dict()
        snapshot["clock_domain_id"] = "other-process"
        with self.assertRaises(ValueError):
            self.circuit.assess_deadline(
                "2026-12-25T02:00:00+00:00", snapshot=snapshot
            )

    def test_deadline_does_not_schedule_notifications(self):
        result = self.circuit.assess_deadline("2026-12-25T02:00:00+00:00")
        self.assertFalse(result["notification_scheduled"])
        self.assertFalse(result["external_action_executed"])


if __name__ == "__main__":
    unittest.main()
