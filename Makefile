.PHONY: lint test

lint:
	uv run ruff check src tests
	uv run ty check

test:
	uv run pytest
