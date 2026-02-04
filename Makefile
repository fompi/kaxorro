# Kaxorro Makefile
# Requires: nix-shell for all commands

.PHONY: help clean test lint format docs serve-docs install check all

help:
	@echo "Kaxorro - Available targets:"
	@echo ""
	@echo "  make test       Run tests with coverage"
	@echo "  make lint       Run ruff linter"
	@echo "  make format     Format code with ruff"
	@echo "  make check      Run lint + test"
	@echo "  make docs       Build documentation"
	@echo "  make serve-docs Serve documentation locally"
	@echo "  make clean      Remove generated files"
	@echo "  make install    Install pre-commit hooks"
	@echo "  make all        clean + check + docs"
	@echo ""
	@echo "All commands run inside nix-shell automatically."

# Clean all generated files (excludes .venv*)
clean:
	@echo "Cleaning generated files..."
	@find . -path "./.venv*" -prune -o -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
	@find . -path "./.venv*" -prune -o -name "*.pyc" -exec rm -f {} + 2>/dev/null || true
	@find . -path "./.venv*" -prune -o -name "*.pyo" -exec rm -f {} + 2>/dev/null || true
	@find . -path "./.venv*" -prune -o -name "*.egg-info" -type d -exec rm -rf {} + 2>/dev/null || true
	@rm -rf htmlcov .coverage .pytest_cache .mypy_cache .ruff_cache build dist site 2>/dev/null || true
	@echo "Done."

# Run tests with coverage
test:
	nix-shell --run "pytest tests/ -v --cov=kaxorro --cov-report=term-missing"

# Run linter
lint:
	nix-shell --run "ruff check src/ tests/"

# Format code
format:
	nix-shell --run "ruff format src/ tests/"

# Run lint + test
check: lint test

# Generate docs stubs and build documentation
docs:
	@mkdir -p docs
	@echo '--8<-- "README.md"' > docs/index.md
	@echo '# API Reference' > docs/api.md
	@echo '' >> docs/api.md
	@echo '::: kaxorro.config' >> docs/api.md
	@echo '::: kaxorro.services' >> docs/api.md
	@echo '::: kaxorro.cache' >> docs/api.md
	@echo '::: kaxorro.ratelimit' >> docs/api.md
	@echo '::: kaxorro.logging' >> docs/api.md
	@echo '::: kaxorro.providers.base' >> docs/api.md
	@echo '::: kaxorro.providers.cloudflare' >> docs/api.md
	@echo '::: kaxorro.providers.hetzner_cloud' >> docs/api.md
	@echo '::: kaxorro.providers.hetzner_robot' >> docs/api.md
	@echo '::: kaxorro.providers.aws_route53' >> docs/api.md
	@echo '::: kaxorro.providers.xcp_ng' >> docs/api.md
	nix-shell --run "mkdocs build"
	@rm -rf docs

# Serve documentation locally
serve-docs:
	@mkdir -p docs
	@echo '--8<-- "README.md"' > docs/index.md
	@echo '# API Reference' > docs/api.md
	@echo '::: kaxorro.config' >> docs/api.md
	@echo '::: kaxorro.services' >> docs/api.md
	@echo '::: kaxorro.cache' >> docs/api.md
	@echo '::: kaxorro.ratelimit' >> docs/api.md
	@echo '::: kaxorro.logging' >> docs/api.md
	@echo '::: kaxorro.providers.base' >> docs/api.md
	nix-shell --run "mkdocs serve"
	@rm -rf docs

# Install pre-commit hooks
install:
	nix-shell --run "pre-commit install"

# Full build: clean + check + docs
all: clean check docs
