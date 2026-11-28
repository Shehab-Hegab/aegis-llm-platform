# ADR-005: No claim without reproducible evidence

- **Status:** Accepted
- **Context:** Portfolio projects often show decorative dashboards and invented numbers.
- **Decision:** Every metric in the README must originate from a committed
  script output. Missing screenshots/charts are marked pending, not fabricated.
- **Consequences:** Some sections (real GPU, live cloud, Kubernetes) are
  explicitly labelled unimplemented/simulated in the final matrix.
- **Evidence:** `benchmarks/runner.py`, `scripts/seed_demo.py`, `evidence/`.