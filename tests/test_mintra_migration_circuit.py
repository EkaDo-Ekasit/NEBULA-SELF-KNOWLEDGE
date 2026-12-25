"""Tests for MINTRA's append-only migration circuit."""
import unittest

from src.mintra_agent import MINTRAAgent
from src.mintra_migration_circuit import MintraMigrationCircuit
from src.mintra_circuit_hub import MintraCircuitHub


class FakeProvider:
    def generate(self, *, system_prompt, user_message, evidence):
        return "review"


class AppendOnlySink:
    def __init__(self):
        self.rows = []
        self.calls = 0

    def append_records(self, *, records, migration_id, plan_id):
        self.calls += 1
        self.rows.extend(dict(row) for row in records)
        return {"accepted": len(records)}


class MintraMigrationCircuitTests(unittest.TestCase):
    def setUp(self):
        self.agent = MINTRAAgent(FakeProvider())
        self.circuit = MintraMigrationCircuit(self.agent)
        self.sink = AppendOnlySink()
        self.circuit.register(
            migration_id="customer-v1-to-v2", source_schema="customer/1",
            target_schema="customer/2",
            transform=lambda row: {"id": row["id"], "full_name": row["name"]},
            validate=lambda row: set(row) == {"id", "full_name"}
                and isinstance(row["id"], int) and isinstance(row["full_name"], str),
        )
        self.source = [{"id": 1, "name": "Ada"}, {"id": 2, "name": "Lin"}]

    def test_plan_is_dry_run_and_preserves_source(self):
        before = [dict(row) for row in self.source]
        plan = self.circuit.plan(
            migration_id="customer-v1-to-v2", source_schema="customer/1",
            source_records=self.source,
        )
        self.assertEqual(plan["status"], "DRY_RUN_READY")
        self.assertFalse(plan["source_modified"])
        self.assertFalse(plan["destination_written"])
        self.assertEqual(self.source, before)
        self.assertEqual(len(plan["transformed_records"]), 2)
        self.assertEqual(len(plan["source_sha256"]), 64)
        self.assertEqual(len(plan["target_sha256"]), 64)

    def test_execution_requires_explicit_approval(self):
        plan = self.circuit.plan(
            migration_id="customer-v1-to-v2", source_schema="customer/1",
            source_records=self.source,
        )
        with self.assertRaises(PermissionError):
            self.circuit.execute(plan_id=plan["plan_id"], sink=self.sink)
        self.assertEqual(self.sink.rows, [])

    def test_approved_execution_appends_and_is_idempotent(self):
        plan = self.circuit.plan(
            migration_id="customer-v1-to-v2", source_schema="customer/1",
            source_records=self.source,
        )
        result = self.circuit.execute(
            plan_id=plan["plan_id"], sink=self.sink, user_approved=True
        )
        self.assertEqual(result["status"], "APPENDED")
        self.assertEqual(len(self.sink.rows), 2)
        again = self.circuit.execute(
            plan_id=plan["plan_id"], sink=self.sink, user_approved=True
        )
        self.assertEqual(again["status"], "ALREADY_APPLIED")
        self.assertEqual(self.sink.calls, 1)

    def test_schema_mismatch_and_invalid_target_are_rejected(self):
        with self.assertRaises(ValueError):
            self.circuit.plan(
                migration_id="customer-v1-to-v2", source_schema="customer/old",
                source_records=self.source,
            )
        bad = MintraMigrationCircuit(self.agent)
        bad.register(
            migration_id="bad", source_schema="a", target_schema="b",
            transform=lambda row: {"broken": object()}, validate=lambda row: True,
        )
        with self.assertRaises(ValueError):
            bad.plan(migration_id="bad", source_schema="a", source_records=[{"x": 1}])

    def test_limits_and_invalid_source_are_rejected(self):
        with self.assertRaises(ValueError):
            self.circuit.plan(
                migration_id="customer-v1-to-v2", source_schema="customer/1",
                source_records=[{"id": 1, "name": "x"}] * 10_001,
            )
        with self.assertRaises(TypeError):
            self.circuit.plan(
                migration_id="customer-v1-to-v2", source_schema="customer/1",
                source_records=["not-an-object"],
            )

    def test_sink_must_expose_append_only_contract(self):
        plan = self.circuit.plan(
            migration_id="customer-v1-to-v2", source_schema="customer/1",
            source_records=self.source,
        )
        with self.assertRaises(TypeError):
            self.circuit.execute(
                plan_id=plan["plan_id"], sink=object(), user_approved=True
            )

    def test_hub_routes_migration_and_checks_shared_agent(self):
        hub = MintraCircuitHub(self.agent, migration=self.circuit)
        self.assertIn("MIGRATION", hub.inspect().connected_circuits)
        self.assertEqual(hub.inspect_migration()["registered_migrations"],
                         ["customer-v1-to-v2"])
        plan = hub.plan_migration(
            migration_id="customer-v1-to-v2", source_schema="customer/1",
            source_records=self.source,
        )
        result = hub.execute_migration(
            plan_id=plan["plan_id"], sink=self.sink, user_approved=True
        )
        self.assertEqual(result["records_appended"], 2)

    def test_hub_rejects_migration_circuit_with_other_agent(self):
        other = MINTRAAgent(FakeProvider())
        with self.assertRaises(ValueError):
            MintraCircuitHub(self.agent, migration=MintraMigrationCircuit(other))


if __name__ == "__main__":
    unittest.main()
