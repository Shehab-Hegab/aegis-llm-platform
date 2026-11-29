"""FastAPI control plane: REST APIs, Prometheus endpoint and operator UI."""

from __future__ import annotations

import json
import time
import uuid
from collections import defaultdict, deque
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response

from ..audit import AuditLog, prompt_fingerprint
from ..config import ROOT, ApiKey, Settings
from ..domain import CompletionRequest, Environment
from ..gateway_config import write_config
from ..metrics import Metrics
from ..policy import PolicyEngine
from ..providers.base import Provider
from ..providers.cloud import AzureFoundryAdapter, BedrockAdapter
from ..providers.mock import MockProvider
from ..providers.openai_compatible import OpenAICompatibleProvider
from ..registry import ModelRegistry, RegistryError
from ..resilience import FailClosedError, ResilientDispatcher, RetryPolicy
from ..routing import RoutingEngine
from .schemas import ChatRequest, ModelCreateRequest, PolicyRequest, ReliabilityInjectRequest


class Platform:
    """Dependency container assembled once at startup."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings.load()
        paths = self.settings.paths()
        self.registry = ModelRegistry(paths["catalog"], paths["registry_snapshot"])
        self.policy = PolicyEngine(paths["classification"], paths["tenants"], self.registry)
        self.routing = RoutingEngine(paths["routing"], self.registry)
        self.metrics = Metrics()
        self.audit = AuditLog(paths["audit"])
        self.mock = MockProvider(sleep=False)
        self.providers: dict[Environment, Provider] = {
            env: self.mock for env in {m.deployment_environment for m in self.registry.list()}
        }
        real = OpenAICompatibleProvider()
        self.providers[Environment.PRIVATE_CLOUD] = real
        self.providers[Environment.REGIONAL_PROVIDER] = real
        self.providers[Environment.AWS_BEDROCK] = BedrockAdapter()
        self.providers[Environment.AZURE_AI_FOUNDRY] = AzureFoundryAdapter()
        self.dispatcher = ResilientDispatcher(
            providers=self.providers,
            policy_engine=self.policy,
            metrics=self.metrics,
            retry_policy=RetryPolicy(max_attempts=2, base_delay_s=0.0, sleeper=lambda _: None),
            mock=self.mock,
        )
        self._rate_windows: dict[str, deque[float]] = defaultdict(deque)
        write_config(self.registry, paths["litellm_config"])

    def check_rate_limit(self, principal_key: ApiKey) -> None:
        now = time.monotonic()
        window = self._rate_windows[principal_key.key]
        while window and now - window[0] > 60.0:
            window.popleft()
        if len(window) >= self.settings.rate_limit_per_minute:
            # Label with the tenant, never with the raw API key.
            self.metrics.inc("aegis_rate_limit_rejections_total", {"tenant": principal_key.tenant})
            raise HTTPException(status_code=429, detail="rate limit exceeded for API key")
        window.append(now)


def create_app(settings: Settings | None = None) -> FastAPI:
    platform = Platform(settings)
    app = FastAPI(
        title="Aegis Control Plane",
        version="0.1.0",
        description="Governed, observable, cost-aware LLM inference across hybrid infrastructure.",
    )
    app.state.platform = platform

    if platform.settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=platform.settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH"],
            allow_headers=["X-API-Key", "Content-Type"],
        )

    @app.middleware("http")
    async def limit_body(request: Request, call_next: Any) -> Response:
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > platform.settings.max_request_bytes:
            return JSONResponse(status_code=413, content={"detail": "request too large"})
        return await call_next(request)

    def principal(
        x_api_key: str | None = Header(default=None, alias="X-API-Key"),
        authorization: str | None = Header(default=None, alias="Authorization"),
    ) -> ApiKey:
        # OpenAI-compatible gateways (e.g. LiteLLM) send Authorization: Bearer.
        supplied = x_api_key
        if not supplied and authorization:
            parts = authorization.split(" ", 1)
            if len(parts) == 2 and parts[0].lower() == "bearer":
                supplied = parts[1].strip()
        if not supplied:
            raise HTTPException(status_code=401, detail="X-API-Key or Bearer token required")
        key = platform.settings.api_keys.get(supplied)
        if key is None:
            raise HTTPException(status_code=401, detail="invalid API key")
        platform.check_rate_limit(key)
        return key

    def require_role(*roles: str) -> Any:
        def dependency(user: ApiKey = Depends(principal)) -> ApiKey:
            if user.role not in roles:
                raise HTTPException(status_code=403, detail="insufficient role")
            return user

        return dependency

    @app.exception_handler(FailClosedError)
    async def fail_closed(_: Request, exc: FailClosedError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": exc.message, "reason_code": exc.reason_code, "fail_closed": True},
        )

    @app.exception_handler(RegistryError)
    async def registry_error(_: Request, exc: RegistryError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    # ---------------------------------------------------------------- health
    @app.get("/health", tags=["ops"])
    def health() -> dict[str, Any]:
        return {
            "status": "UP",
            "version": "0.1.0",
            "policy_version": platform.policy.version,
            "demo_keys_active": platform.settings.demo_keys_active,
            "model_count": len(platform.registry.list()),
            "approved_count": len(platform.registry.list(approved_only=True)),
        }

    @app.get("/ready", tags=["ops"])
    def ready() -> dict[str, Any]:
        return {"ready": True, "providers": sorted(k.value for k in platform.providers)}

    @app.get("/metrics", tags=["ops"], include_in_schema=False)
    def metrics() -> Response:
        return Response(content=platform.metrics.render(), media_type="text/plain; version=0.0.4")

    @app.get("/config/litellm", tags=["ops"])
    def litellm_config(user: ApiKey = Depends(require_role("admin", "operator"))) -> dict[str, Any]:
        from ..gateway_config import build_config

        return build_config(platform.registry)

    # ------------------------------------------------------------ model garden
    @app.get("/models", tags=["models"])
    def list_models(
        approved_only: bool = False,
        user: ApiKey = Depends(principal),
    ) -> dict[str, Any]:
        models = platform.registry.list(approved_only=approved_only)
        return {
            "count": len(models),
            "cost_disclaimer": platform.registry.seed_disclaimer,
            "models": [m.to_dict() for m in models],
        }

    @app.get("/models/{model_id}", tags=["models"])
    def get_model(model_id: str, user: ApiKey = Depends(principal)) -> dict[str, Any]:
        model = platform.registry.get(model_id)
        if not model:
            raise HTTPException(status_code=404, detail="model not found")
        return model.to_dict()

    @app.post("/models", status_code=201, tags=["models"])
    def create_model(
        payload: ModelCreateRequest, user: ApiKey = Depends(require_role("admin"))
    ) -> dict[str, Any]:
        model = platform.registry.add(payload.model)
        platform.audit.append("model_created", actor=user.role, model_id=model.model_id)
        return model.to_dict()

    @app.patch("/models/{model_id}", tags=["models"])
    def patch_model(
        model_id: str, changes: dict[str, Any], user: ApiKey = Depends(require_role("admin"))
    ) -> dict[str, Any]:
        model = platform.registry.patch(model_id, changes)
        platform.audit.append("model_patched", actor=user.role, model_id=model_id, fields=sorted(changes))
        return model.to_dict()

    @app.post("/models/{model_id}/approve", tags=["models"])
    def approve_model(
        model_id: str, user: ApiKey = Depends(require_role("admin"))
    ) -> dict[str, Any]:
        model = platform.registry.approve(model_id)
        platform.audit.append("model_approved", actor=user.role, model_id=model_id)
        return model.to_dict()

    @app.post("/models/{model_id}/disable", tags=["models"])
    def disable_model(
        model_id: str, user: ApiKey = Depends(require_role("admin"))
    ) -> dict[str, Any]:
        model = platform.registry.disable(model_id)
        platform.audit.append("model_disabled", actor=user.role, model_id=model_id)
        return model.to_dict()

    @app.post("/models/{model_id}/enable", tags=["models"])
    def enable_model(
        model_id: str, user: ApiKey = Depends(require_role("admin"))
    ) -> dict[str, Any]:
        model = platform.registry.enable(model_id)
        platform.audit.append("model_enabled", actor=user.role, model_id=model_id)
        return model.to_dict()

    @app.get("/models/{model_id}/health", tags=["models"])
    def model_health(model_id: str, user: ApiKey = Depends(principal)) -> dict[str, Any]:
        model = platform.registry.get(model_id)
        if not model:
            raise HTTPException(status_code=404, detail="model not found")
        breaker = platform.dispatcher.breakers.get(model_id)
        provider = platform.providers.get(model.deployment_environment)
        return {
            "model_id": model_id,
            "registry_health": model.health_status.value,
            "simulated": model.simulated,
            "provider_health": provider.health() if provider else {"status": "NOT_CONFIGURED"},
            "circuit_breaker": breaker.as_dict() if breaker else None,
        }

    # ------------------------------------------------------------ policy / routing
    def evaluate(payload: PolicyRequest, tenant_id: str) -> Any:
        return platform.policy.evaluate_request(
            tenant_id=tenant_id,
            data_classification=payload.data_classification,
            requested_task=payload.task,
            required_capability=payload.required_capability,
            permitted_regions=payload.permitted_regions,
            requested_model=payload.model,
        )

    @app.post("/policy/evaluate", tags=["policy"])
    def evaluate_policy(
        payload: PolicyRequest, user: ApiKey = Depends(principal)
    ) -> dict[str, Any]:
        decision = evaluate(payload, user.tenant)
        platform.metrics.policy(decision.reason_code, decision.allowed)
        platform.audit.append(
            "policy_decision",
            tenant_id=user.tenant,
            classification=payload.data_classification,
            reason_code=decision.reason_code,
            allowed=decision.allowed,
            eligible_count=len(decision.eligible_model_ids),
            policy_version=decision.policy_version,
        )
        return decision.to_dict()

    @app.post("/routing/decision", tags=["policy"])
    def routing_decision(
        payload: ChatRequest, user: ApiKey = Depends(principal)
    ) -> dict[str, Any]:
        policy_request = PolicyRequest(
            data_classification=payload.data_classification,
            task=payload.task,
            required_capability=payload.required_capability,
            permitted_regions=payload.permitted_regions,
            model=payload.model,
            tenant_id=user.tenant,
        )
        decision = evaluate(policy_request, user.tenant)
        routing = platform.routing.route(
            decision,
            strategy=payload.routing_strategy,
            required_capability=payload.required_capability,
        )
        return {
            "policy": decision.to_dict(),
            "routing": routing.to_dict(),
            "simulation_notice": "Mock deployments are simulated; no external inference is performed.",
        }

    # -------------------------------------------------------------- inference
    @app.post("/v1/chat/completions", tags=["inference"])
    def chat(payload: ChatRequest, user: ApiKey = Depends(principal)) -> dict[str, Any]:
        messages = payload.resolved_messages()
        if not messages:
            raise HTTPException(status_code=400, detail="messages or prompt required")
        request_id = str(uuid.uuid4())
        fingerprint, prompt_len = prompt_fingerprint(" ".join(m["content"] for m in messages))
        request = CompletionRequest(
            messages=messages,
            data_classification=payload.data_classification,
            requested_task=payload.task,
            required_capability=payload.required_capability,
            permitted_regions=payload.permitted_regions,
            requested_model=payload.model,
            routing_strategy=payload.routing_strategy,
            max_tokens=payload.max_tokens,
            tenant_id=user.tenant,
            request_id=request_id,
        )
        decision = platform.policy.evaluate_request(
            tenant_id=request.tenant_id,
            data_classification=request.data_classification,
            requested_task=request.requested_task,
            required_capability=request.required_capability,
            permitted_regions=request.permitted_regions,
            requested_model=request.requested_model,
        )
        platform.metrics.policy(decision.reason_code, decision.allowed)
        platform.audit.append(
            "policy_decision",
            tenant_id=request.tenant_id,
            classification=request.data_classification,
            reason_code=decision.reason_code,
            allowed=decision.allowed,
            eligible_count=len(decision.eligible_model_ids),
            policy_version=decision.policy_version,
            prompt_sha256=fingerprint,
            prompt_length=prompt_len,
            request_id=request_id,
        )
        if not decision.allowed:
            platform.dispatcher.metrics.inc(
                "aegis_requests_total",
                {"model_id": "none", "environment": "none", "outcome": "denied"},
            )
            return JSONResponse(
                status_code=422,
                content={
                    "detail": decision.explanation,
                    "reason_code": decision.reason_code,
                    "fail_closed": True,
                    "policy": decision.to_dict(),
                },
            )  # type: ignore[return-value]
        routing = platform.routing.route(
            decision,
            strategy=request.routing_strategy,
            required_capability=request.required_capability,
        )
        result = platform.dispatcher.dispatch(request, decision, routing)
        chain = result.fallback_chain
        if result.response.fallback_used:
            for failed_model, next_model in zip(chain, chain[1:] + [result.response.model], strict=False):
                platform.metrics.inc(
                    "aegis_fallbacks_total", {"from_model": failed_model, "to_model": next_model}
                )
        platform.audit.append(
            "inference_completed",
            tenant_id=request.tenant_id,
            classification=request.data_classification,
            model_id=result.response.model,
            environment=result.response.environment,
            simulated=result.response.simulated,
            fallback_used=result.response.fallback_used,
            failed_candidates=result.failed_candidates,
            latency_ms=round(result.response.latency_ms, 2),
            prompt_sha256=fingerprint,
            prompt_length=prompt_len,
            request_id=request_id,
        )
        return result.response.to_dict()

    # ------------------------------------------------------------ reliability lab
    @app.post("/reliability/inject", tags=["reliability"])
    def inject_failure(
        payload: ReliabilityInjectRequest, user: ApiKey = Depends(require_role("operator", "admin"))
    ) -> dict[str, Any]:
        platform.mock.configure(
            payload.model_id, payload.mode, payload.calls, payload.extra_latency_ms
        )
        platform.metrics.inc("aegis_failure_injections_total", {"mode": payload.mode})
        platform.audit.append(
            "failure_injected",
            actor=user.role,
            model_id=payload.model_id,
            mode=payload.mode,
            calls=payload.calls,
        )
        return {"injected": True, "state": platform.mock.state()}

    @app.post("/reliability/reset", tags=["reliability"])
    def reset_failures(
        user: ApiKey = Depends(require_role("operator", "admin"))
    ) -> dict[str, Any]:
        platform.mock.clear()
        platform.audit.append("failures_reset", actor=user.role)
        return {"reset": True, "state": platform.mock.state()}

    @app.get("/reliability/state", tags=["reliability"])
    def failure_state(user: ApiKey = Depends(principal)) -> dict[str, Any]:
        breakers = {mid: b.as_dict() for mid, b in platform.dispatcher.breakers.items()}
        return {"mock": platform.mock.state(), "circuit_breakers": breakers}

    @app.get("/audit/events", tags=["ops"])
    def audit_events(
        limit: int = 50, user: ApiKey = Depends(require_role("operator", "admin"))
    ) -> dict[str, Any]:
        bounded = max(1, min(limit, 500))
        events = platform.audit.tail(bounded)
        return {"count": len(events), "events": events}

    @app.get("/benchmarks", tags=["ops"])
    def benchmarks(user: ApiKey = Depends(principal)) -> dict[str, Any]:
        folder = platform.settings.evidence_dir / "benchmark_reports"
        files = sorted(folder.glob("*.json")) if folder.exists() else []
        reports: list[dict[str, Any]] = []
        for path in files[-10:]:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                reports.append({"name": path.name, "summary": {}, "error": "unreadable report"})
                continue
            reports.append(
                {
                    "name": path.name,
                    "run_id": data.get("run_id"),
                    "label": data.get("label"),
                    "summary": data.get("summary", {}),
                    "system": {
                        "timestamp_utc": (data.get("system") or {}).get("timestamp_utc"),
                        "profile": (data.get("system") or {}).get("profile"),
                    },
                }
            )
        return {"count": len(files), "reports": list(reversed(reports))}

    @app.get("/gpu/estimate", tags=["gpu"])
    def gpu_estimate(
        params_billions: float,
        precision: str = "fp16",
        context_length: int = 2048,
        concurrency: int = 1,
        layers: int = 32,
        kv_heads: int = 8,
        head_dim: int = 128,
        gpu_vram_gb: float = 4.0,
        user: ApiKey = Depends(principal),
    ) -> dict[str, Any]:
        from ..gpu import estimate_vram

        return estimate_vram(
            params_billions=params_billions,
            precision=precision,
            context_length=context_length,
            concurrency=concurrency,
            layers=layers,
            kv_heads=kv_heads,
            head_dim=head_dim,
            gpu_vram_gb=gpu_vram_gb,
        ).to_dict()

    # ------------------------------------------------------------------- UI
    ui_dir = ROOT / "aegis" / "ui"

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(ui_dir / "index.html")

    @app.get("/ui/{asset}", include_in_schema=False)
    def ui_asset(asset: str) -> FileResponse:
        if asset not in {"app.js", "style.css"}:
            raise HTTPException(status_code=404, detail="asset not found")
        return FileResponse(ui_dir / asset)

    return app


app = create_app()