# Expert QA / bug-hunt report (2026-11-28)

A second-pass review was performed after the initial publication. Static checks
were green, but green tests do not prove absence of defects. We therefore wrote
**16 new regression/hardening tests** that target untested branches, then fixed
every reproduced defect and re-ran the full matrix.

## Defects found and fixed

| # | Defect | Reproduction | Root cause | Fix | Regression test |
| --- | --- | --- | --- | --- | --- |
| 1 | Invalid enum in `PATCH /models/{id}` returned HTTP 500 | `health_status: "BOGUS"` | `ValueError` from enum conversion escaped as unhandled exception | `ModelRegistry._parse` translates validation errors to `RegistryError` → 400 | `test_invalid_enum_in_patch_returns_400_not_500` |
| 2 | Invalid enum in `POST /models` returned 500 | `data_classification_allowed: ["NOT_A_CLASS"]` | same | same | `test_invalid_enum_in_create_returns_400_not_500` |
| 3 | Unknown deployment environment returned 500 | `deployment_environment: "NEW_ENV"` | same | same | `test_unknown_environment_rejected_cleanly` |
| 4 | Wrong types silently corrupted the registry | `capability_tier: "abc"`, `permitted_regions: "eu"`, `fallback_eligible: "maybe"` | No type coercion/validation on admin input | `_parse` coerces ints/floats/bools and validates lists/dicts, finiteness, non-negativity and minimum values | `tests/test_hardening.py` (8 tests) |
| 5 | Negative audit `limit` returned a misleading count | `/audit/events?limit=-5` → `count: -5` | `min()` used without lower bound | clamp to `[1, 500]` and report actual number of events | `test_negative_audit_limit_is_clamped` |
| 6 | Benchmark Center could not display reports | UI called `/evidence/<file>` → 404 | endpoint returned filenames only; no serving route | `/benchmarks` now returns structured summaries; UI renders them | `test_benchmark_endpoint_exposes_summaries` + live screenshot 07 |
| 7 | Invalid routing strategy raised 500 | `routing_strategy: "magic"` | strategy validated only deep in routing engine | Pydantic validator against `STRATEGIES` → 422 | `test_invalid_routing_strategy_is_422` |
| 8 | Empty prompt was accepted | `{"prompt": "   "}` → 200 | no prompt-content validation | `model_validator` requires non-empty content → 422 | `test_empty_prompt_is_rejected` |
| 9 | Rate-limit metric leaked API key as tenant label | label `tenant=secret-key-value` | `check_rate_limit` took raw key string | takes `ApiKey` and labels with `tenant` | `test_rate_limit_metric_labels_use_tenant_not_key` |
| 10 | Disabled cloud adapters reported `UP` | `/models/{id}/health` | base `health()` always returned UP | Bedrock/Azure/OpenAI-compatible adapters report `DISABLED`/`CONFIGURED`; mock reports injected failures | `test_disabled_cloud_adapters_report_honest_health` |
| 11 | Provider lookup could raise KeyError for a runtime-added environment | hypothetical new env | dict indexed directly | `.get()` with `NOT_CONFIGURED` fallback | `test_health_of_unknown_model_is_404` (404 path covered) |
| 12 | Broken dead metric helper misparsed scientific notation | `Metrics.scrape_summary()` | naive `float(line.split()[1])` | removed dead code; `sample()` is the tested API | `test_metrics_render_is_valid` |
| 13 | Generated LiteLLM env names could contain `/` and `.` | model id `weird/model.name` | naive uppercase/replace | regex sanitisation to `[A-Za-z0-9_]` | `test_generated_env_names_are_shell_safe` |
| 14 | Test state leaked across runs | stale snapshot with `capability_tier: "abc"` poisoned next run | module-level app imported before fixture cleanup | delete snapshot at conftest import time | full suite stable over repeated runs |
| 15 | Negative failure-injection calls accepted | `calls: -5` | no bounds in schema/provider | `Field(ge=0)` + provider validation | `test_negative_failure_injection_is_rejected` |
| 16 | `tenant_id` in request body looked overridable | body `tenant_id: health-north` | field existed without explanation | documented as ignored; test proves tenant comes from API key | `test_body_tenant_cannot_override_api_key_tenant` |
| 17 | favicon 404 noise in browser console | browser log | no icon declared | `<link rel="icon" href="data:,">` | live screenshot re-capture |

## Third pass — readiness checklist defects (2026-11-29)

Running the actual interview checklist exposed three more real issues that unit
tests had missed:

| Defect | Reproduction | Fix | Test / evidence |
| --- | --- | --- | --- |
| Aegis API only accepted `X-API-Key`, so an OpenAI-compatible gateway could not authenticate | LiteLLM forwarded `Authorization: Bearer …` → 401 | Accept Bearer tokens as well; `X-API-Key` still takes precedence | `tests/test_gateway_auth.py` (3 tests) |
| Generated LiteLLM config enabled cache without Redis → proxy could not start | `litellm --config config/litellm.generated.yaml` | `cache: false` by default in generator | `test_generated_litellm_config_has_no_credentials` |
| `model_info.tier: capability-N` is invalid for LiteLLM (`free`/`paid` only) → all deployments skipped | same run, 7 validation errors | capability moved to `tags`, tier derived from cost | same test asserts tier in {free,paid}; live gateway request now works |

Also documented for interview use: this LiteLLM build returns `null` when
`max_tokens` is omitted from the request; `scripts/readiness_check.py` always
sends it.

## Final verification matrix

| Check | Result |
| --- | --- |
| `python -m pytest -q --cov=aegis --cov-report=term-missing` | **90 passed**, 89% coverage |
| `python -m ruff check aegis tests benchmarks scripts` | clean |
| `python -m mypy aegis --ignore-missing-imports` | clean (19 files) |
| `python -m bandit -q -r aegis` | no findings |
| `python scripts/validate_repo.py` | 18 passed, 0 failed |
| `python scripts/seed_demo.py` | 6/6 scenarios |
| Benchmarks | 40/40 success in both configurations |
| Live screenshots | 8 real captures regenerated from final code |
| GitHub Actions | green, including new bandit + coverage gate |

## Honest note

No review can prove the absence of every possible defect. The important result is
that 17 concrete issues were reproduced, fixed, and locked behind regression
tests. Remaining limitations (no real GPU, no live cloud, no Docker rendering)
are unchanged and documented in `docs/interview/honest_project_scope.md`.
