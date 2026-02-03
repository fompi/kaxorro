# clientdata

CLI para consultar datos de infraestructura de clientes desde Cloudflare y Hetzner.

## Instalación

### Con Nix (recomendado)

```bash
cd clientdata
nix-shell
clientdata --help
```

### Manual

```bash
pip install typer rich httpx pyyaml
python3 run.py --help
```

## Configuración rápida

```bash
# Configurar un cliente interactivamente
clientdata login

# O editar manualmente ~/.clientdata.yaml
```

## Comandos disponibles

| Comando | Descripción |
|---------|-------------|
| `login` | Configurar credenciales de un cliente |
| `clients` | Listar clientes configurados |
| `cf-zones` | Listar zonas DNS en Cloudflare |
| `cf-zone-data` | Listar registros DNS de una zona |
| `hz-vms` | Listar máquinas virtuales en Hetzner Cloud |
| `hz-pcs` | Listar servidores físicos en Hetzner Robot |

## Uso

```bash
# Listar zonas DNS de un cliente
clientdata cf-zones -c micliente

# Listar registros A y CNAME de un dominio
clientdata cf-zone-data ejemplo.com -c micliente --type=a,cname

# Listar VMs en Hetzner
clientdata hz-vms -c micliente

# Listar servidores dedicados
clientdata hz-pcs -c micliente
```

### Opciones de salida

```bash
# Verbose (por defecto) - tabla con todos los campos
clientdata cf-zones -c micliente

# Simple (-s) - solo el campo más relevante
clientdata cf-zones -c micliente -s

# Formato personalizado
clientdata cf-zones -c micliente --format=name,status

# JSON (forzado)
clientdata cf-zones -c micliente --json

# JSON (automático cuando se pipea)
clientdata cf-zones -c micliente | jq '.[].name'
```

### Variable de entorno

Puedes evitar repetir `--client` configurando:

```bash
export CLIENTDATA_CLIENT=micliente
clientdata cf-zones  # usa micliente automáticamente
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

El token tiene este formato: `xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`

### Hetzner Cloud Token

1. Ve a [Hetzner Cloud Console](https://console.hetzner.cloud)
2. Selecciona tu proyecto
3. En el menú lateral: **Security** → **API Tokens**
4. Click **Generate API Token**
5. Nombre: algo descriptivo (ej: "clientdata-readonly")
6. Permisos: **Read** es suficiente
7. Click **Generate API Token**
8. **Copia el token** (solo se muestra una vez)

El token tiene este formato: `xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`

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

---

## Archivo de configuración

El archivo `~/.clientdata.yaml` tiene esta estructura:

```yaml
clients:
  # Nombre del cliente (usado con -c)
  acme:
    cloudflare:
      api_token: "tu_token_de_cloudflare"
    hetzner:
      cloud_token: "tu_token_de_hetzner_cloud"
      robot_user: "#ws+12345"
      robot_password: "tu_password_robot"

  # Otro cliente solo con Cloudflare
  otro-cliente:
    cloudflare:
      api_token: "otro_token"

  # Cliente solo con Hetzner Cloud
  solo-hetzner:
    hetzner:
      cloud_token: "token_hcloud"
```

Cada cliente puede tener:
- Solo Cloudflare
- Solo Hetzner Cloud
- Solo Hetzner Robot
- Cualquier combinación

---

## Campos disponibles

### cf-zones

| Campo | Descripción |
|-------|-------------|
| `id` | ID único de la zona |
| `name` | Nombre del dominio |
| `status` | Estado (active, pending, etc.) |
| `paused` | Si está pausado |
| `name_servers` | Nameservers asignados |
| `created_on` | Fecha de creación |

**Simple (`-s`)**: `name`

### cf-zone-data

| Campo | Descripción |
|-------|-------------|
| `id` | ID único del registro |
| `type` | Tipo (A, AAAA, CNAME, MX, TXT, etc.) |
| `name` | Nombre completo del registro |
| `content` | Valor/contenido |
| `ttl` | TTL en segundos (1 = automático) |
| `proxied` | Si pasa por proxy de Cloudflare |
| `comment` | Comentario del registro |

**Simple (`-s`)**: `name`

### hz-vms

| Campo | Descripción |
|-------|-------------|
| `id` | ID numérico del servidor |
| `name` | Nombre del servidor |
| `status` | Estado (running, off, etc.) |
| `server_type` | Tipo (cx11, cpx21, etc.) |
| `datacenter` | Datacenter (fsn1-dc14, etc.) |
| `ipv4` | IP pública v4 |
| `ipv6` | IP pública v6 |
| `image` | Imagen/SO instalado |

**Simple (`-s`)**: `name`

### hz-pcs

| Campo | Descripción |
|-------|-------------|
| `server_number` | Número único del servidor |
| `server_name` | Nombre asignado |
| `server_ip` | IP principal |
| `product` | Producto (EX42, AX41, etc.) |
| `dc` | Datacenter |
| `status` | Estado |
| `paid_until` | Fecha hasta la que está pagado |

**Simple (`-s`)**: `server_ip`

---

## Ejemplos prácticos

```bash
# Listar todos los dominios de un cliente
clientdata cf-zones -c acme -s

# Exportar registros DNS a JSON
clientdata cf-zone-data ejemplo.com -c acme --json > dns-backup.json

# Ver solo registros MX
clientdata cf-zone-data ejemplo.com -c acme -t mx

# IPs de todas las VMs
clientdata hz-vms -c acme --format=name,ipv4

# Servidores que expiran pronto
clientdata hz-pcs -c acme --format=server_name,paid_until

# Usar en scripts
for domain in $(clientdata cf-zones -c acme -s); do
  echo "Procesando $domain..."
  clientdata cf-zone-data "$domain" -c acme -t a --format=name,content
done
```

---

## Solución de problemas

### "Configuration file not found"

Ejecuta `clientdata login` o crea `~/.clientdata.yaml` manualmente.

### "Client 'X' not found"

El cliente no existe en la configuración. Usa `clientdata clients` para ver los disponibles.

### "Cloudflare authentication failed"

- Verifica que el token es correcto
- Comprueba que no ha expirado
- Asegúrate de que tiene permisos Zone:Read y DNS:Read

### "Hetzner Cloud authentication failed"

- Verifica que el token es correcto
- Comprueba que el token pertenece al proyecto correcto

### "Hetzner Robot authentication failed"

- Verifica usuario y contraseña
- El usuario suele empezar con `#ws+`
- Regenera la contraseña si es necesario
