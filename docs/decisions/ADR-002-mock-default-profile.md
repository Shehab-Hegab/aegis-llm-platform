# ADR-002: Default to a deterministic mock profile

- **Status:** Accepted
- **Context:** The local host has a GTX 1650 with ~4 GB VRAM. Loading a 7B model
  at fp16 with a useful context would fail; fabricated results would be worse
  than an honest simulation.
- **Decision:** All local tests and the default quickstart use deterministic
  mock providers. Real vLLM/AWS/Azure adapters exist behind explicit env flags.
- **Consequences:** No real GPU benchmark in this repository; all simulated
  responses are labelled `simulated: true` in the API and UI.
- **Evidence:** `docs/environment_assessment.md`, `aegis/providers/mock.py`.