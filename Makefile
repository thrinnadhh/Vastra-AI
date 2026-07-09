.PHONY: install dev test lint typecheck all migrate up down clean

PYTHON ?= python
PIP ?= pip

install:
	$(PIP) install -e .

dev:
	$(PIP) install -e ".[dev]"

test:
	$(PYTHON) -m pytest tests/ -v --tb=short

test-cov:
	$(PYTHON) -m pytest tests/ -v --cov=app --cov-report=term-missing

lint:
	$(PYTHON) -m ruff check app tests scripts
	$(PYTHON) -m ruff format --check app tests scripts

lint-fix:
	$(PYTHON) -m ruff check --fix app tests scripts
	$(PYTHON) -m ruff format app tests scripts

typecheck:
	$(PYTHON) -m mypy app

all: lint typecheck test

migrate:
	alembic upgrade head

migrate-new:
	@read -p "Migration message: " msg; alembic revision --autogenerate -m "$$msg"

up:
	docker compose -f docker/docker-compose.yml up --build

down:
	docker compose -f docker/docker-compose.yml down

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

run:
	uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
