# Environment assessment (measured 2026-11-28)

Assessment performed before implementation, from the local host. Commands used
are recorded here so the result is reproducible.

| Item | Observed value | Implication |
| --- | --- | --- |
| OS | Windows 11 Home 10.0.26300 | Local shell-based validation; no Linux kernel features assumed |
| CPU | Intel i7-10750H, 12 logical threads | Enough for local API + load generator |
| RAM | 16 GB | Adequate for FastAPI + tests; not for large local LLM weights |
| GPU | NVIDIA GTX 1650, ~4 GB VRAM (driver 32.0.16.1742); Intel UHD as secondary | **Not viable** for realistic vLLM serving of 7B+ models |
| Disk | H: 324 GB free, C: 38 GB free | Plenty of room for evidence; avoid huge model downloads on C: |
| Python | 3.11.9 | Matches project requirement |
| Tooling | uv, git 2.53, gh 2.67 (authenticated), node, rizin | CI-ready; Docker/kubectl **not installed locally** |
| Docker / kubectl | Not found | Compose/Kubernetes files are provided and statically reviewed, but **not validated by local execution** |

Commands:

```powershell
Get-CimInstance Win32_OperatingSystem | Select-Object Caption, Version
Get-CimInstance Win32_ComputerSystem | Select-Object TotalPhysicalMemory, NumberOfLogicalProcessors
Get-CimInstance Win32_VideoController | Select-Object Name, AdapterRAM, DriverVersion
Get-PSDrive -PSProvider FileSystem | Select-Object Name, Free, Used
python --version; git --version; gh auth status
```

## Decision

- **Profile A (default)** — local mock. Real HTTP API, real policy/routing code,
  deterministic simulated providers, Prometheus + Grafana configuration.
- **Profile B (vLLM)** — configuration and adapter ready; requires a compatible
  GPU or rented instance. Not executed here. See `docs/gpu/kv_cache_and_vram.md`.
- **Profile C (Kubernetes)** — manifests provided; validation requires a cluster
  and `kubectl`, neither available locally. Marked as such in the status matrix.

The GTX 1650 is deliberately **not** used as a false claim of real vLLM
benchmarking. The GPU capacity estimator shows why an 8B fp16 model with an 8k
context and concurrency 4 does not fit in 4 GB.