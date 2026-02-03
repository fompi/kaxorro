# Contribuir

## Configuración del entorno

```bash
# Clonar
git clone https://github.com/yourusername/kaxorro.git
cd kaxorro

# Instalar con dependencias de desarrollo
pip install -e ".[dev]"

# Instalar pre-commit hooks
pre-commit install
```

## Ejecutar tests

```bash
# Todos los tests
pytest

# Con cobertura
pytest --cov=kaxorro --cov-report=term-missing

# Tests específicos
pytest tests/test_config.py -v
```

## Linting

```bash
# Ruff (linter + formatter)
ruff check src/ tests/
ruff format src/ tests/

# Type checking
mypy src/kaxorro
```

## Documentación

```bash
# Servidor local
mkdocs serve

# Build
mkdocs build
```

## Estructura del proyecto

```
kaxorro/
├── src/kaxorro/
│   ├── __init__.py
│   ├── cli.py           # Interfaz de línea de comandos
│   ├── config.py        # Gestión de configuración
│   ├── cache.py         # Sistema de caché
│   ├── logging.py       # Logging estructurado
│   ├── ratelimit.py     # Rate limiting
│   ├── services/        # Capa de agregación
│   └── providers/       # Proveedores de datos
│       ├── base.py
│       ├── cloudflare.py
│       ├── hetzner_cloud.py
│       └── ...
├── tests/
├── docs/
└── pyproject.toml
```

## Añadir un nuevo proveedor

1. Crear `src/kaxorro/providers/nuevo_proveedor.py`:

```python
from .base import BaseProvider

class NuevoProvider(BaseProvider):
    PROVIDER_ID = "nuevo"
    PROVIDER_NAME = "Nuevo Proveedor"

    def test_connection(self) -> bool:
        # Verificar credenciales
        ...

    def get_domains(self):
        # Implementar si aplica
        raise NotImplementedError

    def get_vms(self):
        # Implementar si aplica
        ...
```

2. Registrar en `src/kaxorro/registry.py`

3. Actualizar `src/kaxorro/providers/__init__.py`

4. Añadir tests en `tests/test_providers/`

## Convenciones

- **Código**: PEP 8, type hints, docstrings Google style
- **Commits**: Conventional Commits (`feat:`, `fix:`, `docs:`, etc.)
- **Tests**: pytest, mocks para APIs externas
