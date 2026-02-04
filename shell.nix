{ pkgs ? import <nixpkgs> {} }:

let
  # Python del proyecto (3.14 desde nixpkgs 25.11)
  python = pkgs.python314;
  pythonPackages = python.pkgs;

  # Wrapper para ejecutar el CLI desde el Python del shell
  kaxorroWrapper = pkgs.writeShellScriptBin "kaxorro" ''
    exec ${python}/bin/python -m kaxorro.cli "$@"
  '';
in
pkgs.mkShell {
  name = "kaxorro";

  buildInputs = [
    python
    pythonPackages.pip

    # Runtime dependencies (ajusta según tu pyproject/requirements reales)
    pythonPackages.typer
    pythonPackages.rich
    pythonPackages.httpx
    pythonPackages.pyyaml
    pythonPackages.structlog
    pythonPackages.cryptography
    pythonPackages.boto3

    # Dev deps (ojo: si alguno no existe aún para python314 en tu nixpkgs,
    # cámbialo a venv/pip o a otra versión de python)
    pythonPackages.pytest
    pythonPackages.pytest-cov
    pythonPackages.pytest-asyncio
    pythonPackages.respx
    pythonPackages.ruff
    pythonPackages.mypy
    pythonPackages.mkdocs
    pythonPackages.mkdocs-material
    pythonPackages.mkdocstrings

    # IMPORTANTÍSIMO: NO usar pkgs.pre-commit aquí (arrastra swift/dotnet).
    kaxorroWrapper
  ];

  shellHook = ''
    # Evita "bash: HISTTIMEFORMAT: unbound variable" si tu bash arranca con nounset
    : "''${HISTTIMEFORMAT:=}"

    # Import local src/
    export PYTHONPATH="$PWD/src:$PYTHONPATH"

    # -------------------------------
    # Tooling venv (pre-commit por pip)
    # -------------------------------
    export VENV_TOOLS="$PWD/.venv-tools"

    if [ ! -d "$VENV_TOOLS" ]; then
      echo "[tools] creando venv de tooling en $VENV_TOOLS (python tooling: ${python}/bin/python)"
      ${python}/bin/python -m venv "$VENV_TOOLS"
    fi

    # Asegura pip moderno y pre-commit instalado (sin tocar Nix)
    "$VENV_TOOLS/bin/python" -m pip -q install --upgrade pip >/dev/null 2>&1 || true
    "$VENV_TOOLS/bin/python" -m pip -q install --upgrade pre-commit >/dev/null 2>&1 || true

    # Pon tooling primero en PATH
    export PATH="$VENV_TOOLS/bin:$PATH"

    echo ""
    echo "╭──────────────────────────────────╮"
    echo "│  kaxorro development environment │"
    echo "│  Python 3.14 · Nix               │"
    echo "╰──────────────────────────────────╯"
    echo ""

    echo "Tooling:"
    echo "  pre-commit --version"
    pre-commit --version 2>/dev/null || true

    echo ""
    echo "Commands:"
    echo "  kaxorro list             List clients"
    echo "  kaxorro enroll <name>    Create client"
    echo "  kaxorro cancel <name>    Remove client"
    echo "  kaxorro providers        List providers"
    echo "  kaxorro services         List services"
    echo ""
    echo "  kaxorro <client> domains     List domains"
    echo "  kaxorro <client> vms         List VMs"
    echo ""
    echo "Development:"
    echo "  make test        Run tests"
    echo "  make lint        Run linter"
    echo "  make docs        Build docs"
    echo "  make clean       Clean generated files"
    echo ""
  '';
}

