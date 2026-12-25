"""Connect MINTRA's reviewed source learning to its existing external-first search hub.

This coordinator does not create adapters or connect providers. A host must
supply the source catalog, bind the selected catalog source to the configured
external adapter, and pass the existing hub's authorization gates.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Sequence

from src.mintra_circuit_hub import MintraCircuitHub
from src.mintra_search_source_learning import (
    MintraSearchSourceLearning,
    SearchAccessPlan,
)


@dataclass(frozen=True)
class MintraSearchLearningLoopResult:
    schema: str
    status: str
    access_plan: dict
    selected_source_id: str | None
    adapter_binding_source_id: str | None
    search_result: object | None
    search_executed: bool
    external_actions_executed: bool
    limitations: tuple[str, ...]

    def to_dict(self) -> dict:
        return asdict(self)


class MintraSearchLearningLoop:
    """Join source-access learning and the existing shared-agent search circuit.

    The adapter binding is an explicit host declaration, not cryptographic
    proof of provider identity. Existing external-first search permissions
    remain mandatory and are passed through without modification.
    """

    def __init__(
        self,
        hub: MintraCircuitHub,
        source_learning: MintraSearchSourceLearning,
    ) -> None:
        if not isinstance(hub, MintraCircuitHub):
            raise TypeError("hub must be an existing MintraCircuitHub")
        if not isinstance(source_learning, MintraSearchSourceLearning):
            raise TypeError("source_learning must be MintraSearchSourceLearning")
        if source_learning.agent is not hub.agent:
            raise ValueError("search learning and circuit hub must share the exact MINTRAAgent")
        if hub.search_circuit is None:
            raise ValueError("the hub must have an explicitly configured external-first search circuit")
        self.hub = hub
        self.source_learning = source_learning

    def inspect(self) -> dict:
        wiring = self.hub.inspect()
        return {
            "schema": "nebula.mintra_search_learning_loop_inspection/1",
            "shared_agent_instance_verified": self.source_learning.agent is self.hub.agent,
            "search_circuit_configured": self.hub.search_circuit is not None,
            "connected_circuits": wiring.connected_circuits,
            "unavailable_circuits": wiring.unavailable_circuits,
            "provider_probed": False,
            "external_actions_executed": False,
            "limitations": [
                "Inspection checks object wiring only; it does not test provider reachability or credentials.",
                "Catalog declarations and host adapter bindings are not independently authenticated.",
            ],
        }

    def discover(
        self,
        catalog: Sequence[dict],
        *,
        required_capabilities: Sequence[str] = ("WEB_SEARCH",),
    ) -> SearchAccessPlan:
        """Rank only host-supplied source manifests; no endpoint is contacted."""
        return self.source_learning.discover(
            catalog, required_capabilities=required_capabilities
        )

    def search(
        self,
        plan: SearchAccessPlan | dict,
        *,
        selected_source_id: str,
        adapter_binding_source_id: str,
        query: str,
        searched_at: str,
        external_search_enabled: bool = False,
        external_search_authorized: bool = False,
        internal_search_enabled: bool = False,
        internal_search_authorized: bool = False,
        limit: int = 5,
        requested_action: str | None = None,
    ) -> MintraSearchLearningLoopResult:
        """Search only after a ready candidate is explicitly selected and host-bound."""
        plan_data = plan.to_dict() if isinstance(plan, SearchAccessPlan) else plan
        if not isinstance(plan_data, dict) or plan_data.get("schema") != "nebula.mintra_search_access_plan/1":
            raise ValueError("unsupported MINTRA search access plan")
        if not isinstance(selected_source_id, str) or not selected_source_id.strip():
            raise ValueError("selected_source_id is required")
        if adapter_binding_source_id != selected_source_id:
            raise PermissionError("selected source does not match the host-declared external adapter binding")

        matches = [
            item for item in plan_data.get("candidates", [])
            if isinstance(item, dict) and item.get("source_id") == selected_source_id
        ]
        if len(matches) != 1:
            raise ValueError("selected_source_id must identify exactly one candidate")
        candidate = matches[0]
        if candidate.get("readiness") != "READY_FOR_EXPLICIT_HOST_CONNECTION" or candidate.get("blockers") != []:
            return MintraSearchLearningLoopResult(
                schema="nebula.mintra_search_learning_loop/1",
                status="BLOCKED_SOURCE_NOT_READY",
                access_plan=plan_data,
                selected_source_id=selected_source_id,
                adapter_binding_source_id=adapter_binding_source_id,
                search_result=None,
                search_executed=False,
                external_actions_executed=False,
                limitations=("Source terms, owner enablement, and host adapter readiness must be reviewed before search.",),
            )

        # The existing circuit enforces both external and internal authorization
        # and always invokes external search before internal search.
        result = self.hub.search(
            query,
            searched_at=searched_at,
            limit=limit,
            external_search_enabled=external_search_enabled,
            external_search_authorized=external_search_authorized,
            internal_search_enabled=internal_search_enabled,
            internal_search_authorized=internal_search_authorized,
            requested_action=requested_action,
        )
        return MintraSearchLearningLoopResult(
            schema="nebula.mintra_search_learning_loop/1",
            status="SEARCH_COMPLETED" if result.external_status == "COMPLETED" else "EXTERNAL_FAILED_INTERNAL_COMPLETED",
            access_plan=plan_data,
            selected_source_id=selected_source_id,
            adapter_binding_source_id=adapter_binding_source_id,
            search_result=result,
            search_executed=True,
            external_actions_executed=False,
            limitations=(
                "Adapter binding is a host assertion and does not independently authenticate the provider.",
                "Search results remain SOURCE_UNVERIFIED until separately verified against their original sources.",
                "Search is not a reviewed learning event; only the explicit reviewer method below writes feedback.",
                "No adapter, credentials, owner settings, or provider configuration are changed.",
            ),
        )

    def record_reviewed_outcome(
        self,
        plan: SearchAccessPlan | dict,
        **review: object,
    ) -> dict:
        """Append a separately reviewed outcome; never learn automatically from search hits."""
        return self.source_learning.record_reviewed_outcome(plan, **review)
