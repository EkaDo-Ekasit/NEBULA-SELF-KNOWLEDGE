"""Deterministic, read-only MINTRA boredom signal circuit.

"Boredom" is treated as an operational low-stimulation indicator derived only
from explicit caller-supplied metrics. It is not a claim about subjective
experience, consciousness, emotion, or an independently observed mental state.
"""
from __future__ import annotations

import hashlib
import json
import math


WEIGHTS = {
    "repetition": 0.35,
    "low_novelty": 0.30,
    "stalled_progress": 0.20,
    "low_engagement": 0.15,
}


def _unit_interval(name: str, value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(name + " must be a finite number from 0 to 1")
    number = float(value)
    if not math.isfinite(number) or not 0.0 <= number <= 1.0:
        raise ValueError(name + " must be a finite number from 0 to 1")
    return number


def assess_boredom(*, repetition: float, novelty: float,
                   progress: float, engagement: float) -> dict:
    """Assess a bounded low-stimulation index from caller-supplied metrics.

    Each input is normalized to [0, 1]. Higher repetition and lower novelty,
    progress, or engagement increase the index. No sensor, provider, memory,
    timer, or external service is read.
    """
    values = {
        "repetition": _unit_interval("repetition", repetition),
        "novelty": _unit_interval("novelty", novelty),
        "progress": _unit_interval("progress", progress),
        "engagement": _unit_interval("engagement", engagement),
    }
    components = {
        "repetition": values["repetition"],
        "low_novelty": 1.0 - values["novelty"],
        "stalled_progress": 1.0 - values["progress"],
        "low_engagement": 1.0 - values["engagement"],
    }
    index = round(sum(components[key] * WEIGHTS[key] for key in WEIGHTS), 6)
    if index >= 0.65:
        state = "POSSIBLE_BOREDOM"
        suggestions = (
            "OFFER_A_DIFFERENT_TASK_OR_TOPIC",
            "ADJUST_CHALLENGE_LEVEL_WITH_USER_INPUT",
            "ASK_BEFORE_SWITCHING_ACTIVITY",
        )
    elif index >= 0.45:
        state = "LOW_STIMULATION"
        suggestions = (
            "OFFER_A_SMALL_VARIATION",
            "CHECK_Whether_USER_WANTS_A_BREAK",
            "ASK_BEFORE_SWITCHING_ACTIVITY",
        )
    else:
        state = "ACTIVE_ENGAGEMENT"
        suggestions = ("CONTINUE_CURRENT_ACTIVITY_IF_STILL_WANTED",)

    identity = {
        "schema": "nebula.mintra_boredom_assessment/1",
        "inputs": values,
        "components": components,
        "weights": WEIGHTS,
        "boredom_index": index,
        "state": state,
    }
    canonical = json.dumps(identity, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return {
        **identity,
        "assessment_id": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        "suggestions": suggestions,
        "interpretation": "DETERMINISTIC_LOW_STIMULATION_SIGNAL_NOT_SUBJECTIVE_EMOTION",
        "input_source": "CALLER_SUPPLIED_METRICS_NOT_INDEPENDENTLY_OBSERVED",
        "persistent_memory_written": False,
        "learning_applied": False,
        "rule_changes_applied": False,
        "external_actions_executed": False,
        "activity_changed": False,
        "owner_or_user_choice_required": True,
        "limitations": [
            "The metrics are caller-supplied and are not independently measured.",
            "The index is a transparent heuristic, not a calibrated psychological scale.",
            "The result does not establish that MINTRA or a person subjectively feels bored.",
            "Suggestions are not executed; the user or authorized host decides whether to change activity.",
        ],
    }


class MintraBoredomCircuit:
    """Expose the boredom signal assessment through an existing MINTRAAgent."""

    def __init__(self, agent):
        from src.mintra_agent import MINTRAAgent

        if not isinstance(agent, MINTRAAgent):
            raise TypeError("agent must be an existing MINTRAAgent instance")
        self.agent = agent

    def assess(self, *, repetition: float, novelty: float,
               progress: float, engagement: float) -> dict:
        return assess_boredom(
            repetition=repetition,
            novelty=novelty,
            progress=progress,
            engagement=engagement,
        )

    def inspect(self) -> dict:
        return {
            "schema": "nebula.mintra_boredom_circuit/1",
            "agent_identity": "MINTRA",
            "shared_agent_instance": True,
            "assessment_mode": "DETERMINISTIC_CALLER_SUPPLIED_METRICS",
            "persistent_memory_enabled": False,
            "autonomous_activity_switching": False,
            "external_actions_enabled": False,
        }
