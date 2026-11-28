.PHONY: install test lint typecheck validate demo bench run clean

install:
	python -m pip install -e ".[dev]"

test:
	python -m pytest -q

lint:
	python -m ruff check aegis tests benchmarks scripts

typecheck:
	python -m mypy aegis --ignore-missing-imports

validate:
	python scripts/validate_repo.py

run:
	python -m uvicorn aegis.api.app:app --host 127.0.0.1 --port 8000

demo:
	python scripts/seed_demo.py

bench:
	python benchmarks/runner.py --url http://127.0.0.1:8000 --requests 40 --concurrency 4

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +