{ pkgs ? import <nixpkgs> {} }:

let
  python = pkgs.python311;
  pythonPackages = python.pkgs;

  # Create a wrapper script for kaxorro
  kaxorroWrapper = pkgs.writeShellScriptBin "kaxorro" ''
    exec ${python}/bin/python -m kaxorro.cli "$@"
  '';
in
pkgs.mkShell {
  name = "kaxorro";

  buildInputs = [
    python
    pythonPackages.pip
    # Runtime dependencies
    pythonPackages.typer
    pythonPackages.rich
    pythonPackages.httpx
    pythonPackages.pyyaml
    pythonPackages.structlog
    pythonPackages.cryptography
    pythonPackages.boto3
    # Development dependencies
    pythonPackages.pytest
    pythonPackages.pytest-cov
    pythonPackages.pytest-asyncio
    pythonPackages.ruff
    pythonPackages.mypy
    kaxorroWrapper
  ];

  shellHook = ''
    # Add src to PYTHONPATH so we can import kaxorro
    export PYTHONPATH="$PWD/src:$PYTHONPATH"

    echo ""
    echo "╭──────────────────────────────────╮"
    echo "│  kaxorro development environment │"
    echo "╰──────────────────────────────────╯"
    echo ""
    echo "Commands:"
    echo "  kaxorro list             List clients"
    echo "  kaxorro new <name>       Create client"
    echo "  kaxorro providers        List providers"
    echo "  kaxorro services         List services"
    echo ""
    echo "  kaxorro <client> domains     List domains"
    echo "  kaxorro <client> vms         List VMs"
    echo ""
  '';
}
