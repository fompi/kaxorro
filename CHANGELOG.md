# Changelog

## [0.1.2] - 2025-02-04

### Added
- `--version` / `-V` para mostrar versión
- Campos adicionales para VMs: `cpus`, `memory`, `disk`, `os`, `agent`, `rescue`, `locked`, `protected`, `backup_window`, `volumes`, `load_balancers`, `traffic_out`, `traffic_in`
- Versión de OS y agente para VMs de XCP-ng

### Changed
- Columnas por defecto de VMs: `name`, `status`, `cpus`, `memory`, `ip`, `datacenter`
- Opciones con argumento soportan espacio o `=`: `-g dom` y `-g=dom` son equivalentes
- Tablas muestran `...` al truncar valores largos

### Fixed
- Opciones como `--full` ya no se interpretan como nombre de cliente
- httpx/httpcore ya no muestran logs HTTP sin `--debug`
- Labels vacíos muestran `-` en vez de `{}`
- Valores numéricos `0` se muestran correctamente (no como `-`)
- Bordes de tabla restaurados

## [0.1.1] - 2025-02-04

### Fixed
- Versión dinámica en pyproject.toml desde `__init__.py`

## [0.1.0] - 2025-02-04

### Changed
- **BREAKING**: Requiere Python 3.14+
- Sintaxis moderna: PEP 758 (`except A, B:`), type hints sin `typing`
- Nix shell actualizado a Python 3.14

## [0.0.7] - 2025-02-04

### Added
- Help mejorado: `kaxorro`, `kaxorro help`, `kaxorro help <cmd>`
- 95% test coverage (547 tests)

## [0.0.6] - 2025-02-04

### Changed
- **Renamed**: `new` → `enroll`, `remove` → `cancel`, `--simple` → `--single/-1`
- Sintaxis flexible: `kaxorro acme vms` = `kaxorro vms acme`
- Consultas globales: `kaxorro vms` (todos los clientes)
- Output unificado: `-P` (pretty), `-J` (json), `-T` (text), `-A` (no-ansi)

### Removed
- Comando `alias` (gestionar en config)

## [0.0.5] - 2025-02-03

### Added
- Comando `remove` para eliminar clientes
- Docstrings Google style

## [0.0.4] - 2025-02-03

### Added
- Logging estructurado (structlog) con mascarado de secretos
- Rate limiting (Token Bucket)
- Ejecución async/parallel
- Tests, CI, pre-commit hooks

## [0.0.3] - 2025-01-15

### Added
- Cache con TTL configurable
- Filtros: `=`, `!=`, `>`, `<`, `~`, `^`, `$`, `*`
- Proveedores: AWS Route53, XCP-ng
- Export/import, watch mode, doctor command

### Changed
- Renombrado: `clientdata` → `kaxorro`

## [0.0.2] - 2025-01-01

### Added
- Proveedor Hetzner Robot
- `--format`, `--simple`, `--full`

## [0.0.1] - 2024-12-15

### Added
- Release inicial
- Proveedores: Cloudflare, Hetzner Cloud
- Multi-cliente, YAML config, Rich tables
