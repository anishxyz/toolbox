lint:
	uv run ruff check --fix && uv run ruff format

test:
	uv run pytest

unify:
	python scripts/unify.py
