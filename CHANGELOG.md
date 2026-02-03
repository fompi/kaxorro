# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.5.1] - 2025-02-04

### Added
- **Flexible command syntax**: Commands and client names can appear in any order
  - `kaxorro acme vms`, `kaxorro vms acme`, and `kaxorro list acme vms` are all equivalent
- **Global inventory queries**: `kaxorro vms`, `kaxorro hosts`, `kaxorro domains`, `kaxorro pcs` query ALL clients
- **Unified output options** with `--output` parameter and aliases:
  - `-P/--pretty` or `--output=pretty`: Rich formatted tables (default)
  - `-J/--json` or `--output=json`: JSON output
  - `-T/--clean-text` or `--output=text[=DELIM]`: Plain text for shell parsing
  - `-A/--no-color` or `--output=no-ansi`: Tables without ANSI colors
- **New `--single/-1` option** replacing `--simple`:
  - `-1` outputs only the primary field
  - `-1=field` outputs a specific field
- **List subcommands**: `kaxorro list providers`, `kaxorro list services` show configured items across clients
- **Command synonym**: `ls` as alias for `list`

### Changed
- **Renamed `new` to `enroll`**: Create new clients with `kaxorro enroll <name>`
- **Renamed `remove` to `cancel`**: Cancel clients with `kaxorro cancel <name>`
- **Renamed `--simple/-s` to `--single/-1`**: More intuitive naming
- Output option short flags changed: `-j` → `-J`, new `-P`, `-T`, `-A`
- `enroll` and `cancel` without client name now prompt interactively

### Removed
- **Removed `alias` command**: Aliases are now managed directly in config file

### Fixed
- Options validation: mutually exclusive options (`-P/-J/-T/-A` and `--single/--format/--full`) now properly error

## [0.5.0] - 2025-02-03

### Added
- **New `remove` command** for deleting clients
  - Replaces deprecated `delete`/`kill` subcommands
  - `--yes/-y` flag to skip confirmation
  - `--force/-f` flag to force removal
  - `KAXORRO_CONFIRM` env var for confirmation behavior (always/never/ask)
- **MkDocs documentation** with Material theme
  - User guide: installation, quickstart, configuration, commands
  - API reference with mkdocstrings (autodoc from docstrings)
  - Development guide: contributing, architecture
- **Comprehensive docstrings** (Google style) for all core modules
- Documentation dependencies in pyproject.toml

### Changed
- Deprecated `kaxorro <client> delete` and `kaxorro <client> kill` commands
- Updated shell.nix with development dependencies

## [0.4.0] - 2025-02-03

### Added
- **Structured logging** with [structlog](https://www.structlog.org/)
  - Automatic secret masking (tokens, passwords, API keys)
  - JSON output mode for log aggregation
  - Rotating file logging (5MB max, 3 backups)
- **Rate limiting** with configurable Token Bucket algorithm
  - Per-provider rate limiting buckets
  - Configurable requests per second and burst size
  - Thread-safe implementation
- **Async/parallel execution** for multi-provider queries
  - `query_service_async()` for async queries with `asyncio`
  - `--parallel` flag for parallel execution with threads
  - `AsyncBaseProvider` base class for native async providers
- Pre-commit hooks configuration (`.pre-commit-config.yaml`)
- EditorConfig for consistent formatting (`.editorconfig`)
- GitHub Actions CI workflow for automated testing and linting
- Ruff linter and formatter configuration
- Comprehensive test suite with high coverage
  - Tests for `output`, `export`, `services`, `http`, `registry` modules
  - Tests for rate limiting, logging, debug, CLI
  - Tests for async services and provider base classes
  - Tests for XCP-ng provider
- Configurable SSL verification for XCP-ng provider (`verify_ssl` credential option)
- New `cpu_info` field for physical servers (pcs) in XCP-ng provider
- CONTRIBUTING.md guide

### Changed
- Updated `.gitignore` to include `.kaxorro.yaml`, testing artifacts, and linter caches
- Fixed `RetryConfig.retry_on_status` to use proper dataclass field with default factory
- XCP-ng provider now logs when SSL verification is disabled
- Updated dependencies: added `structlog`, `pytest-asyncio`

### Removed
- Unused `ProviderNotFoundError` exception

## [0.3.0] - 2025-01-15

### Added
- Cache system with configurable TTL
- Filter expressions with operators (`=`, `!=`, `>`, `<`, `~`, `^`, `$`, `*`)
- AWS Route53 provider
- XCP-ng/Xen provider with multi-instance support
- Export/import with optional encryption (requires `cryptography` package)
- Watch mode for continuous monitoring
- Doctor command for credential validation
- Client aliases support

### Changed
- Renamed project from `clientdata` to `kaxorro`
- Multi-provider architecture with service abstraction layer

## [0.2.0] - 2025-01-01

### Added
- Hetzner Robot provider for dedicated servers
- `--format` option for custom column selection
- `--simple` and `--full` output modes

## [0.1.0] - 2024-12-15

### Added
- Initial release
- Cloudflare provider (domains, hosts)
- Hetzner Cloud provider (vms)
- Multi-client configuration
- YAML configuration file
- Rich terminal output with tables
