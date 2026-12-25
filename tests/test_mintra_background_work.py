"""Tests for MINTRA's bounded host-scheduled background work circuit."""
import unittest
from datetime import datetime, timezone

from src.mintra_agent import MINTRAAgent
from src.mintra_background_work import MintraBackgroundWorkCircuit
from src.mintra_circuit_hub import MintraCircuitHub


class FakeProvider:
    def generate(self, *, system_prompt, user_message, evidence):
        return "review"


class MintraBackgroundWorkTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent(FakeProvider())
        self.calls = []
        self.handlers = {
            "local-summary": lambda payload: (
                self.calls.append(payload) or {"summary": payload["text"]}
            )
        }
        self.circuit = MintraBackgroundWorkCircuit(
            self.agent, handlers=self.handlers, enabled=True, max_batch=2
        )
        self.now = datetime(2026, 12, 25, 2, 0, tzinfo=timezone.utc)

    def test_task_waits_until_due_and_runs_once(self):
        self.circuit.schedule(
            task_id="task-1", run_at="2026-12-25T02:01:00Z",
            handler_key="local-summary", payload={"text": "hello"}
        )
        early = self.circuit.run_once(now=self.now)
        self.assertEqual(early["processed"], 0)
        due = self.circuit.run_once(
            now=datetime(2026, 12, 25, 2, 1, tzinfo=timezone.utc)
        )
        self.assertEqual(due["outcomes"][0]["status"], "SUCCEEDED")
        self.assertEqual(self.calls, [{"text": "hello"}])
        again = self.circuit.run_once(
            now=datetime(2026, 12, 25, 2, 2, tzinfo=timezone.utc)
        )
        self.assertEqual(again["processed"], 0)
        self.assertEqual(len(self.calls), 1)

    def test_disabled_circuit_does_not_execute(self):
        circuit = MintraBackgroundWorkCircuit(
            self.agent, handlers=self.handlers, enabled=False
        )
        circuit.schedule(
            task_id="task-disabled", run_at=self.now,
            handler_key="local-summary", payload={"text": "no"}
        )
        result = circuit.run_once(now=self.now)
        self.assertEqual(result["status"], "DISABLED")
        self.assertEqual(self.calls, [])

    def test_unknown_handler_and_invalid_payload_are_rejected(self):
        with self.assertRaises(ValueError):
            self.circuit.schedule(
                task_id="bad", run_at=self.now,
                handler_key="not-registered", payload={}
            )
        with self.assertRaises(ValueError):
            self.circuit.schedule(
                task_id="bad-json", run_at=self.now,
                handler_key="local-summary", payload={"not_json": object()}
            )

    def test_duplicate_task_is_idempotent_but_conflicts_are_rejected(self):
        args = dict(task_id="same", run_at=self.now,
                    handler_key="local-summary", payload={"text": "x"})
        first = self.circuit.schedule(**args)
        second = self.circuit.schedule(**args)
        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        with self.assertRaises(ValueError):
            self.circuit.schedule(**{**args, "payload": {"text": "different"}})

    def test_batch_is_bounded_and_failures_are_not_retried(self):
        def fail(_payload):
            raise RuntimeError("controlled failure")
        circuit = MintraBackgroundWorkCircuit(
            self.agent, handlers={"fail": fail}, enabled=True, max_batch=1
        )
        for number in (1, 2):
            circuit.schedule(
                task_id=f"task-{number}", run_at=self.now,
                handler_key="fail", payload={}
            )
        first = circuit.run_once(now=self.now)
        self.assertEqual(first["processed"], 1)
        self.assertEqual(first["outcomes"][0]["status"], "FAILED")
        second = circuit.run_once(now=self.now)
        self.assertEqual(second["processed"], 1)
        self.assertEqual(second["outcomes"][0]["status"], "FAILED")
        third = circuit.run_once(now=self.now)
        self.assertEqual(third["processed"], 0)

    def test_invalid_time_and_limits_are_rejected(self):
        with self.assertRaises(ValueError):
            self.circuit.schedule(
                task_id="naive", run_at="2026-12-25T02:00:00",
                handler_key="local-summary", payload={}
            )
        with self.assertRaises(ValueError):
            self.circuit.run_once(now=self.now, max_tasks=3)

    def test_hub_connects_same_agent_and_routes_queue(self):
        hub = MintraCircuitHub(self.agent, background_work=self.circuit)
        report = hub.inspect()
        self.assertIn("BACKGROUND_WORK", report.connected_circuits)
        self.assertTrue(report.background_work_circuit_connected)
        hub.schedule_background_work(
            task_id="hub-task", run_at=self.now,
            handler_key="local-summary", payload={"text": "hub"}
        )
        result = hub.run_background_work_once(now=self.now)
        self.assertEqual(result["processed"], 1)
        self.assertEqual(self.calls[-1], {"text": "hub"})

    def test_hub_rejects_background_circuit_with_different_agent(self):
        other = MINTRAAgent(FakeProvider())
        circuit = MintraBackgroundWorkCircuit(other, handlers=self.handlers)
        with self.assertRaises(ValueError):
            MintraCircuitHub(self.agent, background_work=circuit)

    def test_inspection_discloses_non_durable_cooperative_execution(self):
        report = self.circuit.inspect()
        self.assertEqual(report["execution_mode"], "HOST_SCHEDULED_COOPERATIVE_RUN_ONCE")
        self.assertFalse(report["background_thread_created"])
        self.assertFalse(report["persistent_storage"])
        self.assertFalse(report["external_actions_enabled"])


if __name__ == "__main__":
    unittest.main()
