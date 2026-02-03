# Contributing to Kaxorro

Thank you for your interest in contributing to Kaxorro!

## Development Setup

1. Clone the repository:
   ```bash
   git clone https://github.com/yourusername/kaxorro.git
   cd kaxorro
   ```

2. Create a virtual environment:
   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Linux/macOS
   # or
   .venv\Scripts\activate     # Windows
   ```

3. Install development dependencies:
   ```bash
   pip install -e ".[dev]"
   ```

4. Install pre-commit hooks:
   ```bash
   pre-commit install
   ```

## Code Style

This project uses:
- **Ruff** for linting and formatting
- **mypy** for type checking

The pre-commit hooks will automatically check and format your code. You can also run them manually:

```bash
# Run all pre-commit hooks
pre-commit run --all-files

# Run ruff linter
ruff check src/ tests/

# Run ruff formatter
ruff format src/ tests/

# Run mypy
mypy src/kaxorro
```

## Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=kaxorro --cov-report=html

# Run specific test file
pytest tests/test_config.py

# Run specific test
pytest tests/test_config.py::TestConfig::test_create_client
```

## Project Structure

```
kaxorro/
├── src/kaxorro/           # Main package
│   ├── cli.py             # CLI commands (Typer)
│   ├── config.py          # Configuration management
│   ├── cache.py           # Query result caching
│   ├── filters.py         # Filter expressions
│   ├── output.py          # Output formatting (Rich)
│   ├── registry.py        # Provider/service registry
│   ├── providers/         # Provider implementations
│   │   ├── base.py        # Base provider class
│   │   ├── cloudflare.py
│   │   ├── hetzner_cloud.py
│   │   └── ...
│   └── services/          # Service aggregation layer
├── tests/                 # Test suite
└── docs/                  # Documentation (if applicable)
```

## Adding a New Provider

1. Create a new file in `src/kaxorro/providers/`:
   ```python
   # src/kaxorro/providers/my_provider.py
   from typing import Any, Dict, List
   from .base import BaseProvider

   class MyProvider(BaseProvider):
       PROVIDER_ID = "my-provider"
       PROVIDER_NAME = "My Provider"

       def __init__(self, credentials: Dict[str, str], test_mode: bool = False):
           super().__init__(credentials, test_mode)
           # Initialize your provider

       def test_connection(self) -> bool:
           # Test if credentials are valid
           pass

       def get_domains(self) -> List[Dict[str, Any]]:
           # Implement if provider supports domains
           pass
   ```

2. Register the provider in `src/kaxorro/registry.py`:
   ```python
   PROVIDERS["my-provider"] = {
       "name": "My Provider",
       "services": ["domains"],  # Services it supports
       "credentials": ["api_key"],
       "credential_prompts": {"api_key": "API Key"},
       "help_url": "https://example.com/api-docs",
       "help_text": "Get your API key from...",
   }
   ```

3. Register in the factory (`src/kaxorro/providers/__init__.py`):
   ```python
   from .my_provider import MyProvider
   # Add to PROVIDER_CLASSES dict
   ```

4. Add tests in `tests/test_providers/test_my_provider.py`

## Commit Messages

Follow conventional commit format:
- `feat:` New feature
- `fix:` Bug fix
- `docs:` Documentation changes
- `test:` Test changes
- `refactor:` Code refactoring
- `chore:` Maintenance tasks

Examples:
```
feat: add OVH provider support
fix: handle empty DNS records in Cloudflare
docs: update installation instructions
test: add tests for cache expiration
```

## Pull Request Process

1. Create a feature branch from `main`
2. Make your changes
3. Ensure tests pass: `pytest`
4. Ensure linting passes: `pre-commit run --all-files`
5. Update CHANGELOG.md if applicable
6. Submit a pull request

## Questions?

Feel free to open an issue for any questions or discussions.
