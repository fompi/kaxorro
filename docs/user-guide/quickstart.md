# Inicio Rápido

## 1. Crear un cliente

```bash
kaxorro enroll acme
```

Un cliente agrupa proveedores y define qué proveedor usar para cada servicio.

## 2. Añadir proveedores

```bash
# Modo interactivo (te pide credenciales)
kaxorro acme add cloudflare
kaxorro acme add hetzner-cloud
```

!!! tip "Ayuda con credenciales"
    Durante el proceso interactivo, escribe `?` para abrir la página de ayuda del proveedor.

## 3. Consultar servicios

```bash
# Listar dominios
kaxorro acme domains

# Listar VMs
kaxorro acme vms

# Listar registros DNS de un dominio
kaxorro acme hosts ejemplo.com

# Listar servidores físicos
kaxorro acme pcs
```

## 4. Filtrar resultados

```bash
# Por campo exacto
kaxorro acme vms --filter "status=running"

# Búsqueda en todos los campos
kaxorro acme domains --grep "example"

# Combinar filtros
kaxorro acme vms --filter "status=running" --grep "prod"
```

## 5. Opciones de salida

```bash
# Campos específicos
kaxorro acme vms --format=name,ip,status

# Solo el campo principal
kaxorro acme domains -1

# Todos los campos
kaxorro acme vms --full

# JSON
kaxorro acme domains -J

# Texto para scripts (separado por tabs)
kaxorro acme vms -T

# Sin colores ANSI
kaxorro acme domains -A
```

## 6. Consultas globales

```bash
# VMs de TODOS los clientes
kaxorro vms

# Dominios de TODOS los clientes
kaxorro domains
```

## 7. Sintaxis flexible

El cliente y el comando pueden ir en cualquier orden:

```bash
# Todas estas son equivalentes:
kaxorro acme vms
kaxorro vms acme
```

## Siguiente paso

Ver [Comandos](commands.md) para la referencia completa.
