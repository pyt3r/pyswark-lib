.PHONY: help sync lock test test-integration lint fmt build clean docs docs-html docs-pdf docs-latex

PKG ?=

help:
	@echo "Targets:"
	@echo "  sync              Create or update .venv and .venv-ide (all workspace packages)"
	@echo "  lock              Refresh uv.lock"
	@echo "  test              Run unit tests (PKG=<member> to limit to one package)"
	@echo "  test-integration  Run Google Drive integration tests (local only)"
	@echo "  lint              Ruff check"
	@echo "  fmt               Ruff format"
	@echo "  build             Build sdists and wheels (PKG=<member> to limit)"
	@echo "  docs-html         Build Sphinx HTML docs"
	@echo "  clean             Remove build artifacts and test caches"

sync:
	uv sync --all-packages
	UV_PROJECT_ENVIRONMENT=.venv-ide uv sync --all-packages --group ide

lock:
	uv lock

test:
ifeq ($(PKG),)
	uv run pytest
else
	uv run pytest $(PKG)/tests
endif

test-integration:
	uv run pytest --override-ini="addopts=" pyswark-package/tests/integration

lint:
	uv run ruff check .

fmt:
	uv run ruff format .

build:
ifeq ($(PKG),)
	uv build --all-packages
else
	uv build --package $(PKG)
endif

docs: docs-html

docs-html:
	uv run --group docs sphinx-build -b html rtd/source rtd/build/html
	open rtd/build/html/index.html

docs-pdf:
	uv run --group docs sphinx-build -b pdf rtd/source rtd/build

docs-latex:
	uv run --group docs sphinx-build -M latexpdf rtd/source rtd/build

clean:
	rm -rf .pytest_cache .ruff_cache .coverage htmlcov coverage.xml
	rm -rf rtd/build rtd/source/examples
	find . -type d \( -name __pycache__ -o -name "*.egg-info" -o -name dist \) -prune -exec rm -rf {} +
