.PHONY: setup run test lint format check

PORT ?= 8050

setup:
	uv sync --locked

run:
	uv run uvicorn planning_validator.main:app --reload --port $(PORT)

test:
	uv run pytest --cov=planning_validator --cov-report=term-missing

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff check --fix .
	uv run ruff format .

check: lint test