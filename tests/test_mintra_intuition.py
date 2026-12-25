import unittest

from src.mintra_intuition import analyze_intuition_signals
from src.mintra_agent import MINTRAAgent


class MintraIntuitionCircuitTests(unittest.TestCase):
    def test_empty_input_is_not_interpreted_as_safe(self):
        result = analyze_intuition_signals([])
        self.assertEqual(result["decision"], "INSUFFICIENT_SIGNAL")
        self.assertFalse(result["autonomous_decision_authorized"])
        self.assertFalse(result["persistent_memory_written"])

    def test_verified_critical_signal_holds_and_escalates(self):
        result = MINTRAAgent.analyze_intuition_signals([{
            "signal_id": "signal-critical-1",
            "category": "ANOMALY",
            "severity": "CRITICAL",
            "evidence_status": "SOURCE_VERIFIED",
            "summary": "A verified critical anomaly requires review.",
            "evidence_ids": ["evidence-1"],
        }])
        self.assertEqual(result["decision"], "HOLD_AND_ESCALATE")
        self.assertTrue(result["owner_review_required"])
        self.assertFalse(result["execution_enabled"])

    def test_unverified_critical_signal_requires_review_but_not_verified_escalation(self):
        result = analyze_intuition_signals([{
            "signal_id": "signal-critical-2",
            "category": "ANOMALY",
            "severity": "CRITICAL",
            "evidence_status": "SOURCE_UNVERIFIED",
            "summary": "Unverified critical signal.",
            "evidence_ids": [],
        }])
        self.assertEqual(result["decision"], "REVIEW_REQUIRED")
        self.assertFalse(result["source_verification_performed"])

    def test_verified_conflict_holds(self):
        result = analyze_intuition_signals([{
            "signal_id": "conflict-1",
            "category": "CONFLICT",
            "severity": "MEDIUM",
            "evidence_status": "SOURCE_VERIFIED",
            "summary": "Two source-backed observations conflict.",
            "evidence_ids": ["e1", "e2"],
        }])
        self.assertEqual(result["decision"], "HOLD_AND_ESCALATE")

    def test_weights_are_explicit_and_not_probability(self):
        observations = [{
            "signal_id": "low-1",
            "category": "CHANGE",
            "severity": "LOW",
            "evidence_status": "SOURCE_VERIFIED",
            "summary": "A low severity change.",
            "evidence_ids": ["e1"],
        }, {
            "signal_id": "low-2",
            "category": "CHANGE",
            "severity": "LOW",
            "evidence_status": "SOURCE_UNVERIFIED",
            "summary": "An unverified low severity change.",
            "evidence_ids": ["e2"],
        }]
        result = analyze_intuition_signals(observations)
        self.assertEqual(result["triage_points"], 1.25)
        self.assertEqual(result["interpretation"],
                         "DETERMINISTIC_EARLY_WARNING_NOT_PROBABILITY_NOT_TRUTH")

    def test_duplicate_ids_and_invalid_categories_are_rejected(self):
        item = {
            "signal_id": "same", "category": "CHANGE", "severity": "LOW",
            "evidence_status": "SOURCE_VERIFIED", "summary": "Signal",
            "evidence_ids": [],
        }
        with self.assertRaises(ValueError):
            analyze_intuition_signals([item, item])
        invalid = dict(item, signal_id="bad", category="MAGIC")
        with self.assertRaises(ValueError):
            analyze_intuition_signals([invalid])

    def test_result_is_deterministic_and_does_not_execute(self):
        item = {
            "signal_id": "stable", "category": "DEPENDENCY", "severity": "MEDIUM",
            "evidence_status": "STATIC_ANALYSIS_ONLY", "summary": "Static dependency change.",
            "evidence_ids": ["registry-1"],
        }
        first = analyze_intuition_signals([item])
        second = analyze_intuition_signals([item])
        self.assertEqual(first["assessment_id"], second["assessment_id"])
        self.assertFalse(first["external_actions_executed"])
        self.assertFalse(first["execution_enabled"])


if __name__ == "__main__":
    unittest.main()


class MintraRepositoryReviewIntuitionIntegrationTests(unittest.TestCase):
    def workflow(self):
        return {
            "schema": "nebula.mintra_repository_review/1",
            "workflow_id": "workflow-fixture-1",
            "intelligence_report": {
                "schema": "nebula.mintra_intelligence_report/1",
                "findings": [
                    {
                        "finding": "UNRESOLVED_STATIC_IMPORTS",
                        "count": 2,
                        "evidence_status": "STATIC_ANALYSIS_ONLY",
                        "meaning": "Static imports remain unresolved in the supplied registry.",
                    },
                    {
                        "finding": "DECLARED_REPOSITORY_RELATIONSHIPS",
                        "count": 1,
                        "evidence_status": "DECLARED_EVIDENCE_REFERENCE_ONLY",
                        "meaning": "A repository relationship is declared but not independently verified.",
                    },
                ],
            },
            "review_plan": {
                "schema": "nebula.mintra_review_plan/1",
                "plan_id": "plan-fixture-1",
                "tasks": [
                    {
                        "task_id": "task-fixture-1",
                        "finding": "UNRESOLVED_STATIC_IMPORTS",
                        "task_type": "REVIEW_UNRESOLVED_IMPORTS",
                        "priority": "HIGH",
                    },
                    {
                        "task_id": "task-fixture-2",
                        "finding": "DECLARED_REPOSITORY_RELATIONSHIPS",
                        "task_type": "VERIFY_RELATIONSHIP_EVIDENCE",
                        "priority": "HIGH",
                    },
                ],
            },
        }

    def test_repository_review_findings_flow_into_intuition(self):
        result = MINTRAAgent.analyze_repository_review_intuition(self.workflow())
        self.assertEqual(result["signal_count"], 2)
        self.assertEqual(result["source_workflow_id"], "workflow-fixture-1")
        self.assertEqual(result["schema"], "nebula.mintra_intuition_assessment/1")
        self.assertEqual(result["integration_schema"], "nebula.mintra_repository_review_intuition/1")
        self.assertEqual(result["decision"], "MONITOR")
        self.assertFalse(result["review_task_references_are_evidence"])
        self.assertTrue(all(row["evidence_ids"] == [] for row in result["signals"]))
        self.assertFalse(result["execution_enabled"])
        self.assertFalse(result["persistent_memory_written"])

    def test_integration_is_deterministic(self):
        workflow = self.workflow()
        first = MINTRAAgent.analyze_repository_review_intuition(workflow)
        second = MINTRAAgent.analyze_repository_review_intuition(workflow)
        self.assertEqual(first["assessment_id"], second["assessment_id"])

    def test_invalid_workflow_schema_fails_closed(self):
        with self.assertRaises(ValueError):
            MINTRAAgent.analyze_repository_review_intuition({"schema": "unknown"})

    def test_unknown_findings_are_preserved_as_unverified_anomalies(self):
        workflow = self.workflow()
        workflow["intelligence_report"]["findings"] = [{
            "finding": "NEW_UNCLASSIFIED_FINDING",
            "count": 1,
            "evidence_status": "SOURCE_UNVERIFIED",
        }]
        result = MINTRAAgent.analyze_repository_review_intuition(workflow)
        self.assertEqual(result["signals"][0]["category"], "ANOMALY")
        self.assertEqual(result["signals"][0]["evidence_status"], "SOURCE_UNVERIFIED")


