# kaxorro

CLI para consultar infraestructura desde múltiples proveedores.

**Requiere Python 3.14+**

## Instalación

```bash
# Con Nix (recomendado)
nix-shell
kaxorro help

# Con pip
pip install kaxorro
```

## Inicio rápido

```bash
# Crear cliente
kaxorro enroll acme

# Añadir proveedores (interactivo)
kaxorro acme add cloudflare
kaxorro acme add hetzner-cloud

# Consultar
kaxorro acme domains
kaxorro acme vms
kaxorro acme hosts example.com
```

## Sintaxis flexible

```bash
# Todas equivalentes:
kaxorro acme vms
kaxorro vms acme
kaxorro list acme vms

# Consulta global (todos los clientes):
kaxorro vms
kaxorro domains
```

## Proveedores

| Proveedor | Servicios | Credenciales |
|-----------|-----------|--------------|
| `cloudflare` | domains, hosts | api_token |
| `hetzner-cloud` | vms | token |
| `hetzner-robot` | pcs | user, password |
| `aws-route53` | domains, hosts | access_key_id, secret_access_key, region |
| `xcp-ng` | vms, pcs | url, user, password |

## Opciones de salida

```bash
kaxorro acme domains              # Tabla con colores (default)
kaxorro acme domains -J           # JSON
kaxorro acme domains -T           # Texto plano (tab-delimited)
kaxorro acme domains -1           # Solo campo principal
kaxorro acme domains -1=status    # Solo campo específico
kaxorro acme domains --full       # Todas las columnas
kaxorro -V                        # Mostrar versión
```

## Filtros

```bash
kaxorro acme vms -f status=running            # filtro por campo
kaxorro acme domains -f "name$com"            # termina en "com"
kaxorro acme vms -f "name~^web"               # regex
kaxorro acme vms -g prod                      # buscar en todos los campos
kaxorro acme vms -g prod -J                   # combinar opciones
```

## Otros comandos

```bash
kaxorro list                 # Listar clientes
kaxorro providers            # Proveedores disponibles
kaxorro services             # Servicios disponibles
kaxorro doctor               # Verificar credenciales
kaxorro cancel acme          # Eliminar cliente
kaxorro export backup.yaml   # Exportar config
kaxorro import backup.yaml   # Importar config
```

## Variables de entorno

| Variable | Descripción |
|----------|-------------|
| `KAXORRO_DEBUG` | Activa modo debug |
| `KAXORRO_CLIENT` | Cliente por defecto |
| `KAXORRO_CONFIG` | Ruta al config |
| `KAXORRO_CACHE_TTL` | TTL de caché (segundos) |

## Configuración

`~/.kaxorro.yaml`:

```yaml
clients:
  acme:
    providers:
      cloudflare:
        api_token: "token"
      hetzner-cloud:
        token: "token"
    use:
      domains: [cloudflare]
      vms: [hetzner-cloud]
```

## Desarrollo

```bash
nix-shell
make test      # Tests
make lint      # Linter
make docs      # Documentación
make clean     # Limpiar
```

## Licencia

MIT
