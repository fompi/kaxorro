# kaxorro

CLI para gestionar infraestructura de clientes desde múltiples proveedores.

[![CI](https://github.com/yourusername/kaxorro/workflows/CI/badge.svg)](https://github.com/yourusername/kaxorro/actions)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)

## Instalación

### Con pip

```bash
pip install kaxorro
```

### Con Nix

```bash
nix-shell
kaxorro --help
```

### Desarrollo

```bash
git clone https://github.com/yourusername/kaxorro.git
cd kaxorro
pip install -e ".[dev]"
pre-commit install
```

### Dependencias opcionales

```bash
# AWS Route53 support
pip install kaxorro[aws]

# Config encryption
pip install kaxorro[crypto]

# All optional dependencies
pip install kaxorro[all]

# Development (includes all + test tools)
pip install kaxorro[dev]
```

## Conceptos

### Proveedores

Los proveedores son las fuentes de datos (Cloudflare, Hetzner, AWS, etc.). Cada proveedor puede ofrecer uno o más servicios.

| Proveedor | Servicios | Credenciales |
|-----------|-----------|--------------|
| `cloudflare` | domains, hosts | api_token |
| `hetzner-cloud` | vms | token |
| `hetzner-robot` | pcs | user, password |
| `aws-route53` | domains, hosts | access_key_id, secret_access_key, region |
| `xcp-ng` | vms, pcs | url, user, password |

> **Nota**: `xcp-ng` soporta múltiples instancias. Se pueden añadir varios hypervisors XCP-ng con nombres únicos (e.g., `xcp-ng:datacenter1`, `xcp-ng:prod`).

### Servicios

Los servicios son los tipos de recursos que puedes consultar:

| Servicio | Descripción | Proveedores |
|----------|-------------|-------------|
| `domains` | Dominios/zonas DNS | cloudflare, aws-route53 |
| `hosts` | Registros DNS | cloudflare, aws-route53 |
| `vms` | Máquinas virtuales | hetzner-cloud, xcp-ng |
| `pcs` | Servidores físicos | hetzner-robot, xcp-ng |

### Clientes

Un cliente es una configuración que agrupa proveedores y define qué proveedor usar para cada servicio.

---

## Variables de entorno

| Variable | Descripción | Ejemplo |
|----------|-------------|---------|
| `KAXORRO_DEBUG` | Activa modo debug | `KAXORRO_DEBUG=1` |
| `KAXORRO_CLIENT` | Cliente por defecto | `KAXORRO_CLIENT=acme` |
| `KAXORRO_CONFIG` | Ruta al config | `KAXORRO_CONFIG=/path/to/config.yaml` |
| `KAXORRO_CACHE_TTL` | TTL de caché (segundos) | `KAXORRO_CACHE_TTL=600` |
| `KAXORRO_CONFIRM` | Modo de confirmación | `KAXORRO_CONFIRM=never` |
| `KAXORRO_LOG_JSON` | Logs en formato JSON | `KAXORRO_LOG_JSON=1` |
| `KAXORRO_LOG_FILE` | Guardar logs a archivo | `KAXORRO_LOG_FILE=1` |
| `NO_COLOR` | Desactiva colores | `NO_COLOR=1` |

```bash
# Ejemplos de uso
KAXORRO_DEBUG=1 kaxorro acme domains
KAXORRO_CLIENT=acme kaxorro domains
```

---

## Comandos globales

```bash
# Listar clientes configurados
kaxorro list

# Crear nuevo cliente
kaxorro new micliente

# Listar proveedores disponibles
kaxorro providers

# Listar servicios disponibles
kaxorro services

# Verificar credenciales de todos los clientes
kaxorro doctor

# Gestionar aliases
kaxorro alias a=acme       # Crear alias
kaxorro alias              # Listar aliases
kaxorro alias -d a         # Eliminar alias

# Export/import configuración
kaxorro export backup.yaml
kaxorro export backup.yaml --encrypt
kaxorro import backup.yaml
kaxorro import backup.yaml --password
kaxorro import backup.yaml --merge  # Combina con config existente
```

## Comandos de cliente

```bash
# Ver info del cliente
kaxorro micliente info

# Eliminar cliente
kaxorro remove micliente           # Pide confirmación
kaxorro remove micliente --yes     # Elimina sin preguntar
kaxorro remove micliente --force   # Fuerza eliminación

# Añadir proveedor (interactivo)
kaxorro micliente add cloudflare

# Quitar proveedor
kaxorro micliente rm cloudflare
```

### Control de confirmación

El comportamiento de confirmación se puede controlar con la variable de entorno `KAXORRO_CONFIRM`:

| Valor | Descripción |
|-------|-------------|
| `ask` | Pide confirmación (por defecto) |
| `always` | Siempre pide confirmación |
| `never` | Nunca pide confirmación |

```bash
# Ejemplos
KAXORRO_CONFIRM=never kaxorro remove acme   # Elimina sin preguntar
KAXORRO_CONFIRM=always kaxorro remove acme  # Siempre pregunta
```

## Vincular servicios

```bash
# Usar cloudflare para domains
kaxorro micliente use domains cloudflare

# Añadir otro proveedor al servicio
kaxorro micliente use domains +aws-route53

# Dejar de usar un servicio
kaxorro micliente forget domains
```

## Consultar servicios

```bash
# Listar dominios
kaxorro micliente domains

# Listar registros DNS de un dominio
kaxorro micliente hosts ejemplo.com

# Listar VMs
kaxorro micliente vms

# Listar servidores físicos
kaxorro micliente pcs
```

### Opciones de salida

```bash
# Por defecto: columnas típicas
kaxorro micliente domains

# Todas las columnas
kaxorro micliente domains --full

# Solo el campo más típico
kaxorro micliente domains --simple
kaxorro micliente domains -s

# Formato personalizado
kaxorro micliente domains --format=name,status

# JSON (forzado)
kaxorro micliente domains --json

# Sin colores (útil en CI/scripts)
kaxorro micliente domains --no-color
```

### Filtros y búsqueda

```bash
# Filtrar por campo (operadores: =, !=, >, <, ~regex, ^starts, $ends, *contains)
kaxorro acme domains --filter "status=active"
kaxorro acme vms --filter "status=running"
kaxorro acme hosts example.com --filter "type=A"
kaxorro acme vms --filter "name^web"        # Empieza con "web"
kaxorro acme domains --filter "name$com"    # Termina con "com"
kaxorro acme vms --filter "name*prod"       # Contiene "prod"
kaxorro acme hosts example.com --filter "name~^api\." # Regex

# Múltiples filtros (AND)
kaxorro acme vms --filter "status=running" --filter "type=cx21"

# Buscar en todos los campos (grep)
kaxorro acme domains --grep "example"
kaxorro acme vms --grep "web"
kaxorro acme hosts example.com --grep "192.168"

# Combinar filtros y grep
kaxorro acme vms --filter "status=running" --grep "prod"
```

### Caché

Los resultados se cachean por defecto (TTL: 300 segundos).

```bash
# Usar caché (comportamiento por defecto)
kaxorro acme domains

# Forzar refresh (ignorar caché)
kaxorro acme domains --refresh
kaxorro acme domains -r

# Cambiar TTL de caché
kaxorro acme domains --cache-ttl 600

# Sin caché (TTL=0)
kaxorro acme domains --cache-ttl 0
```

### Watch mode

Refresca automáticamente cada N segundos:

```bash
# Refrescar cada 5 segundos
kaxorro acme vms --watch 5

# Combinar con filtros
kaxorro acme vms --watch 10 --filter "status=running"
```

### Debug y Logging

kaxorro usa logging estructurado con [structlog](https://www.structlog.org/) que incluye:

- **Mascarado automático de secretos**: tokens, passwords y API keys se ocultan en logs
- **Salida JSON opcional**: ideal para agregación de logs (ELK, Datadog, etc.)
- **Rotación de archivos**: logs a archivo con límite de 5MB y 3 backups

```bash
# Activar debug (muestra requests HTTP)
kaxorro acme domains --debug

# Debug con log a archivo (~/.kaxorro/kaxorro.log)
kaxorro acme domains --debug --debug-file

# Via variable de entorno
KAXORRO_DEBUG=1 kaxorro acme domains

# Logs en formato JSON (útil para log aggregation)
KAXORRO_LOG_JSON=1 kaxorro acme domains --debug
```

---

## Ejecución paralela y async

### Ejecución paralela (sync)

Cuando tienes múltiples proveedores para un servicio, puedes consultarlos en paralelo:

```bash
# Consulta paralela (más rápido con múltiples proveedores)
kaxorro acme domains --parallel

# Limitar número de workers
kaxorro acme domains --parallel --workers 2
```

### API async (programática)

Para uso programático, kaxorro ofrece una API async completa:

```python
import asyncio
from kaxorro.config import load_config
from kaxorro.services import query_service_async

async def main():
    config = load_config()
    client = config.get_client("acme")

    # Consulta async (ejecuta proveedores concurrentemente)
    domains = await query_service_async(client, "domains")
    print(f"Found {len(domains)} domains")

asyncio.run(main())
```

También hay un `AsyncBaseProvider` para implementar proveedores con soporte nativo async.

---

## Rate Limiting

kaxorro incluye rate limiting configurable para evitar superar los límites de las APIs:

| Parámetro | Por defecto | Descripción |
|-----------|-------------|-------------|
| `requests_per_second` | 10.0 | Peticiones por segundo |
| `burst_size` | 20 | Ráfaga máxima permitida |

El rate limiter usa el algoritmo **Token Bucket** que permite ráfagas controladas mientras mantiene un límite sostenido.

### Configuración programática

```python
from kaxorro.ratelimit import RateLimitConfig, get_rate_limiter

# Configuración global
config = RateLimitConfig(
    requests_per_second=5.0,  # 5 req/s máximo sostenido
    burst_size=10,            # hasta 10 en ráfaga
    enabled=True
)
limiter = get_rate_limiter(config)

# Desactivar rate limiting
config = RateLimitConfig(enabled=False)
```

### Rate limiting por proveedor

Cada proveedor tiene su propio bucket, evitando que un proveedor lento afecte a otros.

---

## Comando doctor

Verifica las credenciales de todos los clientes y proveedores:

```bash
kaxorro doctor
```

Ejemplo de salida:
```
╭─────────────────────────────────────────────────────────────────────────────╮
│                          Credential Health Check                            │
╰─────────────────────────────────────────────────────────────────────────────╯

Client: acme
  ✓ cloudflare        OK
  ✓ hetzner-cloud     OK
  ✓ hetzner-robot     OK

Client: other
  ✓ cloudflare        OK
  ✗ aws-route53       InvalidClientTokenId: The security token is invalid

Summary: 4/5 providers OK
```

---

## Aliases

Crea atajos para nombres de clientes largos:

```bash
# Crear alias
kaxorro alias a=acme
kaxorro alias h=hetzner-client

# Usar alias
kaxorro a domains
kaxorro h vms

# Listar aliases
kaxorro alias

# Eliminar alias
kaxorro alias -d a
```

---

## Export/Import

### Export

```bash
# Exportar a YAML
kaxorro export config-backup.yaml

# Exportar a JSON
kaxorro export config-backup.json --format json

# Exportar con encriptación (requiere cryptography)
kaxorro export config-backup.yaml --encrypt
# Te pedirá una contraseña
```

### Import

```bash
# Importar (reemplaza config existente)
kaxorro import config-backup.yaml

# Importar archivo encriptado
kaxorro import config-backup.yaml --password
# Te pedirá la contraseña

# Importar y combinar con config existente
kaxorro import config-backup.yaml --merge
```

---

## Flujo de trabajo típico

```bash
# 1. Crear cliente
kaxorro new acme

# 2. Añadir proveedores (te pedirá credenciales)
kaxorro acme add cloudflare
kaxorro acme add hetzner-cloud
kaxorro acme add hetzner-robot
kaxorro acme add aws-route53

# 3. Crear alias para acceso rápido
kaxorro alias a=acme

# 4. Consultar
kaxorro a domains
kaxorro a vms
kaxorro a pcs

# 5. Filtrar resultados
kaxorro a vms --filter "status=running"
kaxorro a domains --grep "example"

# 6. Exportar DNS a JSON
kaxorro a hosts ejemplo.com --json > dns-backup.json

# 7. Backup de configuración
kaxorro export backup.yaml --encrypt
```

---

## Obtener credenciales

### Cloudflare API Token

1. Ve a [Cloudflare Dashboard](https://dash.cloudflare.com)
2. Click en tu perfil (esquina superior derecha) → **My Profile**
3. En el menú lateral: **API Tokens**
4. Click **Create Token**
5. Usa la plantilla **Edit zone DNS** o crea uno personalizado con:
   - **Zone** → **Zone** → **Read**
   - **Zone** → **DNS** → **Read**
6. Selecciona las zonas a las que aplica (o todas)
7. Click **Continue to summary** → **Create Token**
8. **Copia el token** (solo se muestra una vez)

### Hetzner Cloud Token

1. Ve a [Hetzner Cloud Console](https://console.hetzner.cloud)
2. Selecciona tu proyecto
3. En el menú lateral: **Security** → **API Tokens**
4. Click **Generate API Token**
5. Nombre: algo descriptivo (ej: "kaxorro-readonly")
6. Permisos: **Read** es suficiente
7. Click **Generate API Token**
8. **Copia el token** (solo se muestra una vez)

### Hetzner Robot (servidores dedicados)

1. Ve a [Hetzner Robot](https://robot.hetzner.com)
2. En el menú: **Settings** (o **Einstellungen**)
3. Click en **Webservice and app settings**
4. En la sección **Webservice access**:
   - Si no tienes usuario, click **Create user**
   - Anota el **Username** (suele ser `#ws+XXXXX`)
   - Genera o resetea la **Password**
5. **Guarda usuario y contraseña**

> **Nota**: El usuario de Robot es diferente al login de Hetzner. Es específico para la API.

### AWS Route53

1. Ve a [AWS IAM Console](https://console.aws.amazon.com/iam/)
2. Crea un usuario IAM con la política `AmazonRoute53ReadOnlyAccess`
3. Genera **Access Keys** (Access Key ID + Secret Access Key)
4. Anota también la región (ej: `us-east-1`)

> **Nota**: Requiere `boto3` instalado: `pip install boto3`

### XCP-ng / Xen

XCP-ng permite conectar a hypervisors Xen para listar VMs y hosts físicos.

**Múltiples instancias**: A diferencia de otros proveedores, puedes añadir varios servidores XCP-ng con nombres únicos:

```bash
# Añadir el primero (te pedirá un nombre, por defecto xen#1)
kaxorro acme add xcp-ng

# Añadir más con nombres específicos
kaxorro acme add xcp-ng:datacenter1
kaxorro acme add xcp-ng:prod-cluster
```

**Credenciales necesarias**:
1. **URL del host**: `https://192.168.1.100` o `https://xen.tudominio.local`
2. **Usuario**: Por defecto `root`
3. **Contraseña**: La contraseña del usuario

> **Nota**: Los certificados autofirmados son aceptados por defecto. Si quieres habilitar la verificación SSL, añade `verify_ssl: "true"` en las credenciales. Si tienes problemas SSL, prueba con `http://` en lugar de `https://`.

---

## Archivo de configuración

El archivo `~/.kaxorro.yaml` tiene esta estructura:

```yaml
clients:
  acme:
    providers:
      cloudflare:
        api_token: "tu_token_de_cloudflare"
      hetzner-cloud:
        token: "tu_token_de_hetzner_cloud"
      hetzner-robot:
        user: "#ws+12345"
        password: "tu_password_robot"
      aws-route53:
        access_key_id: "AKIAIOSFODNN7EXAMPLE"
        secret_access_key: "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
        region: "us-east-1"
      # XCP-ng con múltiples instancias (nota el nombre después de :)
      xcp-ng:datacenter1:
        url: "https://192.168.1.100"
        user: "root"
        password: "tu_password"
      xcp-ng:prod:
        url: "https://xen-prod.local"
        user: "root"
        password: "otra_password"
    use:
      domains:
        - cloudflare
        - aws-route53
      hosts:
        - cloudflare
        - aws-route53
      vms:
        - hetzner-cloud
        - xcp-ng:datacenter1
        - xcp-ng:prod
      pcs:
        - hetzner-robot
        - xcp-ng:datacenter1

  otro-cliente:
    providers:
      cloudflare:
        api_token: "otro_token"
    use:
      domains:
        - cloudflare

# Aliases (atajos para clientes)
aliases:
  a: acme
  o: otro-cliente
```

---

## Campos por servicio

### domains

| Campo | Descripción |
|-------|-------------|
| `id` | ID único de la zona |
| `name` | Nombre del dominio |
| `status` | Estado (active, pending, etc.) |
| `name_servers` | Nameservers asignados |
| `provider` | Proveedor de origen |

**Columnas por defecto**: name, status, provider
**Simple (`-s`)**: name

### hosts

| Campo | Descripción |
|-------|-------------|
| `id` | ID único del registro |
| `type` | Tipo (A, AAAA, CNAME, MX, TXT, etc.) |
| `name` | Nombre completo del registro |
| `content` | Valor/contenido |
| `ttl` | TTL en segundos |
| `proxied` | Si pasa por proxy (Cloudflare) |
| `provider` | Proveedor de origen |

**Columnas por defecto**: type, name, content, ttl
**Simple (`-s`)**: name

### vms

| Campo | Descripción |
|-------|-------------|
| `id` | ID numérico del servidor |
| `name` | Nombre del servidor |
| `status` | Estado (running, off, etc.) |
| `type` | Tipo (cx11, cpx21, etc.) |
| `datacenter` | Datacenter |
| `ip` | IP pública v4 |
| `ipv6` | IP pública v6 |
| `image` | Imagen/SO instalado |
| `provider` | Proveedor de origen |

**Columnas por defecto**: name, status, ip, type
**Simple (`-s`)**: name

### pcs

| Campo | Descripción |
|-------|-------------|
| `id` | Número único del servidor |
| `name` | Nombre asignado |
| `ip` | IP principal |
| `product` | Producto (EX42, AX41, etc.) |
| `datacenter` | Datacenter |
| `status` | Estado |
| `paid_until` | Fecha hasta la que está pagado |
| `provider` | Proveedor de origen |

**Columnas por defecto**: name, ip, product, status
**Simple (`-s`)**: ip

---

## Ejemplos prácticos

```bash
# Listar todos los dominios
kaxorro acme domains

# Solo nombres de dominio
kaxorro acme domains -s

# Dominios activos solamente
kaxorro acme domains --filter "status=active"

# Buscar dominios que contengan "example"
kaxorro acme domains --grep "example"

# Exportar DNS a JSON
kaxorro acme hosts ejemplo.com --json > dns-backup.json

# Solo registros A
kaxorro acme hosts ejemplo.com --filter "type=A"

# IPs de todas las VMs
kaxorro acme vms --format=name,ip

# VMs en ejecución
kaxorro acme vms --filter "status=running"

# Monitorear VMs cada 10 segundos
kaxorro acme vms --watch 10

# Servidores que expiran pronto
kaxorro acme pcs --format=name,paid_until

# Usar en scripts (sin colores)
kaxorro acme domains -s --no-color | while read domain; do
  echo "Procesando $domain..."
done

# Debug para troubleshooting
kaxorro acme domains --debug

# Forzar refresh ignorando caché
kaxorro acme vms --refresh
```

---

## Caché

Los resultados se cachean automáticamente para mejorar el rendimiento. El sistema de caché tiene límites configurables:

| Parámetro | Por defecto | Descripción |
|-----------|-------------|-------------|
| TTL | 300s (5 min) | Tiempo de vida de cada entrada |
| Max entries | 100 | Número máximo de entradas |
| Max size | 50 MB | Tamaño máximo total de la caché |

Cuando se exceden los límites, las entradas más antiguas se eliminan automáticamente (LRU).

```bash
# Ver estadísticas de caché
kaxorro cache stats

# Limpiar caché
kaxorro cache clear

# Forzar refresh ignorando caché
kaxorro acme domains --refresh
```

---

## Directorios y archivos

| Ruta | Descripción |
|------|-------------|
| `~/.kaxorro.yaml` | Configuración principal |
| `~/.kaxorro/cache/` | Caché de resultados (auto-limpiado) |
| `~/.kaxorro/kaxorro.log` | Log estructurado (con `--debug-file`) |

---

## Solución de problemas

### "No clients configured"

Ejecuta `kaxorro new <nombre>` para crear un cliente.

### "Client 'X' not found"

El cliente no existe. Usa `kaxorro list` para ver los disponibles, o revisa si tienes un alias con `kaxorro alias`.

### "No providers configured for service"

El cliente no tiene proveedores que soporten ese servicio. Usa `kaxorro <cliente> add <proveedor>`.

### "Authentication failed"

- Verifica que las credenciales son correctas
- Comprueba que no han expirado
- Asegúrate de que tienen los permisos necesarios
- Usa `kaxorro doctor` para verificar todas las credenciales

### "boto3 not installed" (AWS Route53)

Instala boto3: `pip install boto3`

### "cryptography not installed" (export --encrypt)

Instala cryptography: `pip install cryptography`

---

## Extensibilidad

kaxorro está diseñado para añadir fácilmente nuevos proveedores. La arquitectura separa:

- **Proveedores**: implementan la conexión a APIs específicas
- **Servicios**: definen qué datos se pueden consultar
- **Registry**: mapea proveedores a servicios

Para añadir un nuevo proveedor (ej: OVH, Porkbun), solo hay que:

1. Crear `src/kaxorro/providers/ovh.py` heredando de `BaseProvider`
2. Registrar en `src/kaxorro/registry.py`
3. Los servicios existentes funcionarán automáticamente

Ver [CONTRIBUTING.md](CONTRIBUTING.md) para más detalles.

---

## Desarrollo

```bash
# Instalar dependencias de desarrollo
pip install -e ".[dev]"

# Instalar pre-commit hooks
pre-commit install

# Ejecutar tests
pytest

# Tests con cobertura
pytest --cov=kaxorro --cov-report=term-missing

# Ejecutar linter
ruff check src/ tests/

# Ejecutar type checker
mypy src/kaxorro
```

---

## Licencia

MIT
