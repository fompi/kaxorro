{ pkgs ? import <nixpkgs> {} }:

let
  python = pkgs.python311;
  pythonPackages = python.pkgs;

  # Create a wrapper script for clientdata
  clientdataWrapper = pkgs.writeShellScriptBin "clientdata" ''
    exec ${python}/bin/python -m clientdata.cli "$@"
  '';
in
pkgs.mkShell {
  name = "clientdata";

  buildInputs = [
    python
    pythonPackages.pip
    pythonPackages.typer
    pythonPackages.rich
    pythonPackages.httpx
    pythonPackages.pyyaml
    clientdataWrapper
  ];

  shellHook = ''
    # Add src to PYTHONPATH so we can import clientdata
    export PYTHONPATH="$PWD/src:$PYTHONPATH"

    echo ""
    echo "╭─────────────────────────────────────╮"
    echo "│  clientdata development environment │"
    echo "╰─────────────────────────────────────╯"
    echo ""
    echo "Commands:"
    echo "  clientdata --help     Show help"
    echo "  clientdata login      Configure a client"
    echo "  clientdata clients    List configured clients"
    echo ""
  '';
}
