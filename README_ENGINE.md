# NEBULA Self-Knowledge Engine — Repository Discovery and MINTRA Core

NEBULA inventories explicitly supplied local source files, derives conservative static dependency edges, catalogs syntactic Python declarations, and builds repository relationship inventories from explicit local allowlists. MINTRA adds an evidence-aware AI orchestration shell. No model provider is bundled or connected by default.

## Quick start

Requires Python 3.10+ and no third-party dependencies for the repository engine and MINTRA core contract.

```bash
python -m unittest discover -s tests -v
python -m src.nebula_self_knowledge scan /absolute/path/to/repository --registry /absolute/path/outside/repository/code_registry.jsonl
python -m src.dependency_mapper /absolute/path/to/code_registry.jsonl --output /absolute/path/to/dependency_map.jsonl
python -m src.capability_mapper /absolute/path/to/code_registry.jsonl --output /absolute/path/to/capability_catalog.jsonl
python -m src.repository_intelligence /absolute/path/to/repository_allowlist.jsonl --output /absolute/path/to/repository_inventory.jsonl
```

## MINTRA AI orchestration core

Files:
- `src/mintra_agent.py`: MINTRA identity, request/evidence contracts, optional model-provider interface, and orchestration flow.
- `src/mintra_identity.json`: machine-readable identity and governance manifest.
- `tests/test_mintra_agent.py`: tests for identity, evidence validation, provider injection, and action boundaries.

Minimal use without a model provider:

```python
from src.mintra_agent import MINTRAAgent, MintraRequest

mintra = MINTRAAgent()
result = mintra.process(MintraRequest(message="Review the supplied evidence"))
print(result.to_dict())
```

Without an explicitly injected provider, MINTRA returns `MODEL_NOT_CONFIGURED` and does not invent an answer. A provider can be injected by an operator through the `MintraModelProvider` contract. This repository does not include provider credentials, network code, or a specific LLM adapter.

With a provider, generated text is labeled `MODEL_OUTPUT_REQUIRES_EVIDENCE_REVIEW`. MINTRA does not execute tools or external actions; requested actions remain blocked pending a separately implemented and owner-authorized adapter.

### MINTRA repository intelligence orchestration

MINTRA can reconcile already-loaded outputs from the existing dependency mapper, capability mapper, and repository intelligence circuit:

```python
from src.mintra_agent import MINTRAAgent

report = MINTRAAgent().inspect_repository(
    code_registry_records=code_registry_records,
    repository_allowlist_records=repository_allowlist_records,
)
print(report)
```

The method is deterministic and in-memory only. It does not read file paths, contact GitHub, write snapshots, execute discovered code, or verify runtime callability or ownership. Static imports, declarations, and allowlist relationships retain their original evidence limitations. The report explicitly marks unresolved/ambiguous imports, unvalidated declarations, and declared relationship references for review.

### MINTRA review planning

MINTRA can convert an intelligence report into a deterministic, prioritized review queue without executing any task:

```python
plan = MINTRAAgent().build_review_plan(report)
print(plan["plan_id"], plan["status"])
for task in plan["tasks"]:
    print(task["priority"], task["task_type"], task["task_id"])
```

Task and plan IDs are SHA-256 digests of canonical task data. They provide stable identifiers for identical inputs; they do not prove source authenticity. Unknown finding types are retained as high-priority manual-review tasks rather than silently discarded. Every task remains `NOT_EXECUTED`, `owner_approval_required=true`, and the plan has `execution_enabled=false`. No task queue is persisted and no external system is contacted.

## Repository intelligence

The repository intelligence circuit reads only an operator-supplied JSONL allowlist. Every repository record must explicitly set `allowlisted=true` and `access=READ_ONLY`. Relationship targets must also be allowlisted, and every edge must include a relationship type, status, and evidence IDs.

Supported statuses are `VERIFIED`, `COMPANY_REPORTED`, `HISTORICAL_LINK`, and `UNVERIFIED_CLAIM`. These labels are preserved as supplied; the engine does not independently validate their underlying evidence. Similar repository names never create relationships.

Example manifest (synthetic fixture only):

```json
{"full_name":"org/core","access":"READ_ONLY","allowlisted":true,"repository_role":"core","relationships":[{"target":"org/docs","relationship_type":"DOCUMENTS","status":"UNVERIFIED_CLAIM","evidence_ids":["evidence-ref-001"]}]}
{"full_name":"org/docs","access":"READ_ONLY","allowlisted":true,"repository_role":"documentation","relationships":[]}
```

## What the capability catalog means

- FUNCTION_DECLARATION / CLASS_DECLARATION: Python syntax observed by AST.
- UNVALIDATED_STATIC_DECLARATION: declaration observed, but not verified as exported, callable, safe, or operational.
- callable_verified=false: the engine makes no runtime-callability claim.
- STATIC_ANALYSIS_ONLY: catalog evidence comes from source syntax recorded in the code registry.

The dependency map's LOCAL_FILE_MATCH means a static import string matched a Python file path in the registry. UNRESOLVED is not proof of a missing dependency.

## Safety and evidence boundary

No network access, credential access, code execution of scanned files, decorator execution, package installation, remote repository enumeration, deployment, merge, or automated external write is implemented. GitHub Actions runs unit tests only. All JSONL outputs preserve prior observations and skip duplicate source snapshots. MINTRA's identity manifest describes software roles and policies; it is not evidence of consciousness, independent agency, or persistent memory.


### MINTRA integrated repository review flow

The existing inspection and review-planning circuits can now be run as one deterministic in-memory workflow:

```python
from src.mintra_agent import MINTRAAgent

result = MINTRAAgent().run_repository_review(
    code_registry_records=code_registry_records,
    repository_allowlist_records=repository_allowlist_records,
)
print(result["workflow_id"], result["status"])
print(result["intelligence_report"])
print(result["review_plan"])
```

The workflow composes `inspect_repository()` and `build_review_plan()` without replacing either circuit. Its workflow ID is a SHA-256 digest of the intelligence schema, deterministic review-plan ID, and source-record count; it is an identifier, not an authenticity proof. The workflow explicitly reports `provider_invoked=false`, `execution_enabled=false`, `external_actions_executed=false`, and `snapshots_written=false`. All review tasks remain recommendations requiring owner approval.


### MINTRA provider evidence review

Injected providers may return either the existing plain-text response or a structured `MintraProviderOutput`:

```python
from src.mintra_agent import MintraAgent, MintraProviderOutput, MintraRequest

class LocalOrAuthorizedProvider:
    def generate(self, *, system_prompt, user_message, evidence):
        return MintraProviderOutput(
            text="Analysis requiring human review.",
            provider_id="operator-declared-provider",
            model_id="operator-declared-model",
            cited_evidence_ids=tuple(item["evidence_id"] for item in evidence),
        )

result = MINTRAAgent(LocalOrAuthorizedProvider()).process(
    MintraRequest(message="Analyze the supplied evidence", evidence=tuple(evidence_items))
)
print(result.to_dict()["evidence_review"])
```

For structured results MINTRA checks whether cited evidence IDs exist in the supplied input and flags unknown IDs. Provider/model/request metadata is provider-declared and is not independently attested. A matching ID proves only reference membership, not that the source supports a claim or is authentic. Plain-text providers remain supported but are explicitly labeled as not providing machine-checkable references. No network adapter, credentials, provider selection, or external action is added by this contract.


### MINTRA Evidence Consensus Engine

The existing MINTRA agent can reconcile structured observations about the same proposition:

```python
from src.mintra_agent import MINTRAAgent, EvidenceItem

evidence = [
    EvidenceItem("source-a", "SOURCE_VERIFIED", "Observed source A"),
    EvidenceItem("source-b", "SOURCE_UNVERIFIED", "Unverified source B"),
]
observations = [
    {"observation_id": "obs-a", "claim_id": "claim-1",
     "proposition": "The service is active.", "position": "SUPPORTS",
     "evidence_ids": ["source-a"]},
    {"observation_id": "obs-b", "claim_id": "claim-1",
     "proposition": "The service is active.", "position": "CONTRADICTS",
     "evidence_ids": ["source-b"]},
]
consensus = MINTRAAgent().build_evidence_consensus(observations, evidence)
print(consensus["claims"])
```

Each observation requires a unique observation ID, a claim ID, one exact proposition, a direction (`SUPPORTS`, `CONTRADICTS`, or `MENTIONS`), and evidence IDs. A claim ID cannot be reused for a different proposition. Unknown references are preserved but excluded from directional evidence groups. Conflicting directions are reported as `CONFLICTING_EVIDENCE_DIRECTIONS`; this is not a truth verdict. Evidence status is retained without invented weighting or confidence scores. The workflow is deterministic, in-memory, and read-only.


### MINTRA evidence coverage and traceability audit

The existing evidence consensus output now includes evidence_coverage. It reports catalog items not referenced by any observation, unknown reference IDs, catalog entries without a source URI, and evidence IDs reused across multiple claims. It also lists the claims and observation directions associated with each catalog item.

These are review cues, not quality scores: an unused source may still be relevant, a source reused across claims may be legitimate, and a URI does not prove authenticity or claim support. The audit is deterministic, in-memory, and read-only; it does not fetch URLs or change evidence status.


### MINTRA Evidence Review Trail

The existing MINTRA agent can append structured review records to an in-memory evidence review trail:

```python
from src.mintra_agent import MINTRAAgent

review = {
    "review_id": "review-001",
    "evidence_id": "source-001",
    "reviewer_id": "operator-identifier",
    "reviewed_at": "2026-12-25T10:00:00+07:00",
    "review_status": "REFERENCE_CHECKED",
    "review_note": "Reference ID exists in the supplied evidence catalog.",
}
trail = MINTRAAgent.append_evidence_review_trail([], [review])
check = MINTRAAgent.verify_evidence_review_trail(trail["entries"])
print(check)
```

Each entry includes a sequence number, previous-entry hash, and SHA-256 digest of canonical JSON content. Verification checks the entry content, sequence, and chain links. Supported review statuses are `REFERENCE_CHECKED`, `SOURCE_CHECK_REQUIRED`, `SOURCE_UNAVAILABLE`, `DISPUTED`, and `NOT_ASSESSED`. Timestamps must be ISO-8601 with a timezone.

The trail is returned in memory only; no file or GitHub snapshot is written. Hash chaining can reveal changes relative to a trusted prior digest, but does not authenticate reviewer identity, prove source authenticity, or prevent an attacker from recomputing the entire chain. Durable append-only storage and external anchoring require a separately authorized system.


### MINTRA claim-to-evidence traceability

The existing MINTRA agent can build a deterministic traceability report from an evidence consensus report and an optional verified evidence review trail. It links each claim to its observations, catalog evidence identifiers, and matching review entries. Unknown evidence references and review records without a claim reference remain visible.

Traceability status describes the completeness of identifier paths only. A review entry is not independently authenticated, a source URI is not proof of authenticity, and the report does not decide whether evidence logically supports a proposition. The operation is in-memory and read-only; it does not fetch sources, persist snapshots, invoke a provider, or perform external actions.


### MINTRA Evidence Gap Analysis

`MINTRAAgent.build_evidence_gap_analysis()` consumes the existing claim traceability report and identifies observable reference-path gaps: claims with no evidence path, unknown evidence IDs, catalog records without source URIs, and evidence without review records. Operators may optionally supply `required_evidence_ids_by_claim`; those requirements are labeled as operator-supplied and are never inferred by MINTRA.

Gap records are not truth judgments, evidence-quality scores, or assertions that a particular source is scientifically or legally required. The analysis is deterministic, in-memory, and read-only. It does not fetch URLs, invoke a provider, persist data, or execute external actions.


### MINTRA Autonomous Review Planner

`MINTRAAgent.build_autonomous_review_plan()` converts the existing evidence-gap analysis records into a deterministic, prioritized review queue. It maps known gap types to bounded review instructions, preserves unknown types for manual review, and consolidates identical records without silently dropping their occurrence count.

“Autonomous” refers only to organizing supplied records. Tasks remain `NOT_EXECUTED` and `UNASSIGNED`, require owner approval, and are never sent to an executor. Priority is review ordering, not a risk or confidence score. The planner is in-memory and read-only; it does not fetch sources, invoke a provider, persist a queue, or perform external actions.


### MINTRA scoped external-action authority evaluation

The existing MINTRAAgent.evaluate_external_action_authority() evaluates a structured action request against an explicit owner-authority policy and adapter capability declaration. An owner may grant all named system scopes with authorized_scopes=["*"] and allowed_action_types=["*"]; this does not mean every connected service is actually available.

The evaluator checks active owner authority, scope, action type, adapter connection and declared permissions, adapter-supported action types, and an idempotency key for writes. External communication, financial transactions, irreversible deletion, deployment, security-permission changes, high/critical impact, and non-reversible actions require approval bound to the exact canonical request digest. A broad grant cannot bypass this gate.

The method returns a deterministic decision record only. Even ALLOW_AUTONOMOUS_EXECUTION means eligible for a separately implemented executor; it does not execute the action, connect a service, persist an audit log, or prove the adapter's permission declaration. No credentials or service tokens are stored in this module.


### MINTRA adapter-authority-audit circuit

The existing MINTRA agent now composes three boundaries in evaluate_registered_action(): an explicit caller-supplied adapter registry, the existing external-action authority evaluator, and a separate append-only-style action audit hash chain. Registry entries require an adapter_id, CONNECTED status, enabled=true, permission_verified=true, and supported_action_types for an action to pass the adapter gate.

The action audit chain records both allowed and blocked/pending decisions, preserving the request digest, adapter ID, decision record, timestamp, sequence, and previous-entry hash. It is separate from the Evidence Review Trail because action authorization is not an evidence review. The trail is returned in memory and must be persisted by a separately authorized storage integration.

This is a policy-and-audit circuit only. It does not call adapters, send messages, modify remote data, or execute actions. Adapter declarations are not independently authenticated; a real executor, live permission audit, and durable append-only audit storage remain separate integrations.


### MINTRA injected execution gateway

`MINTRAAgent.execute_registered_action()` connects the existing authority evaluator and action audit chain to an injected runtime adapter. The host must supply both an explicit registry record and an adapter instance implementing `inspect()` and `execute()`. Inspection must be read-only and report the adapter's own identity, connection state, permission state, and supported action types. The gateway intersects live capabilities with the configured allowlist before policy evaluation.

Only `ALLOW_AUTONOMOUS_EXECUTION` or `ALLOW_AFTER_ACTION_SPECIFIC_APPROVAL` reaches the adapter. Protected actions remain blocked until approval is bound to the exact request digest. The gateway calls the adapter once, never retries automatically, and records a second audit event containing only a result digest and bounded status metadata. Raw adapter output is not written into the audit chain.

No concrete provider adapter, credential, token, or service connection is bundled. A host integration must implement the protocol using its own authorized connector. Adapter exceptions and reported failures can follow partial remote side effects; reconcile the target service before retrying. The audit chain remains in memory and requires a separately authorized durable store.


## MINTRA idempotency replay guard

- `MINTRAAgent.execute_registered_action()` now checks the supplied, hash-chain-verified action audit history before inspecting or dispatching an adapter.
- A previously seen action ID is blocked. A previously seen idempotency key is blocked within the same adapter scope, including when the request payload or action ID changes.
- Audit entries store only SHA-256 digests of idempotency keys; raw keys are not copied into the audit chain.
- A blocked replay is recorded as `IDEMPOTENCY_REPLAY_BLOCKED` and never reaches the adapter.
- This is an in-memory sequential replay guard only. It does not prevent concurrent races, survive process restarts, or establish exactly-once execution.
- Production enforcement requires a durable, atomic idempotency reservation (for example, a database unique constraint) and, where supported, reuse of the same key at the provider boundary. An unknown outcome remains subject to reconciliation, not blind retry.


## MINTRA durable execution ledger

- `src/mintra_execution_ledger.py` provides an explicitly injected standard-library SQLite ledger. The host initializes it with `SqliteExecutionLedger(database_path)`; MINTRA does not open a database unless the host passes this object to `execute_registered_action(..., execution_ledger=ledger)`.
- The gateway atomically reserves an action ID and adapter-scoped idempotency-key digest before dispatch, then appends an execution outcome after the adapter returns.
- SQLite `BEGIN IMMEDIATE` and unique partial indexes enforce reservations across processes sharing the same local database file. Database triggers reject UPDATE and DELETE of ledger events.
- Only identifiers, SHA-256 digests, timestamps, bounded statuses and error types are stored. Raw idempotency keys and adapter result payloads are not stored.
- A reservation without an outcome after a crash remains unresolved and blocks replay. Reconcile the target service before any separately authorized recovery.
- SQLite is a single-host/local-file option, not a distributed multi-host ledger. Multi-host production requires a shared transactional database implementing equivalent atomic reservation semantics.
- Reservation failure blocks dispatch. Outcome-write failure after dispatch returns `OUTCOME_PERSISTENCE_FAILED_RECONCILIATION_REQUIRED`; never blindly retry.


### MINTRA execution reconciliation review

The existing durable execution ledger now exposes reservations that have no execution outcome. `MINTRAAgent.review_pending_execution_reconciliation()` presents these records as a read-only human-review queue. An operator may append a reconciliation disposition (`REMOTE_EFFECT_CONFIRMED`, `NO_REMOTE_EFFECT_CONFIRMED`, or `UNRESOLVED`) with a SHA-256 digest of the evidence reference. The disposition is an operator declaration, not independent verification. Reconciliation events have separate append-only storage and UPDATE/DELETE guards. No target service is inspected, no action is retried, and no retry is authorized by this workflow.


### MINTRA evidence-bound recovery proposal

The durable execution ledger now stores non-executable recovery proposals in a separate append-only table. `MINTRAAgent.build_recovery_proposal()` hashes operator-supplied evidence bytes, requires an exact matching action/request reservation and a latest `NO_REMOTE_EFFECT_CONFIRMED` reconciliation declaration, and records a proposal only when the supplied target-state assessment is `NO_REMOTE_EFFECT_OBSERVED`. The evidence bytes are not retained. The source URI is not fetched or authenticated; the digest identifies the supplied bytes only. Each proposal remains `PROPOSED`, requires separate owner approval bound to the exact request SHA-256, and has `retry_authorized=false` and `execution_enabled=false`. No retry, adapter dispatch, source retrieval, or external action is implemented.


## MINTRA append-only recovery owner-decision ledger

- The existing SQLite execution ledger now appends owner decision events against one exact recovery proposal, action ID, and request SHA-256.
- Decisions are categorical: `APPROVE`, `REJECT`, or `REVOKE`; approvals require an explicit expiry timestamp and revocation requires a latest approval event.
- Decision records include an asserted owner ID, a SHA-256 digest for the authorization reference, decision time, expiry, and ledger-recorded time.
- The latest decision can be reviewed as `NOT_REVIEWED`, `APPROVE`, `REJECT`, `REVOKE`, or `EXPIRED`; review is read-only.
- UPDATE/DELETE triggers preserve append-only history. The approval is bound to `RECOVERY_OF_ORIGINAL_ACTION` and cannot be reused for a different proposal or request digest.
- Owner identity and authorization-reference authenticity are not verified by this module; supplied IDs and digests are declarations/references only.
- Even a current `APPROVE` event always reports `retry_authorized=false` and `execution_enabled=false`. No adapter dispatch, retry, external action, merge, or deployment is implemented.
- SQLite remains a single-host durable ledger, not a distributed multi-host approval service.


## MINTRA injected owner-authorization verification boundary

- `MINTRAAgent.record_verified_recovery_owner_decision()` requires an explicitly injected verifier and opaque authorization evidence.
- The verifier must confirm the exact proposal ID, action ID, request SHA-256, principal, decision, approval scope, authorization-reference digest, and expiry before the decision is appended.
- A missing, negative, or malformed verifier response fails closed; mismatched claims are rejected.
- The authorization evidence itself is not persisted. The existing append-only owner-decision ledger remains the durable record.
- The verifier is a host trust boundary. Production assurance requires a separately reviewed implementation with cryptographic signature validation, trusted issuer/audience, key rotation, revocation, expiry, and secure key custody.
- Tests use a synthetic verifier fixture only; they do not demonstrate production authentication.
- Verified approval still does not authorize retry, adapter dispatch, or execution. No concrete identity provider, credentials, network client, external action, merge, or deployment is included.
