# Filtros y Búsqueda

## Expresiones de filtro

Usa `--filter` o `-f` para filtrar resultados por campo.

```bash
kaxorro acme vms --filter "status=running"
kaxorro acme domains --filter "status=active"
```

### Operadores

| Operador | Descripción | Ejemplo |
|----------|-------------|---------|
| `=` | Igual | `status=running` |
| `!=` | Distinto | `status!=off` |
| `>` | Mayor que | `ttl>300` |
| `<` | Menor que | `ttl<3600` |
| `~` | Regex | `name~^api\.` |
| `^` | Empieza con | `name^web` |
| `$` | Termina con | `name$com` |
| `*` | Contiene | `name*prod` |

### Múltiples filtros (AND)

```bash
kaxorro acme vms --filter "status=running" --filter "type=cx21"
```

## Búsqueda global (grep)

Usa `--grep` o `-g` para buscar en todos los campos.

```bash
kaxorro acme domains --grep "example"
kaxorro acme vms --grep "192.168"
```

## Combinar filtros

```bash
# Filtro + grep
kaxorro acme vms --filter "status=running" --grep "prod"

# Múltiples filtros + grep
kaxorro acme hosts example.com --filter "type=A" --grep "api"
```

## Ejemplos prácticos

```bash
# Dominios activos que contengan "example"
kaxorro acme domains --filter "status=active" --grep "example"

# VMs en ejecución con "web" en el nombre
kaxorro acme vms --filter "status=running" --filter "name*web"

# Registros DNS tipo A que empiecen con "api"
kaxorro acme hosts ejemplo.com --filter "type=A" --filter "name^api"

# Servidores con TTL mayor a 1 hora
kaxorro acme hosts ejemplo.com --filter "ttl>3600"

# Regex: registros que coincidan con patrón
kaxorro acme hosts ejemplo.com --filter "name~^(api|www)\."
```

## Campos por servicio

### domains

- `id`, `name`, `status`, `name_servers`, `provider`

### hosts

- `id`, `type`, `name`, `content`, `ttl`, `proxied`, `provider`

### vms

- `id`, `name`, `status`, `type`, `datacenter`, `ip`, `ipv6`, `image`, `provider`

### pcs

- `id`, `name`, `ip`, `product`, `datacenter`, `status`, `paid_until`, `provider`
