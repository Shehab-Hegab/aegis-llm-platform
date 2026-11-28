# Contributing

1. Fork the repository and create a feature branch.
2. Install development dependencies: `python -m pip install -e ".[dev]"`.
3. Run `make lint test validate` before opening a pull request.
4. Add tests for every policy or routing change. Policy regressions are treated as security bugs.
5. Never commit credentials, real customer prompts, or fabricated benchmark results.
6. Update `docs/implementation_status.md` when an implementation status changes.

Keep changes modular: the policy engine, routing engine, providers and gateway config
have separate responsibilities and separate test suites.