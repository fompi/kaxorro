# Instalación

## Con pip

```bash
pip install kaxorro
```

## Con Nix

```bash
nix-shell
kaxorro --help
```

## Desarrollo

```bash
git clone https://github.com/yourusername/kaxorro.git
cd kaxorro
pip install -e ".[dev]"
pre-commit install
```

## Dependencias opcionales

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

## Verificar instalación

```bash
kaxorro --help
kaxorro providers
kaxorro services
```
