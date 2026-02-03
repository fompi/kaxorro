# Comandos

## Sintaxis flexible

Kaxorro soporta sintaxis flexible donde el comando y el cliente pueden aparecer en cualquier orden:

```bash
# Todas estas son equivalentes:
kaxorro acme vms
kaxorro vms acme
kaxorro list acme vms

# Lo mismo aplica para otros comandos:
kaxorro acme list providers
kaxorro list providers acme
kaxorro providers acme list
```

## Comandos globales

### list / ls

Lista todos los clientes configurados.

```bash
kaxorro list
kaxorro ls           # Sinónimo de list
```

**Variantes con subcomandos:**

```bash
kaxorro list providers           # Providers configurados de TODOS los clientes
kaxorro list services            # Services configurados de TODOS los clientes
kaxorro list providers acme      # Providers configurados solo de "acme"
kaxorro list acme providers      # Equivalente al anterior
```

### enroll

Crea y configura un nuevo cliente.

```bash
kaxorro enroll <nombre>
kaxorro enroll              # Pregunta el nombre interactivamente
```

### cancel

Cancela (elimina) un cliente y toda su configuración.

```bash
kaxorro cancel <nombre>           # Pide confirmación
kaxorro cancel <nombre> --yes     # Sin confirmación
kaxorro cancel <nombre> --force   # Fuerza eliminación
kaxorro cancel                    # Pregunta el nombre interactivamente
```

!!! tip "Control de confirmación"
    Usa la variable `KAXORRO_CONFIRM=never` para no preguntar nunca.

### providers

Lista proveedores disponibles para configurar.

```bash
kaxorro providers
```

### services

Lista servicios disponibles para configurar.

```bash
kaxorro services
```

### vms / hosts / domains / pcs

Consultas de inventario globales (todos los clientes):

```bash
kaxorro vms              # VMs de TODOS los clientes
kaxorro hosts            # Hosts de TODOS los clientes
kaxorro domains          # Dominios de TODOS los clientes
kaxorro pcs              # Servidores físicos de TODOS los clientes
```

### doctor

Verifica credenciales de todos los clientes.

```bash
kaxorro doctor
kaxorro doctor acme      # Solo un cliente
```

### export / import

Exporta e importa configuración.

```bash
# Exportar
kaxorro export backup.yaml
kaxorro export backup.yaml --password <contraseña>

# Importar
kaxorro import backup.yaml
kaxorro import backup.yaml --password
kaxorro import backup.yaml --merge
```

## Comandos de cliente

### info

Muestra información del cliente.

```bash
kaxorro <cliente> info
kaxorro <cliente>              # Sin subcomando también muestra info
```

### add

Añade un proveedor (modo interactivo).

```bash
kaxorro <cliente> add cloudflare
kaxorro <cliente> add xcp-ng:datacenter1
```

### rm

Elimina un proveedor.

```bash
kaxorro <cliente> rm cloudflare
```

### use

Vincula proveedores a servicios.

```bash
kaxorro <cliente> use domains cloudflare
kaxorro <cliente> use domains +aws-route53  # Añadir
```

### forget

Elimina vinculación de servicio.

```bash
kaxorro <cliente> forget domains
```

## Consultas de servicios (ámbito local)

### domains

Lista dominios/zonas DNS del cliente.

```bash
kaxorro <cliente> domains
kaxorro <cliente> domains --filter "status=active"
```

### hosts

Lista registros DNS de un dominio.

```bash
kaxorro <cliente> hosts ejemplo.com
kaxorro <cliente> hosts ejemplo.com --filter "type=A"
```

### vms

Lista máquinas virtuales del cliente.

```bash
kaxorro <cliente> vms
kaxorro <cliente> vms --filter "status=running"
```

### pcs

Lista servidores físicos del cliente.

```bash
kaxorro <cliente> pcs
kaxorro <cliente> pcs --format=name,ip,product
```

## Opciones de salida

Las opciones de salida controlan el formato de los resultados. Son mutuamente excluyentes.

| Opción | Alias | Descripción |
|--------|-------|-------------|
| `--output=pretty` | `-P`, `--pretty` | Formato bonito para humanos (por defecto) |
| `--output=json` | `-J`, `--json` | Salida JSON |
| `--output=text[=DELIM]` | `-T`, `--clean-text[=DELIM]` | Texto limpio para parsear (tab por defecto) |
| `--output=no-ansi` | `-A`, `--no-color` | Como pretty pero sin colores ANSI |

**Ejemplos:**

```bash
kaxorro acme vms -J              # JSON
kaxorro acme vms --output=json   # Equivalente
kaxorro acme vms -T              # Texto con tabs
kaxorro acme vms -T=,            # Texto con comas
kaxorro acme vms -A              # Sin colores
```

## Opciones de campos

Controlan qué campos mostrar. Son mutuamente excluyentes.

| Opción | Alias | Descripción |
|--------|-------|-------------|
| `--single[=FIELD]` | `-1` | Solo el campo principal (o el especificado) |
| `--format FIELDS` | | Campos específicos (separados por coma) |
| `--full` | `-F` | Todos los campos |

**Ejemplos:**

```bash
kaxorro acme domains -1          # Solo nombres
kaxorro acme domains -1=id       # Solo IDs
kaxorro acme vms --format=name,ip,status
kaxorro acme pcs --full
```

## Opciones de filtrado

| Opción | Descripción |
|--------|-------------|
| `--filter / -f` | Filtrar resultados (e.g., `status=active`) |
| `--grep / -g` | Buscar en todos los campos |
| `--refresh / -r` | Ignorar caché |
| `--watch / -w N` | Refrescar cada N segundos |
| `--debug / -d` | Modo debug |
