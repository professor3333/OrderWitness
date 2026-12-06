# Convenience targets. Every target is a thin wrapper around a documented command.

.PHONY: reproduce check

## Fetch and verify every recipe's source, build the guest images, replay every published bundle.
reproduce:
	uv run python -m orderwitness.reproduce

## Lint, format check, strict type check and the full test suite.
check:
	uv run ruff check
	uv run ruff format --check
	uv run mypy
	uv run pytest
