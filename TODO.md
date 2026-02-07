# TODO - Mejoras y cambios propuestos para Kaxorro

## Prioridad Alta

### CI/CD
- [ ] **Actualizar GitHub Actions a Python 3.14+** - El workflow actual testea Python 3.9-3.12 pero el proyecto requiere Python 3.14+. Actualizar `.github/workflows/ci.yml` para usar la versión correcta.
- [ ] **Agregar badge de coverage** - Integrar con codecov o similar para mostrar cobertura en README.

### Compatibilidad
- [ ] **Documentar requisito de Python 3.14** - Hacer más visible en README que se requiere Python 3.14 por uso de sintaxis PEP 758.

### Dependencias Opcionales
- [ ] **Mejorar manejo de boto3 faltante** - AWS provider falla silenciosamente si boto3 no está instalado. Mostrar mensaje claro al usuario indicando cómo instalar: `pip install kaxorro[aws]`.
- [ ] **Documentar grupos de extras** - Agregar sección en README explicando `[aws]`, `[crypto]`, `[dev]`, `[docs]`.

---

## Prioridad Media

### Nuevos Servicios

#### Almacenamiento
- [ ] **`volumes`** - Discos/volúmenes de almacenamiento
  - Campos: `name`, `size`, `status`, `attached_to`, `type`, `datacenter`, `created`
  - Providers: AWS EC2 (EBS), Hetzner Cloud, DigitalOcean, XCP-ng (VDIs)
- [ ] **`snapshots`** - Snapshots de VMs y volúmenes
  - Campos: `name`, `size`, `status`, `source`, `created`, `description`
  - Providers: AWS EC2, Hetzner Cloud, XCP-ng
- [ ] **`backups`** - Backups programados de VMs
  - Campos: `name`, `vm`, `size`, `status`, `created`, `retention`
  - Providers: Hetzner Cloud, XCP-ng, Proxmox

#### Red
- [ ] **`ips`** - IPs flotantes/elásticas
  - Campos: `ip`, `type` (v4/v6), `status`, `assigned_to`, `datacenter`, `dns_ptr`
  - Providers: AWS EC2 (Elastic IPs), Hetzner Cloud, DigitalOcean

#### Seguridad
- [ ] **`keys`** - SSH keys registradas
  - Campos: `name`, `fingerprint`, `created`, `used_by`
  - Providers: AWS EC2, Hetzner Cloud, DigitalOcean
- [ ] **`certs`** - Certificados SSL/TLS
  - Campos: `name`, `domain`, `status`, `issuer`, `expires`, `type`
  - Providers: AWS ACM, Cloudflare, Let's Encrypt

#### Contenedores
- [ ] **`containers`** - Containers LXC
  - Campos: `name`, `status`, `os`, `cpus`, `memory`, `ip`, `node`
  - Providers: Proxmox

### Nuevo Provider: AWS EC2
- [ ] **aws-ec2** - Amazon EC2 (instancias, volúmenes, snapshots, IPs, keys)
  - Servicios: `vms`, `volumes`, `snapshots`, `ips`, `keys`
  - Credenciales: `access_key_id`, `secret_access_key`, `region`
  - API: boto3 (`ec2.describe_instances()`, `describe_volumes()`, etc.)
  - Reutilizar dependencia boto3 existente de aws-route53

### Otros Providers Nuevos
- [ ] **Proxmox VE** - Hypervisor muy popular, similar a XCP-ng. Soporte para VMs y containers LXC.
- [ ] **DigitalOcean** - Droplets (VMs), DNS, Load Balancers, Volumes.
- [ ] **Linode/Akamai Cloud** - Linodes (VMs), DNS.
- [ ] **Vultr** - VMs y DNS.
- [ ] **OVH** - Dedicated servers, VPS, DNS.
- [ ] **Google Cloud DNS** - Complemento a Route53.

### Documentación
- [ ] **Generar documentación persistente** - Actualmente `make docs` genera pero no persiste. Considerar GitHub Pages o similar.
- [ ] **Agregar ejemplos de scripting** - Mostrar cómo usar `--json` con `jq` para automatización.
- [ ] **Tutorial de integración** - Cómo agregar un nuevo provider paso a paso.
- [ ] **Diagrama de arquitectura** - Mermaid diagram mostrando flujo de datos.

### UX/CLI
- [ ] **Completado automático (shell completion)** - Generar scripts para bash/zsh/fish. Typer soporta esto con `--install-completion`.
- [ ] **Colorización condicional** - VMs paradas en rojo/amarillo, activas en verde.
- [ ] **Modo watch mejorado** - Mostrar estadísticas en tiempo real (total, cambios, últimos errores).
- [ ] **Formato columnas personalizable** - Permitir `--columns name,ip,status` para elegir qué campos mostrar.

### Performance
- [ ] **Usar async en CLI** - `query_service_async()` existe pero CLI usa versión sync. Integrar para queries paralelas.
- [ ] **Rate limiting por cliente** - Actualmente es global por provider. Permitir configuración per-client.
- [ ] **Caché con invalidación inteligente** - Además de TTL, invalidar cuando se detecten cambios.
- [ ] **Lazy loading de providers** - No cargar todos los providers al iniciar, solo los necesarios.

---

## Prioridad Baja

### Testing
- [ ] **Smoke tests con providers reales** - Tests opcionales que se ejecutan con credenciales reales (CI skip por defecto).
- [ ] **Fixtures más realistas** - Algunos mocks son muy simples, usar respuestas reales grabadas (cassettes).
- [ ] **Test de rendimiento** - Benchmark queries con muchos registros.

### Refactoring
- [ ] **Consistencia en type hints** - Algunos archivos mezclan `typing.Any` con generics built-in. Unificar estilo.
- [ ] **Reducir tamaño de cli.py** - 1625 líneas es grande. Considerar extraer lógica a módulos separados.
- [ ] **Clases de datos para resultados** - Usar dataclasses o pydantic en lugar de dicts para resultados de providers.

### Características Nuevas
- [ ] **Plugin system** - Permitir providers externos via entry points.
- [ ] **Modo interactivo (REPL)** - Shell interactivo con historial y autocompletado.
- [ ] **Notificaciones** - Alertas cuando recursos cambien de estado (webhook, desktop notification).
- [ ] **Inventario exportable** - Generar Ansible inventory, Terraform state, etc.
- [ ] **Comparación de snapshots** - `kaxorro diff --from cache --to live` para ver cambios.

### Seguridad
- [ ] **Rotación de credenciales** - Helper para actualizar credenciales expiradas.
- [ ] **Integración con secret managers** - Soporte para HashiCorp Vault, AWS Secrets Manager, 1Password CLI.
- [ ] **Audit log** - Registrar todas las operaciones en archivo local.

### Operaciones
- [ ] **Health checks periódicos** - Background job que valida conectividad con providers.
- [ ] **Métricas Prometheus** - Exportar métricas de uso y latencia.
- [ ] **Empaquetado alternativo** - Distribuir como binario standalone (PyInstaller, Nuitka) o Homebrew formula.

---

## Bugs Conocidos / Deuda Técnica

- [ ] **Revisar manejo de timeouts en XCP-ng** - Conexiones lentas podrían beneficiarse de timeouts configurables.
- [ ] **Mensajes de error genéricos** - Algunos `APIError` podrían ser más específicos sobre la causa.
- [ ] **Validación de configuración** - Detectar y advertir sobre configuración inválida al cargar.

---

## Ideas Experimentales

- [ ] **TUI (Terminal UI)** - Interfaz con textual/rich para navegación interactiva de recursos.
- [ ] **Query language avanzado** - SQL-like queries: `SELECT name, ip FROM vms WHERE status = 'running'`.
- [ ] **Caché distribuido** - Compartir caché entre máquinas via Redis/SQLite compartido.
- [ ] **Federación** - Agregar múltiples instancias de kaxorro remotas.

---

## Notas

### Fortalezas actuales del proyecto:
- Arquitectura limpia y extensible
- Excelente cobertura de tests (~95%)
- Sintaxis CLI flexible y amigable
- Logging estructurado con mascarado de secretos
- Documentación inline exhaustiva

### Métricas del código:
- `src/kaxorro/`: ~5,500 líneas
- `tests/`: ~2,000 líneas (547 tests)
- Providers implementados: 5 (Cloudflare, Hetzner Cloud, Hetzner Robot, AWS Route53, XCP-ng)
- Servicios soportados: 4 (domains, hosts, vms, pcs)
- Servicios propuestos: 7 (volumes, snapshots, backups, ips, keys, certs, containers)

---

*Generado: 2026-02-04*
