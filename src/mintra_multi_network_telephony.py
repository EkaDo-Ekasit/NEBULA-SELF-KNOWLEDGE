"""Multi-provider, carrier-agnostic telephony routing for MINTRA.

This is a federation/router layer, not a carrier connection by itself. Real
provider adapters must be supplied by the host and hold credentials securely.
The router only selects adapters explicitly configured by the host.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class NetworkTelephonyProvider(Protocol):
    """Host adapter contract for one real telephony provider or SIP trunk."""

    def supports_destination(self, *, destination: str) -> bool:
        """Return a locally known routing capability; do not place a call."""
        ...

    def start_call(self, *, destination: str) -> str:
        """Place one call and return the provider's call identifier."""
        ...

    def end_call(self, *, call_id: str) -> object:
        """End the provider call identified by call_id."""
        ...


@dataclass(frozen=True)
class TelephonyRoute:
    provider_id: str
    provider_call_id: str
    call_id: str
    destination: str


class MintraMultiNetworkTelephony:
    """Route calls across explicitly injected carriers/SIP providers.

    Provider order is deterministic. A provider is selected only when its
    supports_destination preflight returns True. Once start_call is invoked,
    errors are propagated and no second provider is tried: the remote side
    effect may have succeeded even if the response was lost, so retrying could
    create duplicate calls.
    """

    def __init__(self, providers: list[tuple[str, NetworkTelephonyProvider]]) -> None:
        if not isinstance(providers, list) or not providers:
            raise ValueError("at least one configured provider is required")
        normalized = []
        seen = set()
        for item in providers:
            if not isinstance(item, tuple) or len(item) != 2:
                raise TypeError("each provider entry must be (provider_id, adapter)")
            provider_id, adapter = item
            if not isinstance(provider_id, str) or not provider_id.strip():
                raise ValueError("provider_id must be non-empty text")
            provider_id = provider_id.strip()
            if provider_id in seen:
                raise ValueError("provider_id values must be unique")
            if not all(callable(getattr(adapter, method, None)) for method in (
                "supports_destination", "start_call", "end_call"
            )):
                raise TypeError("provider adapter must implement supports_destination, start_call, end_call")
            seen.add(provider_id)
            normalized.append((provider_id, adapter))
        self._providers = tuple(normalized)
        self._routes: dict[str, TelephonyRoute] = {}

    def start_call(self, *, destination: str) -> str:
        if not isinstance(destination, str) or not destination.strip() or len(destination) > 128:
            raise ValueError("destination must be non-empty bounded text")
        destination = destination.strip()
        selected = None
        for provider_id, adapter in self._providers:
            if adapter.supports_destination(destination=destination) is True:
                selected = (provider_id, adapter)
                break
        if selected is None:
            raise LookupError("no configured provider declared support for this destination")
        provider_id, adapter = selected
        # Deliberately no fallback after this point: the provider may have
        # placed the call before a transport error was returned.
        provider_call_id = adapter.start_call(destination=destination)
        if not isinstance(provider_call_id, str) or not provider_call_id.strip():
            raise TypeError("provider returned an invalid call identifier")
        call_id = f"{provider_id}:{provider_call_id}"
        if call_id in self._routes:
            raise ValueError("provider returned a duplicate call identifier")
        self._routes[call_id] = TelephonyRoute(
            provider_id=provider_id,
            provider_call_id=provider_call_id,
            call_id=call_id,
            destination=destination,
        )
        return call_id

    def end_call(self, *, call_id: str) -> object:
        route = self._routes.get(call_id)
        if route is None:
            raise KeyError("unknown federated call_id")
        adapter = dict(self._providers)[route.provider_id]
        return adapter.end_call(call_id=route.provider_call_id)

    def inspect(self) -> dict:
        return {
            "schema": "nebula.mintra_multi_network_telephony/1",
            "provider_ids": [provider_id for provider_id, _ in self._providers],
            "provider_count": len(self._providers),
            "active_route_count": len(self._routes),
            "routing_policy": "configured_order_first_supported",
            "automatic_retry_after_provider_call": False,
            "live_network_coverage_verified": False,
            "real_provider_adapters_required": True,
        }
