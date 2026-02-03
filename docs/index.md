# kaxorro

**CLI para gestionar infraestructura de clientes desde múltiples proveedores.**

[![CI](https://github.com/yourusername/kaxorro/workflows/CI/badge.svg)](https://github.com/yourusername/kaxorro/actions)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/)

## Características

- **Multi-proveedor**: Cloudflare, Hetzner Cloud/Robot, AWS Route53, XCP-ng
- **Multi-cliente**: Gestiona múltiples clientes con diferentes proveedores
- **Agregación**: Combina resultados de múltiples fuentes en una sola consulta
- **Filtros potentes**: Expresiones de filtro con operadores y regex
- **Caché inteligente**: Reduce llamadas a APIs con caché configurable
- **Rate limiting**: Protección contra límites de APIs
- **Ejecución paralela**: Consultas simultáneas a múltiples proveedores
- **API async**: Soporte completo para programación asíncrona

## Inicio Rápido

```bash
# Instalar
pip install kaxorro

# Crear cliente
kaxorro new acme

# Añadir proveedor
kaxorro acme add cloudflare

# Consultar
kaxorro acme domains
kaxorro acme vms --filter "status=running"
```

## Servicios Soportados

| Servicio | Descripción | Proveedores |
|----------|-------------|-------------|
| `domains` | Dominios/zonas DNS | cloudflare, aws-route53 |
| `hosts` | Registros DNS | cloudflare, aws-route53 |
| `vms` | Máquinas virtuales | hetzner-cloud, xcp-ng |
| `pcs` | Servidores físicos | hetzner-robot, xcp-ng |

## Navegación

- [Guía de Usuario](user-guide/installation.md) - Instalación y uso básico
- [Referencia API](api/cli.md) - Documentación técnica del código
- [Desarrollo](development/contributing.md) - Cómo contribuir al proyecto
