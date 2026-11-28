# 5–8 minute walkthrough

1. **Health & architecture (60 s).** Open `/health`, then the architecture
   diagram. Emphasise policy → routing → gateway → providers.
2. **Model Garden (60 s).** Open Model Garden UI; show approved vs unapproved
   models, classification allowlists, regions, simulated badges.
3. **Public request (60 s).** Routing Playground: PUBLIC, balanced. Show policy
   reason, ranked candidates, selected model, simulated response.
4. **Confidential request (60 s).** Switch to CONFIDENTIAL; point out that
   regional/hyperscaler candidates disappear from the eligible list.
5. **Restricted block (60 s).** RESTRICTED with the retail tenant → 422
   `TENANT_CLASS_DENIED`, fail closed, no provider call.
6. **Restricted allowed (45 s).** Switch API key to health tenant → enclave
   model only.
7. **Failure injection (75 s).** Reliability Lab: inject `error` on `mock-echo`,
   submit sandbox request, show `fallback_used: true` and `mock-slow` selected.
8. **Observability (60 s).** `/metrics`: policy decisions, fallbacks, tokens,
   cost counters change after the traffic.
9. **Benchmarks (45 s).** Show `evidence/benchmark_reports/*.json` and
   `evidence/charts/*.svg`; state that inference was simulated.
10. **Scope honesty (30 s).** Show `honest_project_scope.md` matrix.

## Exact commands

```powershell
$env:PYTHONPATH = "."
python -m uvicorn aegis.api.app:app --host 127.0.0.1 --port 8000
python scripts/seed_demo.py
python benchmarks/runner.py --label baseline --strategy highest_capability --requests 40 --concurrency 4
python benchmarks/runner.py --label tuned --strategy lowest_latency --requests 40 --concurrency 4
```

URLs: `/`, `/docs`, `/metrics`, `/models`, `/policy/evaluate`, `/reliability/state`.