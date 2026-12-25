# NEBULA Self-Knowledge Engine

## Mission
Build an evidence-first, read-only inventory, static dependency map, static declaration catalog, allowlist-only repository relationship inventory, and MINTRA AI orchestration core.

## Identity
- Project: NEBULA Self-Knowledge
- Project ID: NS-NEBULA-SELF-KNOWLEDGE-001
- Core: OCTOPUS CORE
- AI partners: GP × MINTRA (equal collaborators with distinct roles)
- MINTRA role: AI orchestration and transaction coordination
- Upstream context: NS-NEBULA-AUTO-CORE-001
- Default operating mode: PUBLIC_READ_ONLY

## Current circuit
1. Scan an explicitly supplied local directory.
2. Read file bytes and calculate SHA-256 from those exact bytes.
3. Append unseen (path, digest) observations to JSONL.
4. Extract Python imports and syntactic function/class declarations using AST without importing or executing target code.
5. Build a conservative static dependency map by matching import names to Python paths already present in the registry.
6. Build a static declaration catalog from scanner-observed declarations; every entry remains unvalidated and is not treated as an executable capability.
7. Build repository inventory only from a local, explicit repository allowlist.
8. Preserve only relationship edges explicitly declared in that manifest, with evidence IDs and controlled status labels.
9. MINTRA validates request/evidence contracts, classifies evidence status, and routes generation only through an explicitly injected model-provider interface.
10. Append one dependency-map, declaration-catalog, or repository-inventory snapshot per unique exact source-file SHA-256.

## MINTRA contract
- Source: `src/mintra_agent.py`; identity manifest: `src/mintra_identity.json`.
- GP and MINTRA are equal collaborators; MINTRA's declared software role is orchestration and transaction coordination.
- The module is an orchestration shell, not a language model.
- No provider is configured by default. Without an injected provider, the result is `MODEL_NOT_CONFIGURED`; no answer is fabricated.
- Provider-generated output is labeled `MODEL_OUTPUT_REQUIRES_EVIDENCE_REVIEW`.
- Evidence items require an ID, a recognized evidence status, and a non-empty summary.
- No tool execution, network access, credential access, or external action is performed.
- Requested actions remain unexecuted and require a separately implemented adapter and explicit owner approval.
- Persistent memory and independent agency are not implemented or claimed.

## MINTRA intelligence orchestration

- MINTRAAgent.inspect_repository() consumes already-loaded code-registry records and an optional explicit repository allowlist.
- It reuses build_dependency_map, build_capability_catalog, and build_repository_inventory; it does not create replacement analysis engines.
- The report preserves source path and source SHA-256 references supplied by the registry.
- Unresolved and ambiguous imports remain STATIC_ANALYSIS_ONLY; declaration entries remain unvalidated and callable_verified=false.
- Repository relationship edges remain explicit allowlist declarations; evidence references are not independently verified and ownership is not inferred.
- The method is in-memory only: no filesystem reads/writes, network, GitHub API, code execution, snapshot append, merge, or deployment.
- Output schema: nebula.mintra_intelligence_report/1.

## MINTRA review planner
- `MINTRAAgent.build_review_plan()` converts `nebula.mintra_intelligence_report/1` findings into a deterministic review queue.
- Priorities are conservative review ordering, not risk probabilities or scientific scores.
- Unknown finding types become high-priority manual-review tasks; they are never silently dropped.
- Task and plan identifiers are SHA-256 hashes of canonical task data and are not authenticity proofs.
- Every task remains `NOT_EXECUTED` with `owner_approval_required=true`.
- `execution_enabled=false`; the planner does not persist, assign, send, or execute tasks and performs no external action.

## Repository intelligence contract
- Input: local JSONL manifest supplied by the operator.
- Each repository must have a valid owner/name identifier, `allowlisted=true`, and `access=READ_ONLY`.
- Each relationship target must also be in the allowlist.
- Each relationship requires a type, a status, and one or more evidence IDs.
- Supported relationship statuses: `VERIFIED`, `COMPANY_REPORTED`, `HISTORICAL_LINK`, `UNVERIFIED_CLAIM`.
- The module does not infer relationships from similar names, shared words, owners, or repository metadata.
- Evidence IDs are references only; they are not independently validated source documents.
- The `VERIFIED` label is a manifest assertion, not an independent verification performed by this module.
- Repository access policy is declared in the manifest; live GitHub permissions are not audited.

## Evidence semantics
- SOURCE_VERIFIED: the local scanner directly observed file bytes and calculated the digest.
- STATIC_ANALYSIS_ONLY: a relationship or declaration was derived from syntax and registry observations; it is not runtime proof.
- UNVALIDATED_STATIC_DECLARATION: a function or class declaration was observed, but export status, callability, permissions, and behavior are not verified.
- ALLOWLIST_DECLARATION_ONLY: repository identity and read-only policy are declarations in the local manifest, not a live remote audit.
- DECLARED_EVIDENCE_REFERENCE_ONLY: a relationship and its evidence IDs were explicitly listed; evidence content was not independently checked.
- SOURCE_UNVERIFIED: a claim or reference has not been checked against source bytes.
- SYNTHETIC_FIXTURE: test-only data created by tests.
- SIMULATION_ASSUMPTION: an explicitly declared simulation assumption.
- NOT_AVAILABLE: evidence required for a conclusion is absent.
- MODEL_OUTPUT_REQUIRES_EVIDENCE_REVIEW: text generated by an injected provider; not source verification.

A file hash proves identity of the bytes scanned; it does not prove authorship, safety, correctness, or remote GitHub state. A static declaration is not proof of a working API, plugin, service, or callable capability.

## Run
```bash
python -m unittest discover -s tests -v
python -m src.nebula_self_knowledge scan /absolute/path/to/repository --registry /absolute/path/outside/repository/code_registry.jsonl
python -m src.dependency_mapper /absolute/path/to/code_registry.jsonl --output /absolute/path/to/dependency_map.jsonl
python -m src.capability_mapper /absolute/path/to/code_registry.jsonl --output /absolute/path/to/capability_catalog.jsonl
python -m src.repository_intelligence /absolute/path/to/repository_allowlist.jsonl --output /absolute/path/to/repository_inventory.jsonl
```

## Boundaries
- No remote repository enumeration, GitHub API calls, or cloning is implemented.
- No network, credential, secret, or provider access by default.
- No discovered code, function, class, or decorator is executed.
- No dependency is installed or resolved against package registries.
- No runtime call graph, API contract, permission, or safety claim is inferred.
- No ownership or affiliation is inferred from names or metadata.
- No merge, deployment, or automatic repository mutation.
- GitHub Actions runs only the unit-test suite.
- Code registry, dependency map, capability catalog, and repository inventory are append-only JSONL snapshots.


## MINTRA integrated repository review flow

- `MINTRAAgent.run_repository_review()` composes the existing `inspect_repository()` and `build_review_plan()` methods in sequence.
- The workflow output schema is `nebula.mintra_repository_review/1` and includes both original outputs without replacing their evidence semantics.
- Workflow ID is a deterministic SHA-256 identifier derived from the intelligence schema, review-plan ID, and source-record count; it is not an authenticity proof.
- The orchestration remains in-memory and read-only: `provider_invoked=false`, `execution_enabled=false`, `external_actions_executed=false`, and `snapshots_written=false`.
- Review tasks remain `NOT_EXECUTED` and require owner approval before any separately authorized executor can act.


## MINTRA provider evidence review

- Injected providers may return plain text (legacy contract) or `MintraProviderOutput` with provider/model metadata and cited evidence IDs.
- Structured output is checked against the evidence IDs supplied in the current request; unknown references are explicitly flagged.
- Provider metadata is declared by the adapter and is not independently attested.
- A matching evidence ID proves only that the identifier exists in the request input. It does not prove authenticity, source support, or claim correctness; source verification remains `NOT_PERFORMED`.
- Plain-text output remains supported but is marked `NOT_PROVIDED_BY_PROVIDER` for machine-checkable references.
- No provider implementation, credentials, network transport, provider selection, persistence, or external action is introduced.


## MINTRA Evidence Consensus Engine

- `MINTRAAgent.build_evidence_consensus()` reconciles supplied structured observations against an explicit `EvidenceItem` catalog.
- Observation positions are limited to `SUPPORTS`, `CONTRADICTS`, and `MENTIONS`; claim IDs must map to one exact proposition per run.
- Unknown evidence IDs are retained as unknown and do not contribute to directional evidence groups.
- Conflicting directions are surfaced as `CONFLICTING_EVIDENCE_DIRECTIONS`; the engine does not decide truth or choose a winning source.
- Evidence statuses and source URIs are preserved without numeric confidence scoring or evidence weighting.
- Consensus IDs are deterministic content identifiers, not authenticity proofs.
- The workflow is in-memory and read-only; it invokes no provider, network, filesystem, persistence, or external action.


## MINTRA evidence coverage audit

- build_evidence_consensus() additionally emits an evidence_coverage traceability section.
- It lists unused catalog evidence, unknown references, evidence without a source URI, and evidence reused across multiple claims.
- Each catalog item records the claim IDs and observation directions that reference it.
- These are review cues only: URI presence is not source verification; unused or reused evidence is not automatically invalid.
- No URL fetching, evidence weighting, confidence scoring, truth determination, persistence, or external action is introduced.


## MINTRA Evidence Review Trail

- `append_evidence_review_trail()` extends a supplied trail with structured review entries; prior entries are copied and retained in order.
- Each entry contains a sequence number, previous-entry SHA-256 link, and SHA-256 digest over canonical JSON content.
- `verify_evidence_review_trail()` checks schema, sequence, unique review IDs, entry digests, and chain continuity.
- Review outcomes are explicit categorical labels; no confidence score or source-truth verdict is produced.
- Timestamps must be ISO-8601 and timezone-aware.
- The trail is in-memory only. No file, JSONL snapshot, GitHub write, provider, network, or external action is invoked.
- Hash chaining is not reviewer authentication or source verification. Without a trusted external anchor, a fully recomputed chain cannot prove that prior history was not replaced.


## MINTRA claim-to-evidence traceability

- `MINTRAAgent.build_claim_traceability()` composes the existing evidence consensus output with an optional evidence review trail.
- It maps claim IDs to observation IDs, evidence catalog IDs, and matching review-trail entries while preserving unknown references.
- It flags review-trail evidence that is not referenced by any claim in the supplied consensus report.
- Traceability statuses describe reference-path coverage only; they are not truth, quality, authenticity, or confidence judgments.
- The supplied review trail must pass the existing hash-chain verifier. This still does not authenticate reviewer identity or anchor historical integrity externally.
- The report is deterministic, in-memory, and read-only; no URL fetching, persistence, provider invocation, network, merge, deployment, or external action is performed.


## MINTRA Evidence Gap Analysis

- `MINTRAAgent.build_evidence_gap_analysis()` consumes the existing `nebula.mintra_claim_traceability/1` report.
- It identifies no-reference claims, unknown evidence IDs, missing catalog source URIs, and evidence IDs without review records.
- Optional required evidence IDs must be explicitly supplied by the operator in `required_evidence_ids_by_claim`; MINTRA does not invent evidence requirements.
- Requirements referring to claim IDs absent from the traceability report remain visible as unmatched requirements.
- Gap categories describe reference-path completeness only; they are not truth, confidence, source-quality, scientific-necessity, or legal-necessity judgments.
- The report is deterministic and in-memory. No network, URL fetching, provider, persistence, filesystem write, or external action is performed.


## MINTRA Autonomous Review Planner

- `MINTRAAgent.build_autonomous_review_plan()` consumes the existing `nebula.mintra_evidence_gap_analysis/1` output.
- Known gap categories map to explicit review instructions; unknown categories are preserved as high-priority manual-review tasks.
- Identical gap records are consolidated with an occurrence count; task ordering and content identifiers are deterministic.
- Priority represents review order only, not risk, truth, evidence quality, or confidence.
- Every task remains `NOT_EXECUTED` and `UNASSIGNED`, with `owner_approval_required=true`.
- The planner performs no source retrieval, provider invocation, persistence, network, assignment, merge, deployment, or external action.
- “Autonomous” describes plan construction only; it does not grant independent authority to execute tasks.


## MINTRA scoped external-action authority

- MINTRAAgent.evaluate_external_action_authority() evaluates an action request against an explicit owner-authority policy and adapter capability declaration.
- A broad grant can express all system scopes (authorized_scopes=["*"]) and action classes (allowed_action_types=["*"]); it does not create service connections or credentials.
- The evaluator checks grant status, scope, action type, adapter connection, declared permission, supported action types, and write idempotency keys.
- External communication, financial transactions, irreversible deletion, deployment, security-permission changes, high/critical impact, and non-reversible actions require action-specific approval bound to the exact request digest.
- The output is a policy decision record only. ALLOW_AUTONOMOUS_EXECUTION means eligible for a separately implemented executor; no action is executed here.
- Adapter permission declarations are not independently audited by this module. Decision hashes are deterministic identifiers, not authenticity proofs or durable audit anchors.
- No credentials, service tokens, network clients, persistent audit storage, merge, or deployment are added.


## MINTRA adapter-authority-audit circuit

- `MINTRAAgent.evaluate_registered_action()` joins the explicit adapter registry input, existing `evaluate_external_action_authority()`, and a dedicated action audit chain.
- An adapter must be uniquely registered, enabled, declared `CONNECTED`, permission-verified, and list the requested action type as supported.
- Missing, disabled, unsupported, or unverified adapters are blocked by the existing authority evaluator.
- Every evaluated decision, including blocked and approval-required decisions, is recorded in the separate `nebula.mintra_action_audit_trail/1` chain.
- `verify_action_audit_trail()` checks sequence, unique audit IDs, canonical entry hashes, and previous-entry links.
- The action audit trail remains separate from the Evidence Review Trail; action authorization is not an evidence review.
- The registry is supplied by the caller and is not a live service inventory or independent permission audit.
- Results remain in memory. No adapter invocation, network request, remote write, message send, financial transaction, deployment, or durable audit persistence occurs.
- Hash chaining is not reviewer authentication or external anchoring; a trusted external anchor and durable append-only store remain future integrations.


## MINTRA injected execution gateway

- `MintraActionAdapter` defines a host-injected runtime contract: side-effect-free `inspect()` and single-call `execute(action_request=...)`.
- `MINTRAAgent.execute_registered_action()` intersects configured registry permissions with live adapter identity, connection, permission, and supported-action declarations.
- The existing external-action authority gate runs before dispatch. Only the two explicit ALLOW decisions reach the adapter; financial, communication, deployment, irreversible-delete, security, high-impact, and non-reversible actions still require exact-request approval.
- The gateway never retries automatically. It records a pre-dispatch decision and a post-dispatch outcome event in the existing action audit chain. Only a digest and bounded status metadata are stored, not raw adapter output.
- Adapter exceptions and reported failures are marked as possible partial effects; callers must reconcile the target service before retrying.
- No concrete Gmail, Slack, GitHub, payment, or other provider adapter, credentials, tokens, or live connections are bundled. Host applications must inject separately authorized adapter implementations.
- The adapter registry and live capability response are still declarations from the adapter boundary, not independent provider attestation.
- Audit output remains in-memory; durable append-only persistence and external anchoring are not implemented.


## MINTRA idempotency and replay protection

- Before adapter inspection or execution, `execute_registered_action()` verifies the supplied action-audit chain and searches for a previously used action ID or adapter-scoped idempotency-key digest.
- Replays are blocked before dispatch and recorded as `IDEMPOTENCY_REPLAY_BLOCKED`; only the SHA-256 digest is stored, never the raw key.
- Reusing a key for a different action or payload under the same adapter is blocked.
- The guard is sequential and in-memory. It is not atomic across concurrent workers and does not survive process restarts.
- Production use requires durable atomic reservation/uniqueness at the execution boundary and provider-supported idempotency where available. A timeout or unknown outcome must be reconciled before a new operation is authorized.


## MINTRA durable execution ledger

- `execute_registered_action()` accepts an optional explicitly injected `SqliteExecutionLedger`.
- The ledger commits an atomic reservation before adapter dispatch and appends an outcome event after the adapter returns.
- SQLite transaction locking and unique indexes prevent duplicate action IDs and adapter-scoped idempotency-key digests across processes sharing one local database file.
- UPDATE and DELETE triggers enforce append-only event rows. Raw idempotency keys and raw adapter responses are not stored.
- A reservation without a matching outcome remains unresolved and blocks replay. It requires target-service reconciliation before recovery.
- This SQLite implementation is durable on one host, not a distributed multi-host service. Multi-host deployments need a shared transactional database with equivalent uniqueness and atomicity.
- The gateway fails closed if reservation persistence is unavailable. Failure to persist an outcome after dispatch is surfaced as reconciliation-required.


## MINTRA durable execution reconciliation review

- The existing SQLite ledger exposes reservations with no matching execution outcome through a read-only pending-reconciliation query.
- `MINTRAAgent.review_pending_execution_reconciliation()` reports pending records, latest operator disposition, and explicit `retry_authorized=false` / `execution_enabled=false` boundaries.
- Operator reconciliation dispositions are appended separately as `REMOTE_EFFECT_CONFIRMED`, `NO_REMOTE_EFFECT_CONFIRMED`, or `UNRESOLVED`; each record stores an evidence-reference SHA-256 digest, not the raw reference.
- Reconciliation records have UPDATE/DELETE triggers. They require a matching reservation and are rejected after an execution outcome exists.
- A disposition is an operator-supplied declaration, not independent verification. It does not prove remote state, authorize retry, inspect a target service, or trigger an external action.
- Any recovery remains a separate action-specific decision requiring target-service evidence and owner approval. No automatic retry, merge, or deployment is implemented.


## MINTRA evidence-bound recovery proposal

- `MINTRAAgent.build_recovery_proposal()` hashes the exact evidence bytes supplied by the caller and passes only the digest and source reference to the durable ledger; raw evidence content is not retained.
- Proposal persistence requires an exact action ID + request SHA-256 reservation, no recorded execution outcome, and the latest operator reconciliation disposition `NO_REMOTE_EFFECT_CONFIRMED`.
- The target-state assessment must be `NO_REMOTE_EFFECT_OBSERVED`; unknown or observed remote effects cannot produce a recovery proposal.
- Proposals are stored in a separate SQLite table with UPDATE/DELETE triggers and are append-only.
- Each proposal is `PROPOSED`, requires separate owner approval bound to the exact request digest, and always reports `retry_authorized=false` and `execution_enabled=false`.
- The evidence source URI is a supplied reference and is not fetched or authenticated. A SHA-256 digest identifies the supplied bytes; it does not prove authorship, completeness, authenticity, or truth.
- `NO_REMOTE_EFFECT_CONFIRMED` and `NO_REMOTE_EFFECT_OBSERVED` remain operator declarations/assessments, not independent provider verification.
- No retry, adapter dispatch, source retrieval, approval execution, merge, or deployment is implemented by this workflow.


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
