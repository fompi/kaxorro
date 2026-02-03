# Arquitectura

## Visión general

```
┌─────────────────────────────────────────────────────────┐
│                         CLI                              │
│                      (cli.py)                            │
└─────────────────────────┬───────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────┐
│                      Services                            │
│                   (services/)                            │
│  - Agregación de resultados                             │
│  - Ejecución paralela/async                             │
│  - Caching                                              │
└─────────────────────────┬───────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────┐
│                     Providers                            │
│                    (providers/)                          │
│  - BaseProvider / AsyncBaseProvider                      │
│  - Cloudflare, Hetzner, AWS, XCP-ng                     │
└─────────────────────────┬───────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────┐
│                   HTTP / APIs                            │
│  - httpx (sync + async)                                 │
│  - Rate limiting                                        │
│  - Retry con backoff                                    │
└─────────────────────────────────────────────────────────┘
```

## Componentes principales

### CLI (`cli.py`)

- Interfaz typer con comandos y subcomandos
- Manejo de opciones globales y por comando
- Output con rich (tablas, colores, paneles)

### Config (`config.py`)

- Carga/guarda YAML
- Gestión de clientes y proveedores
- Aliases y vinculaciones de servicios

### Services (`services/`)

- `query_service()`: consulta síncrona
- `query_service_async()`: consulta asíncrona
- Agregación de múltiples proveedores
- Integración con caché

### Providers (`providers/`)

- `BaseProvider`: clase base con interfaz común
- `AsyncBaseProvider`: versión async
- Cada proveedor implementa los servicios que soporta

### Cache (`cache.py`)

- TTL configurable
- Límites de tamaño y entradas
- Almacenamiento en `~/.kaxorro/cache/`

### Rate Limiting (`ratelimit.py`)

- Algoritmo Token Bucket
- Buckets por proveedor
- Thread-safe

### Logging (`logging.py`)

- structlog para logging estructurado
- Mascarado automático de secretos
- Salida JSON opcional

## Flujo de una consulta

```
1. CLI recibe comando
   │
2. Carga configuración del cliente
   │
3. Obtiene proveedores para el servicio
   │
4. Verifica caché
   │  ├─ Hit → Retorna datos cacheados
   │  └─ Miss → Continúa
   │
5. Para cada proveedor:
   │  ├─ Obtiene credenciales
   │  ├─ Aplica rate limiting
   │  ├─ Realiza petición HTTP
   │  └─ Procesa respuesta
   │
6. Agrega resultados
   │
7. Aplica filtros
   │
8. Guarda en caché
   │
9. Formatea salida
```

## Patrones de diseño

### Context Manager

Los proveedores usan context managers para gestión de recursos:

```python
with provider:
    data = provider.get_vms()
```

### Factory

`create_provider()` crea instancias según el ID:

```python
provider = create_provider("cloudflare", credentials)
```

### Strategy

Cada proveedor implementa su propia estrategia para los servicios.

### Template Method

`BaseProvider` define el esqueleto, subclases implementan detalles.
