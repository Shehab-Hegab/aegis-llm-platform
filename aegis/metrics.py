"""Prometheus instrumentation with bounded, low-cardinality labels.

Never label metrics with raw prompts, user IDs or request IDs.
"""

from __future__ import annotations

from typing import Any

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest

LABELS = {
    "aegis_requests_total": ["model_id", "environment", "outcome"],
    "aegis_policy_decisions_total": ["reason_code", "outcome"],
    "aegis_provider_errors_total": ["model_id", "reason"],
    "aegis_fallbacks_total": ["from_model", "to_model"],
    "aegis_unsafe_fallback_total": ["from", "to"],
    "aegis_fallback_failures_total": ["model_id"],
    "aegis_retries_total": ["model_id"],
    "aegis_circuit_breaker_opens_total": ["model_id"],
    "aegis_http_429_total": ["model_id"],
    "aegis_timeout_total": ["model_id"],
    "aegis_rate_limit_rejections_total": ["tenant"],
    "aegis_tokens_total": ["model_id", "kind"],
    "aegis_estimated_cost_usd_total": ["tenant", "model_id"],
    "aegis_failure_injections_total": ["mode"],
}
HISTOGRAMS = {
    "aegis_request_duration_seconds": ["model_id", "environment"],
}
GAUGES = {
    "aegis_queue_depth": ["model_id"],
    "aegis_circuit_breaker_state": ["model_id"],
}


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.counters: dict[str, Counter] = {
            name: Counter(name, f"Aegis {name}", labels, registry=self.registry)
            for name, labels in LABELS.items()
        }
        self.histograms: dict[str, Histogram] = {
            name: Histogram(
                name,
                f"Aegis {name}",
                labels,
                buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
                registry=self.registry,
            )
            for name, labels in HISTOGRAMS.items()
        }
        self.gauges: dict[str, Gauge] = {
            name: Gauge(name, f"Aegis {name}", labels, registry=self.registry)
            for name, labels in GAUGES.items()
        }

    def inc(self, name: str, labels: dict[str, str] | None = None, value: float = 1) -> None:
        counter = self.counters.get(name)
        if counter is None:  # tolerate optional instrumentation names
            counter = Counter(name, f"Aegis {name}", list((labels or {}).keys()), registry=self.registry)
            self.counters[name] = counter
        counter.labels(**(labels or {})).inc(value)

    def observe(self, name: str, labels: dict[str, str], value: float) -> None:
        histogram = self.histograms.get(name)
        if histogram is None:
            histogram = Histogram(name, f"Aegis {name}", list(labels.keys()), registry=self.registry)
            self.histograms[name] = histogram
        histogram.labels(**labels).observe(value)

    def set_gauge(self, name: str, labels: dict[str, str], value: float) -> None:
        gauge = self.gauges.get(name)
        if gauge is None:
            gauge = Gauge(name, f"Aegis {name}", list(labels.keys()), registry=self.registry)
            self.gauges[name] = gauge
        gauge.labels(**labels).set(value)

    def inc_tokens(self, model_id: str, input_tokens: int, output_tokens: int) -> None:
        self.inc("aegis_tokens_total", {"model_id": model_id, "kind": "input"}, input_tokens)
        self.inc("aegis_tokens_total", {"model_id": model_id, "kind": "output"}, output_tokens)

    def inc_cost(self, tenant: str, model_id: str, cost: float) -> None:
        self.inc("aegis_estimated_cost_usd_total", {"tenant": tenant, "model_id": model_id}, cost)

    def policy(self, reason_code: str, allowed: bool) -> None:
        self.inc(
            "aegis_policy_decisions_total",
            {"reason_code": reason_code, "outcome": "allowed" if allowed else "denied"},
        )

    def render(self) -> bytes:
        return generate_latest(self.registry)

    def sample(self, name: str, labels: dict[str, str] | None = None) -> float | None:
        """Convenience for tests and the UI; returns None when sample is absent."""
        return self.registry.get_sample_value(name, labels)

    def scrape_summary(self) -> dict[str, Any]:
        text = self.render().decode("utf-8")
        return {
            line.split(" ")[0]: float(line.split(" ")[1])
            for line in text.splitlines()
            if line and not line.startswith("#") and len(line.split(" ")) >= 2
        }