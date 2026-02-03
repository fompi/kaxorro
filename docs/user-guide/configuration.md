# Configuración

## Archivo de configuración

La configuración se guarda en `~/.kaxorro.yaml`:

```yaml
clients:
  acme:
    providers:
      cloudflare:
        api_token: "tu_token"
      hetzner-cloud:
        token: "tu_token"
      xcp-ng:datacenter1:
        url: "https://192.168.1.100"
        user: "root"
        password: "tu_password"
    use:
      domains:
        - cloudflare
      vms:
        - hetzner-cloud
        - xcp-ng:datacenter1

aliases:
  a: acme
```

## Variables de entorno

| Variable | Descripción | Ejemplo |
|----------|-------------|---------|
| `KAXORRO_DEBUG` | Activa modo debug | `KAXORRO_DEBUG=1` |
| `KAXORRO_CLIENT` | Cliente por defecto | `KAXORRO_CLIENT=acme` |
| `KAXORRO_CONFIG` | Ruta al config | `KAXORRO_CONFIG=/path/to/config.yaml` |
| `KAXORRO_CACHE_TTL` | TTL de caché (segundos) | `KAXORRO_CACHE_TTL=600` |
| `KAXORRO_CONFIRM` | Modo de confirmación | `KAXORRO_CONFIRM=never` |
| `KAXORRO_LOG_JSON` | Logs en formato JSON | `KAXORRO_LOG_JSON=1` |
| `NO_COLOR` | Desactiva colores | `NO_COLOR=1` |

## Vincular servicios

Por defecto, kaxorro usa todos los proveedores disponibles para cada servicio. Puedes especificar qué proveedores usar:

```bash
# Usar solo cloudflare para domains
kaxorro acme use domains cloudflare

# Añadir otro proveedor
kaxorro acme use domains +aws-route53

# Ver vinculaciones actuales
kaxorro acme info
```

## Caché

Los resultados se cachean automáticamente (TTL: 5 minutos por defecto).

```bash
# Forzar refresh
kaxorro acme domains --refresh

# Cambiar TTL
kaxorro acme domains --cache-ttl 600

# Sin caché
kaxorro acme domains --cache-ttl 0
```

### Límites de caché

| Parámetro | Por defecto | Descripción |
|-----------|-------------|-------------|
| TTL | 300s | Tiempo de vida |
| Max entries | 100 | Número máximo de entradas |
| Max size | 50 MB | Tamaño máximo total |

## Ejecución paralela

```bash
# Consulta paralela (múltiples proveedores)
kaxorro acme domains --parallel

# Limitar workers
kaxorro acme domains --parallel --workers 2
```

## Rate Limiting

kaxorro incluye rate limiting configurable:

| Parámetro | Por defecto |
|-----------|-------------|
| requests_per_second | 10.0 |
| burst_size | 20 |

Ver [Rate Limiting API](../api/ratelimit.md) para configuración programática.

## Debug

```bash
# Activar debug
kaxorro acme domains --debug

# Debug con log a archivo
kaxorro acme domains --debug --debug-file

# Via variable de entorno
KAXORRO_DEBUG=1 kaxorro acme domains
```
