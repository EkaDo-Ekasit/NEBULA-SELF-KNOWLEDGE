"""Bounded host-scheduled background work circuit for MINTRA.

This is a cooperative worker: the host must explicitly call run_once from its
own scheduler. It creates no thread, daemon, timer, process, network client,
or operating-system task. Only explicitly injected local handlers can run.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import json
from typing import Callable, Mapping


SCHEMA = "nebula.mintra_background_work/1"


def _aware_datetime(value: datetime | str, name: str) -> datetime:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(name + " must be a valid ISO-8601 timestamp") from exc
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(name + " must be timezone-aware")
    return value


def _json_payload(value: dict) -> dict:
    if not isinstance(value, dict):
        raise ValueError("payload must be a JSON object")
    try:
        encoded = json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("payload must contain finite JSON-compatible values") from exc
    if len(encoded.encode("utf-8")) > 16384:
        raise ValueError("payload must not exceed 16384 UTF-8 bytes")
    return json.loads(encoded)


class MintraBackgroundWorkCircuit:
    """In-memory bounded queue driven only by an explicitly invoked host tick.

    Task execution is opt-in (enabled=True) and handler-key allowlisted.
    A task is attempted at most once; failures are terminal and never retried
    implicitly. This queue is process-local and is not durable across restarts.
    """

    def __init__(
        self,
        agent,
        *,
        handlers: Mapping[str, Callable[[dict], dict]] | None = None,
        enabled: bool = False,
        max_pending: int = 100,
        max_batch: int = 10,
    ) -> None:
        from src.mintra_agent import MINTRAAgent

        if not isinstance(agent, MINTRAAgent):
            raise TypeError("agent must be an existing MINTRAAgent instance")
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be a boolean")
        if isinstance(max_pending, bool) or not isinstance(max_pending, int) or not 1 <= max_pending <= 10000:
            raise ValueError("max_pending must be an integer from 1 to 10000")
        if isinstance(max_batch, bool) or not isinstance(max_batch, int) or not 1 <= max_batch <= 100:
            raise ValueError("max_batch must be an integer from 1 to 100")
        supplied = {} if handlers is None else dict(handlers)
        for key, handler in supplied.items():
            if (not isinstance(key, str) or not key.strip() or len(key) > 128
                    or not callable(handler)):
                raise ValueError("handlers must map bounded non-empty keys to callables")
        self.agent = agent
        self.handlers = supplied
        self.enabled = enabled
        self.max_pending = max_pending
        self.max_batch = max_batch
        self._tasks: dict[str, dict] = {}
        self._running = False

    def schedule(
        self, *, task_id: str, run_at: datetime | str,
        handler_key: str, payload: dict,
    ) -> dict:
        if not isinstance(task_id, str) or not task_id.strip() or len(task_id) > 256:
            raise ValueError("task_id must be non-empty text within 256 characters")
        if not isinstance(handler_key, str) or handler_key not in self.handlers:
            raise ValueError("handler_key must name an explicitly injected handler")
        due = _aware_datetime(run_at, "run_at")
        safe_payload = _json_payload(payload)
        existing = self._tasks.get(task_id)
        identity = {
            "handler_key": handler_key,
            "run_at": due.isoformat(),
            "payload": safe_payload,
        }
        if existing is not None:
            if existing["identity"] != identity:
                raise ValueError("task_id already exists with different task content")
            return {"schema": SCHEMA, "task_id": task_id,
                    "status": existing["status"], "duplicate": True}
        pending = sum(task["status"] == "PENDING" for task in self._tasks.values())
        if pending >= self.max_pending:
            raise RuntimeError("background queue is at its configured pending limit")
        self._tasks[task_id] = {
            "identity": identity,
            "handler_key": handler_key,
            "run_at": due,
            "payload": safe_payload,
            "status": "PENDING",
            "result": None,
            "error_type": None,
        }
        return {"schema": SCHEMA, "task_id": task_id,
                "status": "PENDING", "duplicate": False}

    def run_once(self, *, now: datetime | str, max_tasks: int | None = None) -> dict:
        """Run one bounded batch; the host scheduler must call this method."""
        observed = _aware_datetime(now, "now")
        limit = self.max_batch if max_tasks is None else max_tasks
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= self.max_batch:
            raise ValueError("max_tasks must be from 1 to the configured max_batch")
        if not self.enabled:
            return {
                "schema": SCHEMA, "status": "DISABLED", "observed_at": observed.isoformat(),
                "processed": 0, "remaining_pending": self.pending_count(),
                "host_scheduler_required": True, "external_actions_executed": False,
            }
        if self._running:
            raise RuntimeError("background worker is already running")
        self._running = True
        outcomes = []
        try:
            due_ids = [
                task_id for task_id, task in self._tasks.items()
                if task["status"] == "PENDING" and task["run_at"] <= observed
            ]
            due_ids.sort(key=lambda item: (self._tasks[item]["run_at"], item))
            for task_id in due_ids[:limit]:
                task = self._tasks[task_id]
                task["status"] = "RUNNING"
                try:
                    result = task["handler_key"]
                    output = self.handlers[result](deepcopy(task["payload"]))
                    if not isinstance(output, dict):
                        raise TypeError("background handler must return a dict")
                    task["result"] = _json_payload(output)
                    task["status"] = "SUCCEEDED"
                    outcomes.append({"task_id": task_id, "status": "SUCCEEDED"})
                except Exception as exc:
                    task["status"] = "FAILED"
                    task["error_type"] = type(exc).__name__
                    outcomes.append({"task_id": task_id, "status": "FAILED",
                                     "error_type": type(exc).__name__})
        finally:
            self._running = False
        return {
            "schema": SCHEMA, "status": "COMPLETED", "observed_at": observed.isoformat(),
            "processed": len(outcomes), "outcomes": outcomes,
            "remaining_pending": self.pending_count(),
            "retry_automatic": False, "persistent_storage": False,
            "host_scheduler_required": True, "external_actions_executed": False,
        }

    def pending_count(self) -> int:
        return sum(task["status"] == "PENDING" for task in self._tasks.values())

    def inspect(self) -> dict:
        counts = {name: 0 for name in ("PENDING", "RUNNING", "SUCCEEDED", "FAILED")}
        for task in self._tasks.values():
            counts[task["status"]] += 1
        return {
            "schema": SCHEMA,
            "agent_identity": "MINTRA",
            "shared_agent_instance": True,
            "enabled": self.enabled,
            "task_count": len(self._tasks),
            "task_counts": counts,
            "handler_keys": tuple(sorted(self.handlers)),
            "max_pending": self.max_pending,
            "max_batch": self.max_batch,
            "execution_mode": "HOST_SCHEDULED_COOPERATIVE_RUN_ONCE",
            "persistent_storage": False,
            "background_thread_created": False,
            "network_access_enabled": False,
            "external_actions_enabled": False,
            "automatic_retry": False,
            "owner_approval_required_for_external_actions": True,
        }
