# Proveedores

## Cloudflare

**Servicios**: domains, hosts

### Credenciales

| Campo | Descripción |
|-------|-------------|
| `api_token` | Token de API |

### Obtener credenciales

1. Ve a [Cloudflare Dashboard](https://dash.cloudflare.com)
2. Click en tu perfil → **My Profile**
3. En el menú lateral: **API Tokens**
4. Click **Create Token**
5. Usa la plantilla **Edit zone DNS** o crea uno con:
   - Zone → Zone → Read
   - Zone → DNS → Read

---

## Hetzner Cloud

**Servicios**: vms

### Credenciales

| Campo | Descripción |
|-------|-------------|
| `token` | Token de API |

### Obtener credenciales

1. Ve a [Hetzner Cloud Console](https://console.hetzner.cloud)
2. Selecciona tu proyecto
3. **Security** → **API Tokens**
4. Click **Generate API Token**
5. Permisos: **Read** es suficiente

---

## Hetzner Robot

**Servicios**: pcs (servidores dedicados)

### Credenciales

| Campo | Descripción |
|-------|-------------|
| `user` | Usuario webservice (ej: #ws+12345) |
| `password` | Contraseña webservice |

### Obtener credenciales

1. Ve a [Hetzner Robot](https://robot.hetzner.com)
2. **Settings** → **Webservice and app settings**
3. En **Webservice access**: crea usuario o resetea password

!!! note
    El usuario de Robot es diferente al login de Hetzner.

---

## AWS Route53

**Servicios**: domains, hosts

### Credenciales

| Campo | Descripción |
|-------|-------------|
| `access_key_id` | AWS Access Key ID |
| `secret_access_key` | AWS Secret Access Key |
| `region` | Región AWS (default: us-east-1) |

### Obtener credenciales

1. Ve a [AWS IAM Console](https://console.aws.amazon.com/iam/)
2. Crea usuario IAM con `AmazonRoute53ReadOnlyAccess`
3. Genera **Access Keys**

!!! note
    Requiere `boto3`: `pip install boto3`

---

## XCP-ng / Xen

**Servicios**: vms, pcs

### Credenciales

| Campo | Descripción |
|-------|-------------|
| `url` | URL del hypervisor |
| `user` | Usuario (default: root) |
| `password` | Contraseña |
| `verify_ssl` | Verificar SSL (default: false) |

### Múltiples instancias

XCP-ng soporta múltiples hypervisors con nombres únicos:

```bash
kaxorro acme add xcp-ng              # Asigna nombre automático
kaxorro acme add xcp-ng:datacenter1  # Nombre específico
kaxorro acme add xcp-ng:prod-cluster
```

### Ejemplo de configuración

```yaml
providers:
  xcp-ng:datacenter1:
    url: "https://192.168.1.100"
    user: "root"
    password: "secret"
  xcp-ng:prod:
    url: "https://xen-prod.local"
    user: "root"
    password: "secret"
    verify_ssl: "true"
```

!!! warning "SSL"
    Los certificados autofirmados son aceptados por defecto.
    Añade `verify_ssl: "true"` para habilitar verificación.
