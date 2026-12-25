import unittest

from src.mintra_agent import (
    EVIDENCE_STATUSES,
    MINTRAAgent,
    MINTRA_IDENTITY,
    EvidenceItem,
    MintraRequest,
    MintraProviderOutput,
    identity_manifest,
)


class FakeProvider:
    def __init__(self, answer="Test response"):
        self.answer = answer
        self.calls = []

    def generate(self, *, system_prompt, user_message, evidence):
        self.calls.append({
            "system_prompt": system_prompt,
            "user_message": user_message,
            "evidence": evidence,
        })
        return self.answer



class FakeActionAdapter:
    def __init__(self, adapter_id="github", result=None, inspection=None, error=None):
        self.adapter_id = adapter_id
        self.result = result or {"status": "success", "remote_id": "fixture-001"}
        self.inspection = inspection or {
            "adapter_id": adapter_id,
            "connected": True,
            "permission_verified": True,
            "supported_action_types": ["READ", "REVERSIBLE_WRITE"],
        }
        self.error = error
        self.calls = []

    def inspect(self):
        return dict(self.inspection)

    def execute(self, *, action_request):
        self.calls.append(dict(action_request))
        if self.error:
            raise self.error
        return dict(self.result)


class MintraAgentTests(unittest.TestCase):
    def test_identity_declares_equal_gp_partnership(self):
        self.assertEqual(MINTRA_IDENTITY["name"], "MINTRA")
        self.assertIn("Equal", MINTRA_IDENTITY["relationship"])
        self.assertEqual(identity_manifest()["operating_mode"], "PUBLIC_READ_ONLY")

    def test_no_provider_means_no_fabricated_answer(self):
        result = MINTRAAgent().process(MintraRequest("Analyze this"))
        self.assertEqual(result.status, "MODEL_NOT_CONFIGURED")
        self.assertIsNone(result.answer)
        self.assertEqual(result.execution_status, "NO_EXTERNAL_ACTION_EXECUTED")

    def test_evidence_is_preserved_with_status(self):
        evidence = EvidenceItem(
            evidence_id="source-001",
            status="SOURCE_VERIFIED",
            summary="Observed local source bytes",
        )
        result = MINTRAAgent().process(MintraRequest("Review", (evidence,)))
        self.assertEqual(result.evidence_summary[0]["evidence_id"], "source-001")
        self.assertEqual(result.evidence_summary[0]["status"], "SOURCE_VERIFIED")

    def test_rejects_unknown_evidence_status(self):
        with self.assertRaises(ValueError):
            EvidenceItem("e-1", "INVENTED_STATUS", "Not allowed")

    def test_provider_is_explicitly_injected(self):
        provider = FakeProvider("Evidence-aware result")
        result = MINTRAAgent(provider).process(MintraRequest("Analyze"))
        self.assertEqual(result.answer, "Evidence-aware result")
        self.assertEqual(result.status, "MODEL_OUTPUT_REQUIRES_EVIDENCE_REVIEW")
        self.assertEqual(len(provider.calls), 1)
        self.assertIn("MINTRA", provider.calls[0]["system_prompt"])

    def test_structured_provider_output_checks_evidence_reference_ids(self):
        evidence = EvidenceItem("source-001", "SOURCE_VERIFIED", "Observed source bytes")
        provider = FakeProvider(MintraProviderOutput(
            text="A claim with a supplied reference.",
            provider_id="test-provider",
            model_id="test-model",
            cited_evidence_ids=("source-001",),
            request_id="request-001",
        ))
        result = MINTRAAgent(provider).process(MintraRequest("Analyze", (evidence,)))
        self.assertEqual(result.provider_metadata["provider_id"], "test-provider")
        self.assertEqual(result.evidence_review["citation_reference_status"], "REFERENCES_MATCH_INPUT")
        self.assertEqual(result.evidence_review["matched_evidence_ids"], ["source-001"])
        self.assertEqual(result.evidence_review["source_verification"], "NOT_PERFORMED")

    def test_structured_provider_output_flags_unknown_evidence_ids(self):
        provider = FakeProvider(MintraProviderOutput(
            text="An unsupported reference was returned.",
            provider_id="test-provider",
            model_id="test-model",
            cited_evidence_ids=("missing-source",),
        ))
        result = MINTRAAgent(provider).process(MintraRequest("Analyze"))
        self.assertEqual(result.evidence_review["citation_reference_status"], "UNKNOWN_REFERENCES_PRESENT")
        self.assertEqual(result.evidence_review["unknown_evidence_ids"], ["missing-source"])

    def test_plain_text_provider_output_is_explicitly_unreferenced(self):
        result = MINTRAAgent(FakeProvider("Plain answer")).process(MintraRequest("Analyze"))
        self.assertEqual(result.evidence_review["citation_reference_status"], "NOT_PROVIDED_BY_PROVIDER")
        self.assertIsNone(result.provider_metadata)

    def test_structured_provider_output_rejects_duplicate_reference_ids(self):
        with self.assertRaises(ValueError):
            MintraProviderOutput(
                text="Answer", provider_id="provider", model_id="model",
                cited_evidence_ids=("source-1", "source-1"),
            )

    def test_requested_action_is_never_executed(self):
        provider = FakeProvider()
        result = MINTRAAgent(provider).process(
            MintraRequest("Create a deployment", requested_action="DEPLOY")
        )
        self.assertEqual(
            result.execution_status,
            "ACTION_NOT_EXECUTED_OWNER_APPROVAL_REQUIRED",
        )

    def test_evidence_consensus_detects_conflicting_directions_without_deciding_truth(self):
        evidence = [
            EvidenceItem("source-a", "SOURCE_VERIFIED", "Source A"),
            EvidenceItem("source-b", "SOURCE_UNVERIFIED", "Source B"),
        ]
        observations = [
            {"observation_id": "obs-a", "claim_id": "claim-1",
             "proposition": "The service is active.", "position": "SUPPORTS",
             "evidence_ids": ["source-a"]},
            {"observation_id": "obs-b", "claim_id": "claim-1",
             "proposition": "The service is active.", "position": "CONTRADICTS",
             "evidence_ids": ["source-b"]},
        ]
        result = MINTRAAgent().build_evidence_consensus(observations, evidence)
        claim = result["claims"][0]
        self.assertEqual(claim["consensus_status"], "CONFLICTING_EVIDENCE_DIRECTIONS")
        self.assertFalse(claim["truth_determined"])
        self.assertEqual(claim["supporting_evidence_ids"], ["source-a"])
        self.assertEqual(claim["contradicting_evidence_ids"], ["source-b"])
        self.assertFalse(result["execution_enabled"])

    def test_evidence_consensus_is_deterministic_for_reordered_inputs(self):
        evidence = [
            EvidenceItem("source-a", "SOURCE_VERIFIED", "A"),
            EvidenceItem("source-b", "SOURCE_UNVERIFIED", "B"),
        ]
        observations = [
            {"observation_id": "obs-a", "claim_id": "claim-1",
             "proposition": "A proposition.", "position": "SUPPORTS",
             "evidence_ids": ["source-a"]},
            {"observation_id": "obs-b", "claim_id": "claim-1",
             "proposition": "A proposition.", "position": "MENTIONS",
             "evidence_ids": ["source-b"]},
        ]
        first = MINTRAAgent().build_evidence_consensus(observations, evidence)
        second = MINTRAAgent().build_evidence_consensus(
            list(reversed(observations)), list(reversed(evidence))
        )
        self.assertEqual(first["consensus_id"], second["consensus_id"])

    def test_evidence_consensus_flags_unknown_references_and_does_not_count_them(self):
        observations = [{
            "observation_id": "obs-a", "claim_id": "claim-1",
            "proposition": "A proposition.", "position": "SUPPORTS",
            "evidence_ids": ["missing-source"],
        }]
        result = MINTRAAgent().build_evidence_consensus(observations, [])
        claim = result["claims"][0]
        self.assertEqual(claim["consensus_status"], "NO_DIRECTIONAL_EVIDENCE")
        self.assertEqual(claim["unknown_evidence_ids"], ["missing-source"])
        self.assertEqual(claim["supporting_evidence_ids"], [])

    def test_evidence_consensus_preserves_neutral_and_unmatched_observations(self):
        evidence = [EvidenceItem("source-a", "SIMULATION_ASSUMPTION", "Assumption")]
        observations = [
            {"observation_id": "obs-a", "claim_id": "claim-1",
             "proposition": "A proposition.", "position": "MENTIONS",
             "evidence_ids": ["source-a"]},
            {"observation_id": "obs-b", "claim_id": "claim-1",
             "proposition": "A proposition.", "position": "SUPPORTS",
             "evidence_ids": []},
        ]
        claim = MINTRAAgent().build_evidence_consensus(observations, evidence)["claims"][0]
        self.assertEqual(claim["neutral_evidence_ids"], ["source-a"])
        self.assertEqual(claim["unmatched_observation_ids"], ["obs-b"])
        self.assertEqual(claim["consensus_status"], "NO_DIRECTIONAL_EVIDENCE")

    def test_evidence_consensus_rejects_claim_id_reused_for_different_propositions(self):
        observations = [
            {"observation_id": "obs-a", "claim_id": "claim-1",
             "proposition": "First proposition.", "position": "SUPPORTS",
             "evidence_ids": ["e-1"]},
            {"observation_id": "obs-b", "claim_id": "claim-1",
             "proposition": "Different proposition.", "position": "CONTRADICTS",
             "evidence_ids": ["e-2"]},
        ]
        with self.assertRaises(ValueError):
            MINTRAAgent().build_evidence_consensus(observations, [])

    def test_evidence_consensus_rejects_duplicate_observation_and_evidence_ids(self):
        observation = {"observation_id": "obs-a", "claim_id": "claim-1",
                       "proposition": "A proposition.", "position": "SUPPORTS",
                       "evidence_ids": ["e-1", "e-1"]}
        with self.assertRaises(ValueError):
            MINTRAAgent().build_evidence_consensus([observation], [])
        with self.assertRaises(ValueError):
            MINTRAAgent().build_evidence_consensus(
                [dict(observation, evidence_ids=["e-1"]),
                 dict(observation, evidence_ids=["e-2"])], []
            )

    def test_evidence_consensus_rejects_duplicate_evidence_catalog_ids(self):
        evidence = [
            EvidenceItem("e-1", "SOURCE_VERIFIED", "A"),
            EvidenceItem("e-1", "SOURCE_UNVERIFIED", "B"),
        ]
        with self.assertRaises(ValueError):
            MINTRAAgent().build_evidence_consensus([], evidence)

    def test_evidence_coverage_reports_unused_unknown_and_unlinked_sources(self):
        evidence = [
            EvidenceItem("source-a", "SOURCE_VERIFIED", "A", "https://example.org/a"),
            EvidenceItem("source-b", "SOURCE_UNVERIFIED", "B"),
            EvidenceItem("source-unused", "NOT_AVAILABLE", "Unused"),
        ]
        observations = [
            {"observation_id": "obs-a", "claim_id": "claim-1",
             "proposition": "First claim.", "position": "SUPPORTS",
             "evidence_ids": ["source-a", "unknown-ref"]},
            {"observation_id": "obs-b", "claim_id": "claim-2",
             "proposition": "Second claim.", "position": "MENTIONS",
             "evidence_ids": ["source-a", "source-b"]},
        ]
        result = MINTRAAgent().build_evidence_consensus(observations, evidence)
        coverage = result["evidence_coverage"]
        self.assertEqual(coverage["catalog_evidence_count"], 3)
        self.assertEqual(coverage["referenced_evidence_count"], 2)
        self.assertEqual(coverage["unused_evidence_ids"], ["source-unused"])
        self.assertEqual(coverage["unknown_reference_ids"], ["unknown-ref"])
        self.assertEqual(coverage["evidence_without_source_uri_ids"], ["source-b", "source-unused"])
        self.assertEqual(
            coverage["evidence_reused_across_claims"],
            [{"evidence_id": "source-a", "claim_ids": ["claim-1", "claim-2"]}],
        )
        self.assertEqual(
            coverage["evidence_usage"][0]["observed_positions"],
            ["MENTIONS", "SUPPORTS"],
        )
        self.assertFalse(result["execution_enabled"])

    def test_evidence_coverage_is_deterministic_for_reordered_inputs(self):
        evidence = [
            EvidenceItem("source-a", "SOURCE_VERIFIED", "A"),
            EvidenceItem("source-b", "SOURCE_UNVERIFIED", "B"),
        ]
        observations = [
            {"observation_id": "obs-a", "claim_id": "claim-1",
             "proposition": "A claim.", "position": "SUPPORTS",
             "evidence_ids": ["source-a"]},
            {"observation_id": "obs-b", "claim_id": "claim-2",
             "proposition": "Another claim.", "position": "MENTIONS",
             "evidence_ids": ["source-a"]},
        ]
        first = MINTRAAgent().build_evidence_consensus(observations, evidence)
        second = MINTRAAgent().build_evidence_consensus(
            list(reversed(observations)), list(reversed(evidence))
        )
        self.assertEqual(first["evidence_coverage"], second["evidence_coverage"])
        self.assertEqual(first["consensus_id"], second["consensus_id"])

    def test_evidence_review_trail_appends_hash_chained_entries(self):
        first = {
            "review_id": "review-001", "evidence_id": "source-001",
            "reviewer_id": "reviewer-a", "reviewed_at": "2026-12-25T10:00:00+07:00",
            "review_status": "REFERENCE_CHECKED", "review_note": "Reference ID exists.",
        }
        second = {
            "review_id": "review-002", "evidence_id": "source-001",
            "reviewer_id": "reviewer-b", "reviewed_at": "2026-12-25T11:00:00+07:00",
            "review_status": "SOURCE_CHECK_REQUIRED", "review_note": "Source support not assessed.",
        }
        result = MINTRAAgent.append_evidence_review_trail([], [first, second])
        self.assertEqual(result["appended_count"], 2)
        self.assertTrue(result["verification"]["valid"])
        self.assertEqual(result["entries"][0]["previous_entry_hash"], "GENESIS")
        self.assertEqual(
            result["entries"][1]["previous_entry_hash"],
            result["entries"][0]["entry_hash"],
        )
        self.assertFalse(result["external_actions_executed"])
        self.assertEqual(result["persistence"], "NOT_PERFORMED_IN_MEMORY_RESULT_ONLY")

    def test_evidence_review_trail_preserves_existing_entries(self):
        initial = MINTRAAgent.append_evidence_review_trail([], [{
            "review_id": "review-001", "evidence_id": "source-001",
            "reviewer_id": "reviewer-a", "reviewed_at": "2026-12-25T10:00:00Z",
            "review_status": "NOT_ASSESSED", "review_note": "Initial note.",
        }])
        prior = [dict(item) for item in initial["entries"]]
        extended = MINTRAAgent.append_evidence_review_trail(prior, [{
            "review_id": "review-002", "evidence_id": "source-002",
            "reviewer_id": "reviewer-b", "reviewed_at": "2026-12-25T11:00:00Z",
            "review_status": "DISPUTED", "review_note": "Requires reconciliation.",
        }])
        self.assertEqual(prior, initial["entries"])
        self.assertEqual(extended["entries"][:1], prior)
        self.assertEqual(len(extended["entries"]), 2)

    def test_evidence_review_trail_detects_content_tampering(self):
        result = MINTRAAgent.append_evidence_review_trail([], [{
            "review_id": "review-001", "evidence_id": "source-001",
            "reviewer_id": "reviewer-a", "reviewed_at": "2026-12-25T10:00:00Z",
            "review_status": "REFERENCE_CHECKED", "review_note": "Original note.",
        }])
        altered = [dict(result["entries"][0])]
        altered[0]["review_note"] = "Altered note."
        verification = MINTRAAgent.verify_evidence_review_trail(altered)
        self.assertFalse(verification["valid"])
        self.assertEqual(verification["failure_reason"], "ENTRY_HASH_MISMATCH")

    def test_evidence_review_trail_detects_broken_chain_and_sequence(self):
        result = MINTRAAgent.append_evidence_review_trail([], [
            {"review_id": "review-001", "evidence_id": "source-001",
             "reviewer_id": "reviewer-a", "reviewed_at": "2026-12-25T10:00:00Z",
             "review_status": "REFERENCE_CHECKED", "review_note": "First."},
            {"review_id": "review-002", "evidence_id": "source-002",
             "reviewer_id": "reviewer-a", "reviewed_at": "2026-12-25T11:00:00Z",
             "review_status": "NOT_ASSESSED", "review_note": "Second."},
        ])
        altered = [dict(item) for item in result["entries"]]
        altered[1]["previous_entry_hash"] = "0" * 64
        altered[1]["entry_hash"] = MINTRAAgent._review_entry_hash(altered[1])
        verification = MINTRAAgent.verify_evidence_review_trail(altered)
        self.assertFalse(verification["valid"])
        self.assertEqual(verification["failure_reason"], "BROKEN_PREVIOUS_HASH_LINK")

    def test_evidence_review_trail_rejects_duplicate_ids_and_invalid_timestamp(self):
        review = {
            "review_id": "review-001", "evidence_id": "source-001",
            "reviewer_id": "reviewer-a", "reviewed_at": "2026-12-25T10:00:00Z",
            "review_status": "REFERENCE_CHECKED", "review_note": "Checked.",
        }
        with self.assertRaises(ValueError):
            MINTRAAgent.append_evidence_review_trail([], [review, review])
        with self.assertRaises(ValueError):
            MINTRAAgent.append_evidence_review_trail([], [
                dict(review, reviewed_at="2026-12-25T10:00:00")
            ])
        with self.assertRaises(ValueError):
            MINTRAAgent.append_evidence_review_trail([], [
                dict(review, review_status="MADE_UP_STATUS")
            ])

    def test_evidence_review_trail_rejects_invalid_existing_trail(self):
        with self.assertRaises(ValueError):
            MINTRAAgent.append_evidence_review_trail(
                [{"schema": "invalid"}], []
            )


    def test_claim_traceability_links_claim_observations_evidence_and_review(self):
        evidence = [
            EvidenceItem("source-a", "SOURCE_UNVERIFIED", "Source A", "https://example.org/a"),
            EvidenceItem("source-b", "NOT_AVAILABLE", "Source B"),
        ]
        observations = [
            {"observation_id": "obs-a", "claim_id": "claim-1",
             "proposition": "A proposition.", "position": "SUPPORTS",
             "evidence_ids": ["source-a"]},
            {"observation_id": "obs-b", "claim_id": "claim-1",
             "proposition": "A proposition.", "position": "CONTRADICTS",
             "evidence_ids": ["source-b"]},
        ]
        consensus = MINTRAAgent().build_evidence_consensus(observations, evidence)
        trail = MINTRAAgent.append_evidence_review_trail([], [{
            "review_id": "review-a", "evidence_id": "source-a",
            "reviewer_id": "reviewer-a", "reviewed_at": "2026-12-25T10:00:00Z",
            "review_status": "SOURCE_CHECK_REQUIRED", "review_note": "Check source.",
        }])
        trace = MINTRAAgent.build_claim_traceability(consensus, trail["entries"])
        claim = trace["claims"][0]
        self.assertEqual(claim["claim_id"], "claim-1")
        self.assertEqual(claim["trace_status"], "REFERENCE_PATH_WITHOUT_COMPLETE_REVIEW_RECORDS")
        source_a = next(item for item in claim["evidence_paths"] if item["evidence_id"] == "source-a")
        self.assertEqual(source_a["review_record_count"], 1)
        self.assertEqual(source_a["review_records"][0]["review_id"], "review-a")
        self.assertFalse(claim["truth_determined"])
        self.assertFalse(trace["external_actions_executed"])

    def test_claim_traceability_is_deterministic_and_flags_unknown_references(self):
        evidence = [EvidenceItem("source-a", "SOURCE_UNVERIFIED", "Source A")]
        observations = [
            {"observation_id": "obs-a", "claim_id": "claim-1",
             "proposition": "A proposition.", "position": "SUPPORTS",
             "evidence_ids": ["source-a", "missing-source"]},
        ]
        consensus = MINTRAAgent().build_evidence_consensus(observations, evidence)
        first = MINTRAAgent.build_claim_traceability(consensus)
        second = MINTRAAgent.build_claim_traceability(consensus)
        self.assertEqual(first["traceability_id"], second["traceability_id"])
        self.assertEqual(first["claims"][0]["trace_status"], "UNKNOWN_EVIDENCE_REFERENCES_PRESENT")
        self.assertEqual(first["claims"][0]["unknown_evidence_ids"], ["missing-source"])

    def test_claim_traceability_rejects_invalid_consensus_or_review_trail(self):
        with self.assertRaises(ValueError):
            MINTRAAgent.build_claim_traceability({"schema": "unknown"})
        consensus = MINTRAAgent().build_evidence_consensus([], [])
        with self.assertRaises(ValueError):
            MINTRAAgent.build_claim_traceability(consensus, [{"schema": "invalid"}])

    def test_empty_message_is_rejected(self):
        with self.assertRaises(ValueError):
            MintraRequest("   ")

    def test_repository_inspection_reconciles_existing_circuits(self):
        records = [
            {
                "path": "src/a.py", "sha256": "a" * 64, "language": "python",
                "evidence_status": "SOURCE_VERIFIED",
                "imports": [
                    {"kind": "STATIC_IMPORT_OBSERVED", "module": "src.b", "names": [], "level": 0, "line": 1},
                    {"kind": "STATIC_IMPORT_OBSERVED", "module": "external_pkg", "names": [], "level": 0, "line": 2},
                ],
                "declarations": [
                    {"kind": "FUNCTION_DECLARATION", "name": "run", "qualified_name": "run",
                     "line": 4, "end_line": 5, "is_async": False, "decorators": []}
                ],
            },
            {
                "path": "src/b.py", "sha256": "b" * 64, "language": "python",
                "evidence_status": "SOURCE_VERIFIED", "imports": [], "declarations": [],
            },
        ]
        allowlist = [
            {"full_name": "org/core", "access": "READ_ONLY", "allowlisted": True,
             "repository_role": "core",
             "relationships": [{"target": "org/docs", "relationship_type": "DOCUMENTS",
                                "status": "UNVERIFIED_CLAIM", "evidence_ids": ["ref-001"]}]},
            {"full_name": "org/docs", "access": "READ_ONLY", "allowlisted": True,
             "repository_role": "docs", "relationships": []},
        ]

        report = MINTRAAgent().inspect_repository(records, allowlist)
        self.assertEqual(report["status"], "INSPECTED_WITH_LIMITATIONS")
        self.assertEqual(report["dependency_summary"]["matched_edges"], 1)
        self.assertEqual(report["dependency_summary"]["unresolved_edges"], 1)
        self.assertEqual(report["capability_summary"]["function_count"], 1)
        self.assertFalse(report["capability_summary"]["callable_verified"])
        self.assertEqual(report["repository_summary"]["relationship_count"], 1)
        self.assertFalse(report["repository_summary"]["ownership_independently_verified"])
        self.assertFalse(report["external_actions_executed"])
        self.assertFalse(report["snapshots_written"])
        self.assertEqual(len(report["source_references"]), 2)

    def test_repository_inspection_rejects_non_object_records(self):
        with self.assertRaises(ValueError):
            MINTRAAgent().inspect_repository([{"path": "ok.py"}, "not-an-object"])

    def test_repository_inspection_empty_context_is_explicit(self):
        report = MINTRAAgent().inspect_repository([])
        self.assertEqual(report["status"], "NO_SOURCE_RECORDS")
        self.assertEqual(report["source_record_count"], 0)

    def test_review_plan_prioritizes_findings_without_executing(self):
        report = {
            "schema": "nebula.mintra_intelligence_report/1",
            "findings": [
                {"finding": "UNVALIDATED_STATIC_DECLARATIONS", "count": 2,
                 "evidence_status": "STATIC_ANALYSIS_ONLY"},
                {"finding": "UNRESOLVED_STATIC_IMPORTS", "count": 1,
                 "evidence_status": "STATIC_ANALYSIS_ONLY"},
                {"finding": "DECLARED_REPOSITORY_RELATIONSHIPS", "count": 1,
                 "evidence_status": "DECLARED_EVIDENCE_REFERENCE_ONLY"},
            ],
        }
        plan = MINTRAAgent().build_review_plan(report)
        self.assertEqual(plan["status"], "REVIEW_REQUIRED")
        self.assertEqual(plan["task_count"], 3)
        self.assertEqual(plan["tasks"][0]["priority"], "HIGH")
        self.assertTrue(all(task["owner_approval_required"] for task in plan["tasks"]))
        self.assertTrue(all(task["execution_status"] == "NOT_EXECUTED" for task in plan["tasks"]))
        self.assertFalse(plan["execution_enabled"])
        self.assertFalse(plan["external_actions_executed"])
        self.assertFalse(plan["snapshots_written"])

    def test_review_plan_is_deterministic(self):
        report = {
            "schema": "nebula.mintra_intelligence_report/1",
            "findings": [{"finding": "UNRESOLVED_STATIC_IMPORTS", "count": 3,
                          "evidence_status": "STATIC_ANALYSIS_ONLY"}],
        }
        first = MINTRAAgent().build_review_plan(report)
        second = MINTRAAgent().build_review_plan(report)
        self.assertEqual(first["plan_id"], second["plan_id"])
        self.assertEqual(first["tasks"], second["tasks"])

    def test_review_plan_empty_findings_is_explicit(self):
        plan = MINTRAAgent().build_review_plan({
            "schema": "nebula.mintra_intelligence_report/1",
            "findings": [],
        })
        self.assertEqual(plan["status"], "NO_REVIEW_TASKS")
        self.assertEqual(plan["task_count"], 0)

    def test_review_plan_preserves_unknown_findings_for_manual_review(self):
        plan = MINTRAAgent().build_review_plan({
            "schema": "nebula.mintra_intelligence_report/1",
            "findings": [{"finding": "NEW_FINDING_TYPE", "count": 1,
                          "evidence_status": "SOURCE_UNVERIFIED"}],
        })
        self.assertEqual(plan["tasks"][0]["task_type"], "REVIEW_UNCLASSIFIED_FINDING")
        self.assertEqual(plan["tasks"][0]["priority"], "HIGH")

    def test_review_plan_rejects_invalid_counts_and_schema(self):
        with self.assertRaises(ValueError):
            MINTRAAgent().build_review_plan({
                "schema": "nebula.mintra_intelligence_report/1",
                "findings": [{"finding": "UNRESOLVED_STATIC_IMPORTS", "count": True,
                              "evidence_status": "STATIC_ANALYSIS_ONLY"}],
            })
        with self.assertRaises(ValueError):
            MINTRAAgent().build_review_plan({"schema": "unknown", "findings": []})

    def test_evidence_status_registry_is_nonempty(self):
        self.assertIn("NOT_AVAILABLE", EVIDENCE_STATUSES)
        self.assertIn("SYNTHETIC_FIXTURE", EVIDENCE_STATUSES)


    def test_integrated_repository_review_composes_existing_circuits(self):
        records = [
            {
                "path": "src/a.py", "sha256": "a" * 64, "language": "python",
                "evidence_status": "SOURCE_VERIFIED",
                "imports": [
                    {"kind": "STATIC_IMPORT_OBSERVED", "module": "missing_pkg",
                     "names": [], "level": 0, "line": 1}
                ],
                "declarations": [],
            }
        ]
        first = MINTRAAgent().run_repository_review(records)
        second = MINTRAAgent().run_repository_review(records)
        self.assertEqual(first["schema"], "nebula.mintra_repository_review/1")
        self.assertEqual(first["status"], "REVIEW_REQUIRED")
        self.assertEqual(first["workflow_id"], second["workflow_id"])
        self.assertEqual(first["review_plan"]["task_count"], 1)
        self.assertEqual(first["intelligence_report"]["dependency_summary"]["unresolved_edges"], 1)
        self.assertFalse(first["execution_enabled"])
        self.assertFalse(first["external_actions_executed"])
        self.assertFalse(first["snapshots_written"])
        self.assertFalse(first["provider_invoked"])
        self.assertTrue(all(
            task["execution_status"] == "NOT_EXECUTED"
            for task in first["review_plan"]["tasks"]
        ))

    def test_integrated_repository_review_empty_input_is_explicit(self):
        result = MINTRAAgent().run_repository_review([])
        self.assertEqual(result["status"], "NO_REVIEW_TASKS")
        self.assertEqual(result["review_plan"]["task_count"], 0)
        self.assertEqual(result["intelligence_report"]["status"], "NO_SOURCE_RECORDS")

    def test_integrated_repository_review_rejects_invalid_input(self):
        with self.assertRaises(ValueError):
            MINTRAAgent().run_repository_review(["not-a-record"])



    def test_evidence_gap_analysis_reports_observed_gaps_without_truth_judgment(self):
        evidence = [
            EvidenceItem("source-a", "SOURCE_UNVERIFIED", "Source A", "https://example.org/a"),
            EvidenceItem("source-b", "NOT_AVAILABLE", "Source B"),
        ]
        observations = [
            {"observation_id": "obs-a", "claim_id": "claim-1",
             "proposition": "A proposition.", "position": "SUPPORTS",
             "evidence_ids": ["source-a", "missing-source"]},
        ]
        consensus = MINTRAAgent().build_evidence_consensus(observations, evidence)
        trace = MINTRAAgent.build_claim_traceability(consensus)
        gaps = MINTRAAgent.build_evidence_gap_analysis(
            trace, {"claim-1": ["source-a", "required-source"]}
        )
        claim = gaps["claims"][0]
        gap_types = {item["gap_type"] for item in claim["gaps"]}
        self.assertIn("UNKNOWN_EVIDENCE_REFERENCE", gap_types)
        self.assertIn("MISSING_REVIEW_RECORD", gap_types)
        self.assertIn("REQUIRED_EVIDENCE_REFERENCE_MISSING", gap_types)
        self.assertFalse(claim["truth_determined"])
        self.assertFalse(gaps["external_actions_executed"])
        self.assertEqual(gaps["requirements_mode"], "OPERATOR_SUPPLIED_REQUIREMENTS")

    def test_evidence_gap_analysis_reports_missing_uri_and_no_reference_path(self):
        evidence = [EvidenceItem("source-a", "SOURCE_UNVERIFIED", "Source A")]
        observations = [
            {"observation_id": "obs-a", "claim_id": "claim-1",
             "proposition": "A proposition.", "position": "SUPPORTS",
             "evidence_ids": ["source-a"]},
        ]
        consensus = MINTRAAgent().build_evidence_consensus(observations, evidence)
        trace = MINTRAAgent.build_claim_traceability(consensus)
        gaps = MINTRAAgent.build_evidence_gap_analysis(trace)
        self.assertIn("MISSING_SOURCE_URI", {item["gap_type"] for item in gaps["gap_records"]})

        empty_consensus = MINTRAAgent().build_evidence_consensus([], [])
        empty_trace = MINTRAAgent.build_claim_traceability(empty_consensus)
        # A claim with no observations is valid in a supplied traceability report.
        empty_trace["claims"] = [{
            "claim_id": "claim-empty", "proposition": "No observations supplied.",
            "evidence_paths": [], "unknown_evidence_ids": [],
        }]
        empty_gaps = MINTRAAgent.build_evidence_gap_analysis(empty_trace)
        self.assertEqual(empty_gaps["claims"][0]["gaps"][0]["gap_type"], "NO_EVIDENCE_REFERENCE_PATH")

    def test_evidence_gap_analysis_is_deterministic_and_validates_requirements(self):
        evidence = [EvidenceItem("source-a", "SOURCE_UNVERIFIED", "Source A", "https://example.org/a")]
        observations = [
            {"observation_id": "obs-a", "claim_id": "claim-1",
             "proposition": "A proposition.", "position": "SUPPORTS",
             "evidence_ids": ["source-a"]},
        ]
        consensus = MINTRAAgent().build_evidence_consensus(observations, evidence)
        trace = MINTRAAgent.build_claim_traceability(consensus)
        first = MINTRAAgent.build_evidence_gap_analysis(trace)
        second = MINTRAAgent.build_evidence_gap_analysis(trace)
        self.assertEqual(first["gap_analysis_id"], second["gap_analysis_id"])
        with self.assertRaises(ValueError):
            MINTRAAgent.build_evidence_gap_analysis(trace, {"claim-1": ["source-a", "source-a"]})
        with self.assertRaises(ValueError):
            MINTRAAgent.build_evidence_gap_analysis({"schema": "unknown", "claims": []})


    def test_autonomous_review_planner_maps_known_gaps_and_preserves_unknown(self):
        gaps = {
            "schema": "nebula.mintra_evidence_gap_analysis/1",
            "gap_analysis_id": "gap-id",
            "gap_records": [
                {"claim_id": "claim-1", "gap_type": "MISSING_SOURCE_URI",
                 "evidence_id": "source-a", "detail": "URI absent", "basis": "OBSERVED_TRACEABILITY"},
                {"claim_id": "claim-1", "gap_type": "MISSING_REVIEW_RECORD",
                 "evidence_id": "source-a", "detail": "No review", "basis": "OBSERVED_TRACEABILITY"},
                {"claim_id": "claim-2", "gap_type": "UNSEEN_GAP_KIND",
                 "evidence_id": None, "detail": "New gap", "basis": "SYNTHETIC_FIXTURE"},
            ],
        }
        plan = MINTRAAgent.build_autonomous_review_plan(gaps)
        self.assertEqual(plan["schema"], "nebula.mintra_autonomous_review_plan/1")
        self.assertEqual(plan["task_count"], 3)
        self.assertEqual(plan["tasks"][0]["priority"], "HIGH")
        self.assertEqual(plan["tasks"][0]["task_type"], "REVIEW_UNCLASSIFIED_EVIDENCE_GAP")
        self.assertIn("RECORD_SOURCE_URI", {item["task_type"] for item in plan["tasks"]})
        self.assertIn("REVIEW_UNASSESSED_EVIDENCE", {item["task_type"] for item in plan["tasks"]})
        self.assertTrue(all(item["execution_status"] == "NOT_EXECUTED" for item in plan["tasks"]))
        self.assertTrue(all(item["assignment_status"] == "UNASSIGNED" for item in plan["tasks"]))
        self.assertTrue(all(item["owner_approval_required"] for item in plan["tasks"]))
        self.assertFalse(plan["execution_enabled"])
        self.assertFalse(plan["external_actions_executed"])
        self.assertFalse(plan["snapshots_written"])
        self.assertFalse(plan["provider_invoked"])

    def test_autonomous_review_planner_consolidates_duplicates_deterministically(self):
        gap = {"claim_id": "claim-1", "gap_type": "MISSING_REVIEW_RECORD",
               "evidence_id": "source-a", "detail": "Review needed",
               "basis": "OBSERVED_TRACEABILITY"}
        report = {"schema": "nebula.mintra_evidence_gap_analysis/1",
                  "gap_analysis_id": "gap-id", "gap_records": [gap, gap]}
        first = MINTRAAgent.build_autonomous_review_plan(report)
        second = MINTRAAgent.build_autonomous_review_plan(report)
        self.assertEqual(first["plan_id"], second["plan_id"])
        self.assertEqual(first["tasks"], second["tasks"])
        self.assertEqual(first["task_count"], 1)
        self.assertEqual(first["tasks"][0]["occurrence_count"], 2)

    def test_autonomous_review_planner_maps_all_declared_gap_types(self):
        gap_types = [
            "NO_EVIDENCE_REFERENCE_PATH", "UNKNOWN_EVIDENCE_REFERENCE",
            "MISSING_SOURCE_URI", "MISSING_REVIEW_RECORD",
            "REQUIRED_EVIDENCE_REFERENCE_MISSING",
            "REQUIREMENT_REFERENCES_UNKNOWN_CLAIM",
        ]
        report = {
            "schema": "nebula.mintra_evidence_gap_analysis/1",
            "gap_records": [
                {"claim_id": "claim-1", "gap_type": gap_type,
                 "evidence_id": "source-x", "detail": None,
                 "basis": "OPERATOR_SUPPLIED_REQUIREMENT"}
                for gap_type in gap_types
            ],
        }
        plan = MINTRAAgent.build_autonomous_review_plan(report)
        self.assertEqual(plan["task_count"], len(gap_types))
        self.assertNotIn("REVIEW_UNCLASSIFIED_EVIDENCE_GAP",
                         {item["task_type"] for item in plan["tasks"]})

    def test_autonomous_review_planner_empty_and_invalid_inputs(self):
        empty = MINTRAAgent.build_autonomous_review_plan({
            "schema": "nebula.mintra_evidence_gap_analysis/1", "gap_records": []
        })
        self.assertEqual(empty["status"], "NO_REVIEW_TASKS")
        self.assertEqual(empty["task_count"], 0)
        with self.assertRaises(ValueError):
            MINTRAAgent.build_autonomous_review_plan({"schema": "unknown", "gap_records": []})
        with self.assertRaises(ValueError):
            MINTRAAgent.build_autonomous_review_plan({
                "schema": "nebula.mintra_evidence_gap_analysis/1",
                "gap_records": [{"gap_type": "", "claim_id": None, "evidence_id": None}]
            })


    def test_external_action_authority_allows_scoped_low_impact_action_without_executing(self):
        request = {
            "action_id": "action-001", "scope": "github",
            "action_type": "REVERSIBLE_WRITE", "impact": "MEDIUM",
            "reversible": True, "operation": "open_review_branch",
            "idempotency_key": "github-action-001",
        }
        policy = {
            "grant_id": "owner-grant-all-scopes", "grant_status": "ACTIVE",
            "owner_authorized": True, "authorized_scopes": ["*"],
            "allowed_action_types": ["*"],
        }
        adapter = {
            "adapter_id": "github-adapter", "connected": True,
            "permission_verified": True,
            "supported_action_types": ["REVERSIBLE_WRITE"],
        }
        result = MINTRAAgent.evaluate_external_action_authority(request, policy, adapter)
        self.assertEqual(result["decision"], "ALLOW_AUTONOMOUS_EXECUTION")
        self.assertFalse(result["execution_performed"])
        self.assertFalse(result["external_action_executed"])

    def test_external_action_authority_requires_exact_approval_for_financial_action(self):
        request = {
            "action_id": "action-fin-1", "scope": "finance",
            "action_type": "FINANCIAL_TRANSACTION", "impact": "CRITICAL",
            "reversible": False, "operation": "submit_payment",
            "idempotency_key": "finance-action-fin-1",
        }
        policy = {
            "grant_id": "owner-grant-all-scopes", "grant_status": "ACTIVE",
            "owner_authorized": True, "authorized_scopes": ["*"],
            "allowed_action_types": ["*"],
        }
        adapter = {
            "adapter_id": "finance-adapter", "connected": True,
            "permission_verified": True,
            "supported_action_types": ["FINANCIAL_TRANSACTION"],
        }
        pending = MINTRAAgent.evaluate_external_action_authority(request, policy, adapter)
        self.assertEqual(pending["decision"], "REQUIRE_ACTION_SPECIFIC_OWNER_APPROVAL")
        approval = {
            "approved": True, "action_id": request["action_id"],
            "request_sha256": pending["request_sha256"],
            "approval_reference": "owner-approval-record-001",
        }
        approved = MINTRAAgent.evaluate_external_action_authority(
            request, policy, adapter, approval
        )
        self.assertEqual(approved["decision"], "ALLOW_AFTER_ACTION_SPECIFIC_APPROVAL")
        self.assertFalse(approved["external_action_executed"])

    def test_external_action_authority_rejects_scope_and_unconfigured_adapter(self):
        request = {
            "action_id": "action-002", "scope": "mail",
            "action_type": "READ", "impact": "LOW",
            "reversible": True, "operation": "list_messages",
        }
        policy = {
            "grant_status": "ACTIVE", "owner_authorized": True,
            "authorized_scopes": ["github"], "allowed_action_types": ["*"],
        }
        result = MINTRAAgent.evaluate_external_action_authority(request, policy, {})
        self.assertEqual(result["decision"], "DENY_SCOPE_NOT_AUTHORIZED")
        policy["authorized_scopes"] = ["*"]
        result = MINTRAAgent.evaluate_external_action_authority(request, policy, {})
        self.assertEqual(result["decision"], "BLOCK_ADAPTER_NOT_CONNECTED")

    def test_external_action_authority_requires_idempotency_for_writes(self):
        request = {
            "action_id": "action-003", "scope": "github",
            "action_type": "REVERSIBLE_WRITE", "impact": "LOW",
            "reversible": True, "operation": "create_branch",
        }
        policy = {
            "grant_status": "ACTIVE", "owner_authorized": True,
            "authorized_scopes": ["*"], "allowed_action_types": ["*"],
        }
        adapter = {
            "connected": True, "permission_verified": True,
            "supported_action_types": ["REVERSIBLE_WRITE"],
        }
        result = MINTRAAgent.evaluate_external_action_authority(request, policy, adapter)
        self.assertEqual(result["decision"], "BLOCK_WRITE_REQUIRES_IDEMPOTENCY_KEY")

    def test_external_action_authority_approval_is_bound_to_exact_request(self):
        request = {
            "action_id": "action-004", "scope": "mail",
            "action_type": "EXTERNAL_COMMUNICATION", "impact": "HIGH",
            "reversible": True, "operation": "send_message",
            "idempotency_key": "mail-action-004",
        }
        policy = {
            "grant_status": "ACTIVE", "owner_authorized": True,
            "authorized_scopes": ["*"], "allowed_action_types": ["*"],
        }
        adapter = {
            "connected": True, "permission_verified": True,
            "supported_action_types": ["EXTERNAL_COMMUNICATION"],
        }
        pending = MINTRAAgent.evaluate_external_action_authority(request, policy, adapter)
        wrong_approval = {
            "approved": True, "action_id": request["action_id"],
            "request_sha256": "different-request",
            "approval_reference": "approval-1",
        }
        result = MINTRAAgent.evaluate_external_action_authority(
            request, policy, adapter, wrong_approval
        )
        self.assertEqual(result["decision"], "REQUIRE_ACTION_SPECIFIC_OWNER_APPROVAL")
        self.assertNotEqual(pending["request_sha256"], wrong_approval["request_sha256"])

    def test_external_action_authority_rejects_unknown_action_type(self):
        result = MINTRAAgent.evaluate_external_action_authority({
            "action_id": "action-005", "scope": "unknown",
            "action_type": "RUN_ANYTHING", "impact": "LOW",
            "reversible": True, "operation": "execute",
        })
        self.assertEqual(result["decision"], "DENY_UNKNOWN_ACTION_TYPE")


    def test_registered_action_connects_adapter_authority_and_audit_trail(self):
        request = {
            "action_id": "action-registered-001", "adapter_id": "github",
            "scope": "github", "action_type": "REVERSIBLE_WRITE",
            "impact": "MEDIUM", "reversible": True,
            "operation": "create_review_branch", "idempotency_key": "idem-001",
        }
        policy = {
            "grant_id": "owner-grant-all", "grant_status": "ACTIVE",
            "owner_authorized": True, "authorized_scopes": ["*"],
            "allowed_action_types": ["*"],
        }
        registry = [{
            "adapter_id": "github", "status": "CONNECTED", "enabled": True,
            "permission_verified": True,
            "supported_action_types": ["REVERSIBLE_WRITE"],
            "evidence_status": "SOURCE_UNVERIFIED",
        }]
        result = MINTRAAgent.evaluate_registered_action(
            request, policy, registry, recorded_at="2026-12-25T00:00:00+00:00"
        )
        self.assertEqual(
            result["authority_decision"]["decision"], "ALLOW_AUTONOMOUS_EXECUTION"
        )
        self.assertEqual(result["adapter_registry_status"], "MATCHED_DECLARATION")
        self.assertTrue(result["action_audit_trail"]["verification"]["valid"])
        self.assertEqual(result["action_audit_trail"]["appended_count"], 1)
        self.assertFalse(result["external_action_executed"])

    def test_registered_action_blocks_missing_or_disabled_adapter(self):
        request = {
            "action_id": "action-registered-002", "adapter_id": "mail",
            "scope": "mail", "action_type": "READ", "impact": "LOW",
            "reversible": True, "operation": "list_messages",
        }
        policy = {
            "grant_status": "ACTIVE", "owner_authorized": True,
            "authorized_scopes": ["*"], "allowed_action_types": ["*"],
        }
        result = MINTRAAgent.evaluate_registered_action(
            request, policy, [], recorded_at="2026-12-25T00:00:00+00:00"
        )
        self.assertEqual(result["adapter_registry_status"], "ADAPTER_NOT_REGISTERED")
        self.assertEqual(
            result["authority_decision"]["decision"], "BLOCK_ADAPTER_NOT_CONNECTED"
        )

    def test_registered_action_requires_exact_approval_and_audits_pending_decision(self):
        request = {
            "action_id": "action-registered-003", "adapter_id": "payments",
            "scope": "finance", "action_type": "FINANCIAL_TRANSACTION",
            "impact": "CRITICAL", "reversible": False, "operation": "submit_payment",
            "idempotency_key": "payments-action-registered-003",
        }
        policy = {
            "grant_status": "ACTIVE", "owner_authorized": True,
            "authorized_scopes": ["*"], "allowed_action_types": ["*"],
        }
        registry = [{
            "adapter_id": "payments", "status": "CONNECTED", "enabled": True,
            "permission_verified": True,
            "supported_action_types": ["FINANCIAL_TRANSACTION"],
        }]
        result = MINTRAAgent.evaluate_registered_action(
            request, policy, registry, recorded_at="2026-12-25T00:00:00+00:00"
        )
        self.assertEqual(
            result["authority_decision"]["decision"],
            "REQUIRE_ACTION_SPECIFIC_OWNER_APPROVAL",
        )
        self.assertTrue(result["action_audit_trail"]["verification"]["valid"])
        self.assertFalse(result["external_action_executed"])

    def test_action_audit_trail_detects_tampering_and_preserves_prior_entries(self):
        record = {
            "audit_id": "audit-001", "recorded_at": "2026-12-25T00:00:00+00:00",
            "action_id": "action-001", "request_sha256": "abc",
            "adapter_id": "github", "authority_decision": {"decision": "BLOCKED"},
        }
        first = MINTRAAgent.append_action_audit_trail([], [record])
        prior = first["entries"]
        second = MINTRAAgent.append_action_audit_trail(prior, [{
            **record, "audit_id": "audit-002", "action_id": "action-002",
        }])
        self.assertEqual(len(prior), 1)
        self.assertEqual(len(second["entries"]), 2)
        self.assertTrue(second["verification"]["valid"])
        tampered = [dict(item) for item in second["entries"]]
        tampered[0]["action_id"] = "changed"
        self.assertFalse(MINTRAAgent.verify_action_audit_trail(tampered)["valid"])

    def test_registered_action_rejects_duplicate_adapter_registry_ids(self):
        request = {
            "action_id": "action-registered-004", "adapter_id": "github",
            "scope": "github", "action_type": "READ", "impact": "LOW",
            "reversible": True, "operation": "read_repo",
        }
        with self.assertRaises(ValueError):
            MINTRAAgent.evaluate_registered_action(
                request, {}, [
                    {"adapter_id": "github"}, {"adapter_id": "github"}
                ], recorded_at="2026-12-25T00:00:00+00:00"
            )


    def test_execution_gateway_dispatches_only_after_authority_and_live_adapter_checks(self):
        request = {
            "action_id": "gateway-001", "adapter_id": "github",
            "scope": "github", "action_type": "REVERSIBLE_WRITE",
            "impact": "LOW", "reversible": True, "operation": "create_branch",
            "idempotency_key": "gateway-idem-001",
        }
        policy = {
            "grant_status": "ACTIVE", "owner_authorized": True,
            "authorized_scopes": ["*"], "allowed_action_types": ["*"],
        }
        registry = [{
            "adapter_id": "github", "status": "CONNECTED", "enabled": True,
            "permission_verified": True,
            "supported_action_types": ["REVERSIBLE_WRITE"],
        }]
        adapter = FakeActionAdapter()
        result = MINTRAAgent.execute_registered_action(
            request, policy, registry, {"github": adapter},
            recorded_at="2026-12-25T00:00:00+00:00",
        )
        self.assertEqual(result["execution_status"], "SUCCEEDED")
        self.assertTrue(result["external_action_executed"])
        self.assertEqual(len(adapter.calls), 1)
        self.assertTrue(result["action_audit_trail"]["verification"]["valid"])
        self.assertEqual(len(result["action_audit_trail"]["entries"]), 2)
        self.assertEqual(result["action_audit_trail"]["appended_count"], 1)

    def test_execution_gateway_does_not_dispatch_without_exact_protected_action_approval(self):
        request = {
            "action_id": "gateway-fin-001", "adapter_id": "payments",
            "scope": "finance", "action_type": "FINANCIAL_TRANSACTION",
            "impact": "CRITICAL", "reversible": False,
            "operation": "submit_payment", "idempotency_key": "pay-001",
        }
        policy = {
            "grant_status": "ACTIVE", "owner_authorized": True,
            "authorized_scopes": ["*"], "allowed_action_types": ["*"],
        }
        registry = [{
            "adapter_id": "payments", "status": "CONNECTED", "enabled": True,
            "permission_verified": True,
            "supported_action_types": ["FINANCIAL_TRANSACTION"],
        }]
        adapter = FakeActionAdapter(
            adapter_id="payments",
            inspection={
                "adapter_id": "payments", "connected": True,
                "permission_verified": True,
                "supported_action_types": ["FINANCIAL_TRANSACTION"],
            },
        )
        result = MINTRAAgent.execute_registered_action(
            request, policy, registry, {"payments": adapter},
            recorded_at="2026-12-25T00:00:00+00:00",
        )
        self.assertEqual(
            result["authority_decision"]["decision"],
            "REQUIRE_ACTION_SPECIFIC_OWNER_APPROVAL",
        )
        self.assertEqual(adapter.calls, [])
        self.assertFalse(result["external_action_executed"])

    def test_execution_gateway_blocks_uninjected_or_unverified_adapter(self):
        request = {
            "action_id": "gateway-002", "adapter_id": "mail",
            "scope": "mail", "action_type": "READ", "impact": "LOW",
            "reversible": True, "operation": "list_messages",
        }
        policy = {
            "grant_status": "ACTIVE", "owner_authorized": True,
            "authorized_scopes": ["*"], "allowed_action_types": ["*"],
        }
        registry = [{
            "adapter_id": "mail", "status": "CONNECTED", "enabled": True,
            "permission_verified": True, "supported_action_types": ["READ"],
        }]
        result = MINTRAAgent.execute_registered_action(
            request, policy, registry, {},
            recorded_at="2026-12-25T00:00:00+00:00",
        )
        self.assertEqual(result["execution_status"], "BLOCKED_ADAPTER_INSPECTION")
        self.assertEqual(result["authority_decision"]["decision"], "BLOCK_ADAPTER_NOT_CONNECTED")

    def test_execution_gateway_records_adapter_exception_as_unknown_outcome(self):
        request = {
            "action_id": "gateway-003", "adapter_id": "github",
            "scope": "github", "action_type": "REVERSIBLE_WRITE",
            "impact": "LOW", "reversible": True, "operation": "create_branch",
            "idempotency_key": "gateway-idem-003",
        }
        policy = {
            "grant_status": "ACTIVE", "owner_authorized": True,
            "authorized_scopes": ["*"], "allowed_action_types": ["*"],
        }
        registry = [{
            "adapter_id": "github", "status": "CONNECTED", "enabled": True,
            "permission_verified": True, "supported_action_types": ["REVERSIBLE_WRITE"],
        }]
        adapter = FakeActionAdapter(error=TimeoutError("fixture timeout"))
        result = MINTRAAgent.execute_registered_action(
            request, policy, registry, {"github": adapter},
            recorded_at="2026-12-25T00:00:00+00:00",
        )
        self.assertEqual(result["execution_status"], "OUTCOME_UNKNOWN_ADAPTER_EXCEPTION")
        self.assertTrue(result["execution_attempted"])
        self.assertFalse(result["external_action_executed"])
        self.assertEqual(result["adapter_error"], "TimeoutError")
        self.assertTrue(result["action_audit_trail"]["verification"]["valid"])
        self.assertEqual(len(adapter.calls), 1)

    def test_execution_gateway_rejects_live_adapter_identity_mismatch(self):
        request = {
            "action_id": "gateway-004", "adapter_id": "github",
            "scope": "github", "action_type": "READ", "impact": "LOW",
            "reversible": True, "operation": "read_repo",
        }
        policy = {
            "grant_status": "ACTIVE", "owner_authorized": True,
            "authorized_scopes": ["*"], "allowed_action_types": ["*"],
        }
        registry = [{
            "adapter_id": "github", "status": "CONNECTED", "enabled": True,
            "permission_verified": True, "supported_action_types": ["READ"],
        }]
        adapter = FakeActionAdapter(inspection={
            "adapter_id": "not-github", "connected": True,
            "permission_verified": True, "supported_action_types": ["READ"],
        })
        result = MINTRAAgent.execute_registered_action(
            request, policy, registry, {"github": adapter},
            recorded_at="2026-12-25T00:00:00+00:00",
        )
        self.assertEqual(adapter.calls, [])
        self.assertEqual(result["execution_status"], "BLOCKED_ADAPTER_INSPECTION")

    def test_execution_gateway_blocks_replayed_action_id_before_adapter_dispatch(self):
        request = {
            "action_id": "gateway-replay-001", "adapter_id": "github",
            "scope": "github", "action_type": "REVERSIBLE_WRITE",
            "impact": "LOW", "reversible": True, "operation": "create_branch",
            "idempotency_key": "stable-operation-key-001",
        }
        policy = {
            "grant_status": "ACTIVE", "owner_authorized": True,
            "authorized_scopes": ["*"], "allowed_action_types": ["*"],
        }
        registry = [{
            "adapter_id": "github", "status": "CONNECTED", "enabled": True,
            "permission_verified": True, "supported_action_types": ["REVERSIBLE_WRITE"],
        }]
        adapter = FakeActionAdapter()
        first = MINTRAAgent.execute_registered_action(
            request, policy, registry, {"github": adapter},
            recorded_at="2026-12-25T01:00:00+00:00",
        )
        self.assertEqual(first["execution_status"], "SUCCEEDED")
        self.assertEqual(len(adapter.calls), 1)
        second = MINTRAAgent.execute_registered_action(
            request, policy, registry, {"github": adapter},
            existing_audit_entries=first["action_audit_trail"]["entries"],
            recorded_at="2026-12-25T01:01:00+00:00",
        )
        self.assertEqual(second["execution_status"], "BLOCKED_IDEMPOTENCY_REPLAY")
        self.assertEqual(second["authority_decision"]["reason"], "ACTION_ID_ALREADY_SEEN")
        self.assertEqual(len(adapter.calls), 1)
        self.assertTrue(second["action_audit_trail"]["verification"]["valid"])

    def test_execution_gateway_blocks_same_idempotency_key_with_changed_action(self):
        first_request = {
            "action_id": "gateway-replay-002a", "adapter_id": "github",
            "scope": "github", "action_type": "REVERSIBLE_WRITE",
            "impact": "LOW", "reversible": True, "operation": "create_branch",
            "idempotency_key": "stable-operation-key-002",
        }
        second_request = {
            **first_request,
            "action_id": "gateway-replay-002b",
            "operation": "delete_branch",
        }
        policy = {
            "grant_status": "ACTIVE", "owner_authorized": True,
            "authorized_scopes": ["*"], "allowed_action_types": ["*"],
        }
        registry = [{
            "adapter_id": "github", "status": "CONNECTED", "enabled": True,
            "permission_verified": True, "supported_action_types": ["REVERSIBLE_WRITE"],
        }]
        adapter = FakeActionAdapter()
        first = MINTRAAgent.execute_registered_action(
            first_request, policy, registry, {"github": adapter},
            recorded_at="2026-12-25T02:00:00+00:00",
        )
        self.assertEqual(first["execution_status"], "SUCCEEDED")
        second = MINTRAAgent.execute_registered_action(
            second_request, policy, registry, {"github": adapter},
            existing_audit_entries=first["action_audit_trail"]["entries"],
            recorded_at="2026-12-25T02:01:00+00:00",
        )
        self.assertEqual(second["execution_status"], "BLOCKED_IDEMPOTENCY_REPLAY")
        self.assertEqual(
            second["authority_decision"]["reason"],
            "IDEMPOTENCY_KEY_ALREADY_SEEN_FOR_ADAPTER",
        )
        self.assertEqual(len(adapter.calls), 1)

    def test_execution_gateway_allows_same_request_after_pending_approval(self):
        request = {
            "action_id": "gateway-approval-resume-001", "adapter_id": "payments",
            "scope": "finance", "action_type": "FINANCIAL_TRANSACTION",
            "impact": "CRITICAL", "reversible": False, "operation": "submit_payment",
            "idempotency_key": "payment-resume-key-001",
        }
        policy = {
            "grant_status": "ACTIVE", "owner_authorized": True,
            "authorized_scopes": ["*"], "allowed_action_types": ["*"],
        }
        registry = [{
            "adapter_id": "payments", "status": "CONNECTED", "enabled": True,
            "permission_verified": True, "supported_action_types": ["FINANCIAL_TRANSACTION"],
        }]
        adapter = FakeActionAdapter(
            adapter_id="payments",
            inspection={
                "adapter_id": "payments", "connected": True,
                "permission_verified": True,
                "supported_action_types": ["FINANCIAL_TRANSACTION"],
            },
        )
        pending = MINTRAAgent.execute_registered_action(
            request, policy, registry, {"payments": adapter},
            recorded_at="2026-12-25T03:00:00+00:00",
        )
        self.assertEqual(
            pending["authority_decision"]["decision"],
            "REQUIRE_ACTION_SPECIFIC_OWNER_APPROVAL",
        )
        self.assertEqual(adapter.calls, [])
        approval = {
            "approved": True,
            "action_id": request["action_id"],
            "request_sha256": pending["authority_decision"]["request_sha256"],
            "approval_reference": "owner-approval-resume-001",
        }
        approved = MINTRAAgent.execute_registered_action(
            request, policy, registry, {"payments": adapter},
            existing_audit_entries=pending["action_audit_trail"]["entries"],
            action_approval=approval,
            recorded_at="2026-12-25T03:01:00+00:00",
        )
        self.assertEqual(approved["execution_status"], "SUCCEEDED")
        self.assertEqual(len(adapter.calls), 1)

    def test_gateway_uses_durable_reservation_before_dispatch_and_blocks_replay(self):
        import os
        import tempfile
        from src.mintra_execution_ledger import SqliteExecutionLedger

        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "mintra.sqlite3")
            ledger = SqliteExecutionLedger(path)
            request = {
                "action_id": "durable-gateway-001", "adapter_id": "github",
                "scope": "github", "action_type": "REVERSIBLE_WRITE",
                "impact": "LOW", "reversible": True, "operation": "create_branch",
                "idempotency_key": "durable-key-001",
            }
            policy = {
                "grant_status": "ACTIVE", "owner_authorized": True,
                "authorized_scopes": ["*"], "allowed_action_types": ["*"],
            }
            registry = [{
                "adapter_id": "github", "status": "CONNECTED", "enabled": True,
                "permission_verified": True, "supported_action_types": ["REVERSIBLE_WRITE"],
            }]
            adapter = FakeActionAdapter()
            first = MINTRAAgent.execute_registered_action(
                request, policy, registry, {"github": adapter},
                execution_ledger=ledger,
                recorded_at="2026-12-25T05:00:00+00:00",
            )
            self.assertEqual(first["execution_status"], "SUCCEEDED")
            self.assertEqual(first["durable_ledger_status"], "PERSISTED")
            self.assertEqual([e["event_type"] for e in ledger.get_events(request["action_id"])],
                             ["RESERVATION", "EXECUTION_OUTCOME"])
            reopened = SqliteExecutionLedger(path)
            duplicate = MINTRAAgent.execute_registered_action(
                request, policy, registry, {"github": adapter},
                execution_ledger=reopened,
                recorded_at="2026-12-25T05:01:00+00:00",
            )
            self.assertEqual(duplicate["execution_status"], "BLOCKED_IDEMPOTENCY_REPLAY")
            self.assertEqual(len(adapter.calls), 1)

    def test_gateway_fails_closed_when_durable_reservation_fails(self):
        class BrokenLedger:
            def reserve(self, **kwargs):
                raise OSError("fixture failure")
            def record_outcome(self, **kwargs):
                raise AssertionError("must not record outcome")

        request = {
            "action_id": "durable-gateway-fail-001", "adapter_id": "github",
            "scope": "github", "action_type": "REVERSIBLE_WRITE",
            "impact": "LOW", "reversible": True, "operation": "create_branch",
            "idempotency_key": "durable-fail-key",
        }
        policy = {
            "grant_status": "ACTIVE", "owner_authorized": True,
            "authorized_scopes": ["*"], "allowed_action_types": ["*"],
        }
        registry = [{
            "adapter_id": "github", "status": "CONNECTED", "enabled": True,
            "permission_verified": True, "supported_action_types": ["REVERSIBLE_WRITE"],
        }]
        adapter = FakeActionAdapter()
        result = MINTRAAgent.execute_registered_action(
            request, policy, registry, {"github": adapter},
            execution_ledger=BrokenLedger(),
            recorded_at="2026-12-25T05:02:00+00:00",
        )
        self.assertEqual(result["execution_status"], "BLOCKED_DURABLE_LEDGER_UNAVAILABLE")
        self.assertEqual(adapter.calls, [])

if __name__ == "__main__":
    unittest.main()


class MintraExecutionReconciliationReviewTests(unittest.TestCase):
    def test_review_reports_pending_without_authorizing_retry(self):
        class Ledger:
            def list_pending_reconciliation(self):
                return [{
                    "action_id": "action-1", "adapter_id": "github",
                    "recorded_at": "2026-12-25T04:00:00+00:00",
                    "latest_disposition": "UNRESOLVED",
                    "latest_reconciliation_event_id": "event-1",
                }]
        report = MINTRAAgent.review_pending_execution_reconciliation(Ledger())
        self.assertEqual(report["status"], "RECONCILIATION_REVIEW_REQUIRED")
        self.assertTrue(report["read_only"])
        self.assertFalse(report["items"][0]["retry_authorized"])
        self.assertFalse(report["external_actions_executed"])

    def test_review_rejects_invalid_ledger_contract(self):
        with self.assertRaises(ValueError):
            MINTRAAgent.review_pending_execution_reconciliation(object())


class MintraRecoveryProposalTests(unittest.TestCase):
    def test_builds_hashed_proposal_without_authorizing_execution(self):
        import hashlib
        import os
        import tempfile
        from src.mintra_execution_ledger import SqliteExecutionLedger

        with tempfile.TemporaryDirectory() as directory:
            ledger = SqliteExecutionLedger(os.path.join(directory, "ledger.sqlite3"))
            ledger.reserve(
                action_id="agent-recovery-1", adapter_id="github",
                idempotency_key_sha256=None, request_sha256="a" * 64,
                recorded_at="2026-12-25T04:00:00+00:00")
            ledger.record_reconciliation(
                action_id="agent-recovery-1", operator_id="operator-1",
                disposition="NO_REMOTE_EFFECT_CONFIRMED",
                evidence_reference_sha256="b" * 64,
                recorded_at="2026-12-25T04:01:00+00:00")
            evidence = b"synthetic test evidence bytes"
            proposal = MINTRAAgent.build_recovery_proposal(
                ledger, action_id="agent-recovery-1", request_sha256="a" * 64,
                evidence_content=evidence,
                evidence_source_uri="https://evidence.example/record/1",
                target_state="NO_REMOTE_EFFECT_OBSERVED",
                evidence_observed_at="2026-12-25T04:02:00+00:00",
                operator_id="operator-1",
                recorded_at="2026-12-25T04:03:00+00:00")
            self.assertEqual(proposal["evidence_content_sha256"],
                             hashlib.sha256(evidence).hexdigest())
            self.assertTrue(proposal["owner_approval_required"])
            self.assertFalse(proposal["retry_authorized"])
            self.assertFalse(proposal["execution_enabled"])
            self.assertFalse(proposal["source_authenticity_verified"])
            self.assertEqual(proposal["proposal_status"], "PROPOSED")

    def test_rejects_unknown_or_remote_effect_target_state(self):
        with self.assertRaises(ValueError):
            MINTRAAgent.build_recovery_proposal(
                object(), action_id="x", request_sha256="a" * 64,
                evidence_content="fixture",
                evidence_source_uri="https://evidence.example/record/2",
                target_state="STATE_UNKNOWN",
                evidence_observed_at="2026-12-25T04:02:00+00:00",
                operator_id="operator-1",
                recorded_at="2026-12-25T04:03:00+00:00")


class MintraRecoveryOwnerDecisionAgentTests(unittest.TestCase):
    def test_agent_records_and_reviews_proposal_bound_decision_without_execution(self):
        import os
        import tempfile
        from src.mintra_execution_ledger import SqliteExecutionLedger

        with tempfile.TemporaryDirectory() as directory:
            ledger = SqliteExecutionLedger(os.path.join(directory, "ledger.sqlite3"))
            ledger.reserve(
                action_id="agent-owner-action", adapter_id="github",
                idempotency_key_sha256=None, request_sha256="a" * 64,
                recorded_at="2026-12-25T04:00:00+00:00")
            ledger.record_reconciliation(
                action_id="agent-owner-action", operator_id="operator-1",
                disposition="NO_REMOTE_EFFECT_CONFIRMED",
                evidence_reference_sha256="b" * 64,
                recorded_at="2026-12-25T04:01:00+00:00")
            proposal = MINTRAAgent.build_recovery_proposal(
                ledger, action_id="agent-owner-action", request_sha256="a" * 64,
                evidence_content=b"synthetic evidence",
                evidence_source_uri="https://evidence.example/agent-approval",
                target_state="NO_REMOTE_EFFECT_OBSERVED",
                evidence_observed_at="2026-12-25T04:02:00+00:00",
                operator_id="operator-1",
                recorded_at="2026-12-25T04:03:00+00:00")
            decision = MINTRAAgent.record_recovery_owner_decision(
                ledger, proposal_id=proposal["proposal_id"],
                action_id="agent-owner-action", request_sha256="a" * 64,
                owner_id="owner-1", decision="APPROVE",
                authorization_reference_sha256="d" * 64,
                decision_at="2026-12-25T04:10:00+00:00",
                recorded_at="2026-12-25T04:11:00+00:00",
                expires_at="2026-12-25T05:00:00+00:00")
            self.assertTrue(decision["owner_approval_recorded"])
            self.assertFalse(decision["owner_identity_authenticated"])
            self.assertFalse(decision["retry_authorized"])
            self.assertFalse(decision["execution_enabled"])
            review = MINTRAAgent.review_recovery_owner_decision(
                ledger, proposal_id=proposal["proposal_id"],
                evaluated_at="2026-12-25T04:12:00+00:00")
            self.assertEqual(review["decision_status"], "APPROVE")
            self.assertFalse(review["external_actions_executed"])

    def test_agent_rejects_ledger_without_owner_decision_contract(self):
        with self.assertRaises(ValueError):
            MINTRAAgent.record_recovery_owner_decision(
                object(), proposal_id="p", action_id="a", request_sha256="a" * 64,
                owner_id="owner", decision="APPROVE",
                authorization_reference_sha256="b" * 64,
                decision_at="2026-12-25T04:10:00+00:00",
                recorded_at="2026-12-25T04:11:00+00:00",
                expires_at="2026-12-25T05:00:00+00:00")


class MintraVerifiedOwnerAuthorizationTests(unittest.TestCase):
    def test_verifier_must_confirm_exact_bound_claims_before_recording(self):
        import os
        import tempfile
        from src.mintra_execution_ledger import SqliteExecutionLedger

        class FixtureVerifier:
            def verify_owner_authorization(self, *, authorization_evidence,
                                           expected_claims, evaluated_at):
                if authorization_evidence != b"synthetic-fixture":
                    return {"verified": False}
                return dict(expected_claims, verified=True,
                            verifier_id="SYNTHETIC_TEST_VERIFIER")

        with tempfile.TemporaryDirectory() as directory:
            ledger = SqliteExecutionLedger(os.path.join(directory, "ledger.sqlite3"))
            ledger.reserve(action_id="verified-owner-action", adapter_id="github",
                           idempotency_key_sha256=None, request_sha256="a" * 64,
                           recorded_at="2026-12-25T04:00:00+00:00")
            ledger.record_reconciliation(
                action_id="verified-owner-action", operator_id="operator-1",
                disposition="NO_REMOTE_EFFECT_CONFIRMED",
                evidence_reference_sha256="b" * 64,
                recorded_at="2026-12-25T04:01:00+00:00")
            proposal = MINTRAAgent.build_recovery_proposal(
                ledger, action_id="verified-owner-action", request_sha256="a" * 64,
                evidence_content=b"fixture evidence",
                evidence_source_uri="https://evidence.example/verified",
                target_state="NO_REMOTE_EFFECT_OBSERVED",
                evidence_observed_at="2026-12-25T04:02:00+00:00",
                operator_id="operator-1",
                recorded_at="2026-12-25T04:03:00+00:00")
            rejected = MINTRAAgent.record_verified_recovery_owner_decision(
                ledger, verifier=FixtureVerifier(), authorization_evidence=b"bad",
                proposal_id=proposal["proposal_id"], action_id="verified-owner-action",
                request_sha256="a" * 64, owner_id="owner-1", decision="APPROVE",
                authorization_reference_sha256="d" * 64,
                decision_at="2026-12-25T04:10:00+00:00",
                recorded_at="2026-12-25T04:11:00+00:00",
                expires_at="2026-12-25T05:00:00+00:00")
            self.assertFalse(rejected["decision_recorded"])
            accepted = MINTRAAgent.record_verified_recovery_owner_decision(
                ledger, verifier=FixtureVerifier(),
                authorization_evidence=b"synthetic-fixture",
                proposal_id=proposal["proposal_id"], action_id="verified-owner-action",
                request_sha256="a" * 64, owner_id="owner-1", decision="APPROVE",
                authorization_reference_sha256="d" * 64,
                decision_at="2026-12-25T04:10:00+00:00",
                recorded_at="2026-12-25T04:11:00+00:00",
                expires_at="2026-12-25T05:00:00+00:00")
            self.assertTrue(accepted["decision_recorded"])
            self.assertEqual(accepted["verification_status"],
                             "VERIFIED_BY_INJECTED_VERIFIER")
            self.assertFalse(accepted["retry_authorized"])
            self.assertFalse(accepted["execution_enabled"])
            self.assertEqual(ledger.review_recovery_owner_decision(
                proposal_id=proposal["proposal_id"],
                evaluated_at="2026-12-25T04:12:00+00:00")["decision_status"], "APPROVE")

    def test_mismatched_verifier_claims_fail_closed(self):
        class MismatchVerifier:
            def verify_owner_authorization(self, *, authorization_evidence,
                                           expected_claims, evaluated_at):
                claims = dict(expected_claims)
                claims["request_sha256"] = "f" * 64
                return dict(claims, verified=True, verifier_id="fixture")
        with self.assertRaises(ValueError):
            MINTRAAgent.record_verified_recovery_owner_decision(
                object(), verifier=MismatchVerifier(), authorization_evidence="fixture",
                proposal_id="p", action_id="a", request_sha256="a" * 64,
                owner_id="owner", decision="APPROVE",
                authorization_reference_sha256="b" * 64,
                decision_at="2026-12-25T04:10:00+00:00",
                recorded_at="2026-12-25T04:11:00+00:00",
                expires_at="2026-12-25T05:00:00+00:00")


class MintraIntegratedEvidenceReviewTests(unittest.TestCase):
    def workflow(self):
        return {
            "schema": "nebula.mintra_repository_review/1",
            "workflow_id": "workflow-fixture",
            "intelligence_report": {
                "schema": "nebula.mintra_intelligence_report/1",
                "findings": [],
            },
            "review_plan": {
                "schema": "nebula.mintra_review_plan/1",
                "plan_id": "plan-fixture",
                "tasks": [],
            },
        }

    def test_conflicting_evidence_directions_flow_into_intuition(self):
        evidence = [
            EvidenceItem("evidence-support", "SOURCE_UNVERIFIED", "Support source"),
            EvidenceItem("evidence-conflict", "SOURCE_UNVERIFIED", "Contradicting source"),
        ]
        observations = [
            {
                "observation_id": "observation-1",
                "claim_id": "claim-service-status",
                "proposition": "The service is active.",
                "position": "SUPPORTS",
                "evidence_ids": ["evidence-support"],
            },
            {
                "observation_id": "observation-2",
                "claim_id": "claim-service-status",
                "proposition": "The service is active.",
                "position": "CONTRADICTS",
                "evidence_ids": ["evidence-conflict"],
            },
        ]
        result = MINTRAAgent().run_integrated_evidence_review(
            self.workflow(), observations, evidence
        )
        self.assertEqual(result["schema"], "nebula.mintra_integrated_evidence_review/1")
        self.assertEqual(result["intuition_assessment"]["decision"], "REVIEW_REQUIRED")
        self.assertEqual(len(result["conflict_claims"]), 1)
        self.assertFalse(result["conflict_claims"][0]["truth_determined"])
        self.assertFalse(result["execution_enabled"])
        self.assertFalse(result["persistent_memory_written"])
        conflict_signals = [
            signal for signal in result["intuition_assessment"]["signals"]
            if signal["category"] == "CONFLICT"
        ]
        self.assertEqual(len(conflict_signals), 1)
        self.assertEqual(
            conflict_signals[0]["evidence_status"],
            "DECLARED_EVIDENCE_REFERENCE_ONLY",
        )

    def test_integrated_review_is_deterministic_for_reordered_inputs(self):
        evidence = [
            EvidenceItem("evidence-support", "SOURCE_UNVERIFIED", "Support source"),
            EvidenceItem("evidence-conflict", "SOURCE_UNVERIFIED", "Contradicting source"),
        ]
        observations = [
            {
                "observation_id": "observation-1",
                "claim_id": "claim-1",
                "proposition": "A proposition.",
                "position": "SUPPORTS",
                "evidence_ids": ["evidence-support"],
            },
            {
                "observation_id": "observation-2",
                "claim_id": "claim-1",
                "proposition": "A proposition.",
                "position": "CONTRADICTS",
                "evidence_ids": ["evidence-conflict"],
            },
        ]
        agent = MINTRAAgent()
        first = agent.run_integrated_evidence_review(self.workflow(), observations, evidence)
        second = agent.run_integrated_evidence_review(
            self.workflow(), list(reversed(observations)), list(reversed(evidence))
        )
        self.assertEqual(
            first["intuition_assessment"]["assessment_id"],
            second["intuition_assessment"]["assessment_id"],
        )

    def test_no_conflict_does_not_invent_conflict_signal(self):
        evidence = [EvidenceItem("evidence-1", "SOURCE_UNVERIFIED", "Source")]
        observations = [{
            "observation_id": "observation-1",
            "claim_id": "claim-1",
            "proposition": "A proposition.",
            "position": "SUPPORTS",
            "evidence_ids": ["evidence-1"],
        }]
        result = MINTRAAgent().run_integrated_evidence_review(
            self.workflow(), observations, evidence
        )
        self.assertEqual(result["conflict_claims"], [])
        self.assertEqual(result["intuition_assessment"]["decision"], "INSUFFICIENT_SIGNAL")



class MintraAgentInputIntegrityTests(unittest.TestCase):
    def test_request_rejects_duplicate_evidence_ids_before_provider_call(self):
        item = EvidenceItem("same-id", "SOURCE_UNVERIFIED", "First record")
        duplicate = EvidenceItem("same-id", "SOURCE_VERIFIED", "Second record")
        with self.assertRaises(ValueError):
            MintraRequest("Review evidence", (item, duplicate))

    def test_request_rejects_non_evidence_objects(self):
        with self.assertRaises(ValueError):
            MintraRequest("Review evidence", ({"evidence_id": "not-a-record"},))

    def test_request_rejects_oversized_message(self):
        with self.assertRaises(ValueError):
            MintraRequest("x" * 20001)

    def test_evidence_rejects_invalid_field_types_and_lengths(self):
        with self.assertRaises(ValueError):
            EvidenceItem(123, "SOURCE_UNVERIFIED", "Summary")
        with self.assertRaises(ValueError):
            EvidenceItem("e-1", "SOURCE_UNVERIFIED", "x" * 8001)
        with self.assertRaises(ValueError):
            EvidenceItem("e-1", "SOURCE_UNVERIFIED", "Summary", source_uri=" " * 2)

    def test_provider_output_bounds_citation_count_and_request_id(self):
        with self.assertRaises(ValueError):
            MintraProviderOutput(
                text="Answer", provider_id="provider", model_id="model",
                cited_evidence_ids=tuple(f"e-{i}" for i in range(101)),
            )
        with self.assertRaises(ValueError):
            MintraProviderOutput(
                text="Answer", provider_id="provider", model_id="model",
                request_id=" " * 3,
            )

    def test_process_rejects_wrong_request_type_before_provider_call(self):
        provider = FakeProvider()
        with self.assertRaises(TypeError):
            MINTRAAgent(provider).process({"message": "not a request"})
        self.assertEqual(provider.calls, [])

    def test_valid_request_keeps_existing_evidence_review_behavior(self):
        evidence = EvidenceItem("source-001", "SOURCE_UNVERIFIED", "Reference only")
        provider = FakeProvider(MintraProviderOutput(
            text="A cautious answer.",
            provider_id="fixture-provider",
            model_id="fixture-model",
            cited_evidence_ids=("source-001",),
        ))
        result = MINTRAAgent(provider).process(MintraRequest("Review", (evidence,)))
        self.assertEqual(result.evidence_review["citation_reference_status"], "REFERENCES_MATCH_INPUT")
        self.assertEqual(result.evidence_review["source_verification"], "NOT_PERFORMED")


class MintraAgentRequestTraceTests(unittest.TestCase):
    def test_unconfigured_agent_returns_request_trace_without_provider_claim(self):
        evidence = EvidenceItem("trace-source-1", "SOURCE_UNVERIFIED", "Reference only")
        result = MINTRAAgent().process(MintraRequest("Trace this request", (evidence,)))
        trace = result.request_trace
        self.assertEqual(trace["schema"], "nebula.mintra_request_trace/1")
        self.assertEqual(trace["hash_algorithm"], "SHA-256")
        self.assertEqual(trace["evidence_count"], 1)
        self.assertEqual(trace["evidence_ids"], ["trace-source-1"])
        self.assertFalse(trace["provider_invoked"])
        self.assertIsNone(trace["answer_sha256"])
        self.assertEqual(len(trace["request_sha256"]), 64)
        self.assertEqual(len(trace["evidence_manifest_sha256"]), 64)

    def test_provider_response_trace_fingerprints_answer_and_marks_invocation(self):
        result = MINTRAAgent(FakeProvider("Traceable answer")).process(
            MintraRequest("Generate a trace")
        )
        trace = result.request_trace
        self.assertTrue(trace["provider_invoked"])
        self.assertEqual(len(trace["answer_sha256"]), 64)
        self.assertEqual(trace["trace_semantics"],
                         "CONTENT_INTEGRITY_IDENTIFIER_NOT_AUTHENTICITY_OR_SOURCE_TRUTH")

    def test_request_trace_is_deterministic_and_changes_with_request_content(self):
        agent = MINTRAAgent()
        first = agent.process(MintraRequest("First request")).request_trace
        repeated = agent.process(MintraRequest("First request")).request_trace
        changed = agent.process(MintraRequest("Changed request")).request_trace
        self.assertEqual(first["request_sha256"], repeated["request_sha256"])
        self.assertEqual(first["evidence_manifest_sha256"],
                         repeated["evidence_manifest_sha256"])
        self.assertNotEqual(first["request_sha256"], changed["request_sha256"])
