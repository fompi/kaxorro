"""CLI interface for kaxorro."""

import logging
import sys
import time
import webbrowser
from pathlib import Path
from typing import List, Optional

# Silence httpx/httpcore logging before any imports can trigger them
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from .cache import get_cache, init_cache
from .config import Config, get_env_config, get_confirm_mode
from .debug import enable_debug, mask_secrets
from .exceptions import KaxorroError, InvalidFieldError
from .export import export_config, import_config, is_encrypted
from .filters import FilterExpression, apply_filters, grep_filter, parse_filters
from .output import OutputHandler, print_error, print_success, print_info, set_no_color
from .providers import create_provider
from .registry import (
    PROVIDERS,
    SERVICES,
    get_provider,
    get_service,
    list_providers,
    list_services,
    providers_for_service,
    get_base_provider_id,
    is_multi_instance,
)
from .services import query_service

app = typer.Typer(
    name="kaxorro",
    help="Multi-provider infrastructure query tool.",
    no_args_is_help=False,
    invoke_without_command=True,
    add_completion=False,
    context_settings={
        "allow_interspersed_args": True,
        "ignore_unknown_options": True,
    },
)

console = Console()


def mask_credential(value: str) -> str:
    """Show credential with asterisks (first 2 and last 2 chars visible)."""
    if len(value) <= 6:
        return "*" * len(value)
    return value[:2] + "*" * (len(value) - 4) + value[-2:]


def prompt_credential(prompt_text: str, help_url: Optional[str] = None, is_secret: bool = True) -> str:
    """Prompt for a credential with ? support to open help URL."""
    hint = " [dim](? = help)[/dim]" if help_url else ""

    while True:
        value = Prompt.ask(f"{prompt_text}{hint}", password=is_secret)

        if value == "?" and help_url:
            console.print(f"[dim]Opening {help_url}...[/dim]")
            webbrowser.open(help_url)
            continue

        if value and is_secret:
            console.print(f"  [dim]→ {mask_credential(value)}[/dim]")

        return value


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def handle_error(e: Exception) -> None:
    """Handle exceptions and exit."""
    if isinstance(e, KaxorroError):
        print_error(str(e))
    else:
        print_error(f"Unexpected error: {e}")
    raise typer.Exit(1)


def get_output_handler(
    service: str,
    format_fields: Optional[str],
    single: bool,
    single_field: Optional[str],
    full: bool,
    output_format: str,
    text_delimiter: str = "\t",
) -> OutputHandler:
    """Create output handler for a service.

    Args:
        service: Service name (domains, vms, etc.)
        format_fields: Comma-separated field names for custom columns
        single: Whether --single/-1 was specified
        single_field: Optional field name for single output
        full: Whether --full was specified
        output_format: Output format (pretty, json, text, no-ansi)
        text_delimiter: Delimiter for text output mode
    """
    svc = get_service(service)
    return OutputHandler(
        format_fields=format_fields,
        single=single,
        single_field=single_field or svc["simple_field"],
        full=full,
        output_format=output_format,
        text_delimiter=text_delimiter,
        default_columns=svc["default_columns"],
        all_columns=svc["all_columns"],
    )


# =============================================================================
# GLOBAL COMMANDS
# =============================================================================

@app.command("list")
def cmd_list(
    config_path: Optional[Path] = typer.Option(None, "--config-path", help="Config file path"),
) -> None:
    """List all configured clients."""
    try:
        config = Config(config_path=config_path)
        clients = config.list_clients()
        aliases = config.list_aliases()

        if not clients:
            print_info("No clients configured. Use 'kaxorro enroll <name>' to create one.")
            return

        for c in clients:
            # Check if there's an alias pointing to this client
            client_aliases = [a for a, t in aliases.items() if t == c]
            if client_aliases:
                print(f"{c} (alias: {', '.join(client_aliases)})")
            else:
                print(c)

    except Exception as e:
        handle_error(e)


@app.command("enroll")
def cmd_enroll(
    name: Optional[str] = typer.Argument(None, help="Client name to create"),
    config_path: Optional[Path] = typer.Option(None, "--config-path", help="Config file path"),
) -> None:
    """Create and configure a new client (enroll a client)."""
    try:
        config = Config(config_path=config_path)

        if not name:
            name = Prompt.ask("[bold]Client name[/bold]")

        if config.client_exists(name):
            if not Confirm.ask(f"Client '{name}' already exists. Reconfigure?"):
                raise typer.Exit(0)
        else:
            config.create_client(name)
            print_success(f"Created client '{name}'")

        # Ask which providers to add
        console.print()
        console.print("[bold]Available providers:[/bold]")
        for pid, pinfo in PROVIDERS.items():
            services = ", ".join(pinfo["services"])
            console.print(f"  [cyan]{pid}[/cyan] - {pinfo['name']} ({services})")

        console.print()
        console.print("Add providers (comma-separated, or 'none'):")
        providers_input = Prompt.ask("Providers", default="none")

        if providers_input.lower() != "none":
            for provider in [p.strip() for p in providers_input.split(",")]:
                if provider and provider in PROVIDERS:
                    _add_provider_interactive(config, name, provider)

        console.print()
        print_success(f"Client '{name}' configured")
        console.print(f"  Use: kaxorro {name} info")

    except typer.Exit:
        raise
    except Exception as e:
        handle_error(e)


@app.command("providers")
def cmd_providers() -> None:
    """List available providers and their services."""
    table = Table(show_header=True, header_style="bold cyan")
    table.add_column("PROVIDER")
    table.add_column("NAME")
    table.add_column("SERVICES")

    for pid, pinfo in PROVIDERS.items():
        services = ", ".join(pinfo["services"])
        table.add_row(pid, pinfo["name"], services)

    console.print(table)


@app.command("services")
def cmd_services() -> None:
    """List available services and their providers."""
    table = Table(show_header=True, header_style="bold cyan")
    table.add_column("SERVICE")
    table.add_column("DESCRIPTION")
    table.add_column("PROVIDERS")

    for svc in list_services():
        providers = ", ".join(svc["providers"])
        table.add_row(svc["id"], svc["description"], providers)

    console.print(table)


# =============================================================================
# DIAGNOSTIC AND UTILITY COMMANDS
# =============================================================================

@app.command("doctor")
def cmd_doctor(
    client_name: Optional[str] = typer.Argument(None, help="Client to check (all if omitted)"),
    config_path: Optional[Path] = typer.Option(None, "--config-path", help="Config file path"),
) -> None:
    """Validate all configured credentials."""
    try:
        config = Config(config_path=config_path)
        clients = [client_name] if client_name else config.list_clients()

        if not clients:
            print_info("No clients configured.")
            return

        table = Table(show_header=True, header_style="bold cyan")
        table.add_column("CLIENT")
        table.add_column("PROVIDER")
        table.add_column("STATUS")
        table.add_column("SERVICES")

        all_ok = True

        for name in clients:
            try:
                client = config.get_client(name)
            except Exception:
                table.add_row(name, "-", "[red]NOT FOUND[/red]", "-")
                all_ok = False
                continue

            if not client.providers:
                table.add_row(name, "-", "[yellow]No providers[/yellow]", "-")
                continue

            for provider_id in client.providers.keys():
                try:
                    creds = client.get_provider_credentials(provider_id)
                    provider = create_provider(provider_id, creds, test_mode=True)

                    with provider:
                        if provider.test_connection():
                            # Handle multi-instance providers
                            base_id = get_base_provider_id(provider_id)
                            pinfo = PROVIDERS.get(base_id, {})
                            services = ", ".join(pinfo.get("services", []))
                            table.add_row(name, provider_id, "[green]OK[/green]", services)
                        else:
                            table.add_row(name, provider_id, "[red]FAILED[/red]", "-")
                            all_ok = False

                except Exception as e:
                    table.add_row(name, provider_id, f"[red]ERROR[/red]", str(e)[:30])
                    all_ok = False

        console.print(table)

        if all_ok:
            print_success("All credentials validated successfully")
        else:
            print_error("Some credentials failed validation")
            raise typer.Exit(1)

    except typer.Exit:
        raise
    except Exception as e:
        handle_error(e)


@app.command("export")
def cmd_export(
    output: Optional[Path] = typer.Argument(None, help="Output file path"),
    password: Optional[str] = typer.Option(None, "--password", "-p", help="Encryption password"),
    config_path: Optional[Path] = typer.Option(None, "--config-path", help="Config file path"),
) -> None:
    """Export configuration to file."""
    try:
        if not output:
            print_error("Usage: kaxorro export <output_file> [--password]")
            raise typer.Exit(1)

        config = Config(config_path=config_path)

        # Prompt for password if encrypting
        encrypt = password is not None
        if encrypt and not password:
            password = Prompt.ask("Encryption password", password=True)

        # Determine format from extension
        fmt = "json" if output.suffix == ".json" else "yaml"

        export_config(config._data, output, password=password, format=fmt)
        print_success(f"Exported to {output}" + (" (encrypted)" if encrypt else ""))

    except typer.Exit:
        raise
    except Exception as e:
        handle_error(e)


@app.command("import")
def cmd_import(
    input_file: Optional[Path] = typer.Argument(None, help="Input file path"),
    password: Optional[str] = typer.Option(None, "--password", "-p", help="Decryption password"),
    config_path: Optional[Path] = typer.Option(None, "--config-path", help="Config file path"),
    merge: bool = typer.Option(False, "--merge", "-m", help="Merge with existing config"),
) -> None:
    """Import configuration from file."""
    try:
        if not input_file:
            print_error("Usage: kaxorro import <input_file> [--password] [--merge]")
            raise typer.Exit(1)

        if not input_file.exists():
            print_error(f"File not found: {input_file}")
            raise typer.Exit(1)

        config = Config(config_path=config_path)

        # Check if encrypted and prompt for password
        if is_encrypted(input_file) and not password:
            password = Prompt.ask("Decryption password", password=True)

        imported = import_config(input_file, password=password)

        if merge:
            # Merge clients
            for name, data in imported.get("clients", {}).items():
                config._data["clients"][name] = data
            # Merge aliases
            for alias, target in imported.get("aliases", {}).items():
                config._data["aliases"][alias] = target
            config._save()
            print_success(f"Merged configuration from {input_file}")
        else:
            if config._data.get("clients") and not Confirm.ask("Overwrite existing config?"):
                raise typer.Exit(0)
            config._data = imported
            if "aliases" not in config._data:
                config._data["aliases"] = {}
            config._save()
            print_success(f"Imported configuration from {input_file}")

    except typer.Exit:
        raise
    except Exception as e:
        handle_error(e)


def _should_confirm(yes: bool, force: bool) -> bool:
    """Determine if confirmation is needed based on flags and env.

    Args:
        yes: --yes flag (always confirm without asking)
        force: --force flag (skip confirmation)

    Returns:
        True if we should ask for confirmation, False otherwise
    """
    # Explicit flags take precedence
    if force:
        return False
    if yes:
        return False

    # Check environment variable
    mode = get_confirm_mode()
    if mode == "always":
        return True
    elif mode == "never":
        return False
    else:  # "ask" (default)
        return True


@app.command("cancel")
def cmd_cancel(
    client_name: Optional[str] = typer.Argument(None, help="Client name to cancel"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Confirm cancellation without prompting"),
    force: bool = typer.Option(False, "--force", "-f", help="Force cancellation without any confirmation"),
    config_path: Optional[Path] = typer.Option(None, "--config-path", help="Config file path"),
) -> None:
    """Cancel (remove) a client and all its configuration.

    By default, asks for confirmation before cancelling.

    Confirmation behavior can be controlled via:
      - --yes/-y: Confirm without prompting (still shows what will be removed)
      - --force/-f: Skip all confirmation
      - KAXORRO_CONFIRM env var: 'always', 'never', or 'ask' (default)

    Examples:
        kaxorro cancel              # Asks for client name interactively
        kaxorro cancel acme         # Asks for confirmation
        kaxorro cancel acme --yes   # Cancels without asking
        kaxorro cancel acme --force # Force cancel, no questions
    """
    try:
        config = Config(config_path=config_path)

        # If no client name provided, ask interactively
        if not client_name:
            client_name = Prompt.ask("[bold]Client name to cancel[/bold]")

        # Resolve alias
        resolved_name = config.resolve_alias(client_name)

        # Check if client exists
        if not config.client_exists(resolved_name):
            print_error(f"Client '{resolved_name}' not found. Use 'kaxorro list' to see clients.")
            raise typer.Exit(1)

        # Get client info for display
        info = config.get_client_info(resolved_name)
        providers_count = len(info.get("providers", {}))

        # Determine if we need confirmation
        if _should_confirm(yes, force):
            console.print(f"\n[yellow]About to cancel client '[bold]{resolved_name}[/bold]'[/yellow]")
            console.print(f"  Providers configured: {providers_count}")

            if not Confirm.ask("[red]Are you sure you want to cancel this client?[/red]", default=False):
                print_info("Cancelled")
                raise typer.Exit(0)

        config.delete_client(resolved_name)
        print_success(f"Cancelled client '{resolved_name}'")

    except typer.Exit:
        raise
    except Exception as e:
        handle_error(e)


# =============================================================================
# CLIENT COMMANDS (via callback and subcommands)
# =============================================================================

# Create a sub-app for client commands
client_app = typer.Typer(help="Client-specific commands")


def _add_provider_interactive(config: Config, client: str, provider_spec: str) -> None:
    """Interactively add a provider with credentials.

    Args:
        config: Configuration object
        client: Client name
        provider_spec: Provider identifier, can include instance name for multi-instance
                      providers (e.g., "xcp-ng:myserver" or just "xcp-ng")
    """
    # Parse provider spec (e.g., "xcp-ng:myserver" or just "xcp-ng")
    if ":" in provider_spec:
        base_provider, instance_name = provider_spec.split(":", 1)
    else:
        base_provider = provider_spec
        instance_name = None

    pinfo = PROVIDERS.get(base_provider)
    if not pinfo:
        print_error(f"Unknown provider: {base_provider}")
        return

    help_url = pinfo.get("help_url", "")

    console.print()
    console.print(f"[bold yellow]── {pinfo['name']} ──[/bold yellow]")
    console.print(f"[dim]{pinfo['help_text']}[/dim]")
    console.print(f"[dim]Press ? to open: {help_url}[/dim]")
    console.print()

    # For multi-instance providers, ask for instance name if not provided
    if pinfo.get("multi_instance") and not instance_name:
        prefix = pinfo.get("instance_prefix", base_provider)
        # Count existing instances to suggest a default name
        existing = [p for p in config._data.get("clients", {}).get(client, {}).get("providers", {}).keys()
                   if p.startswith(f"{base_provider}:")]
        next_num = len(existing) + 1
        default_name = f"{prefix}#{next_num}"

        instance_name = Prompt.ask(
            f"Instance name [dim](e.g., {prefix}#1, datacenter1, prod-xen)[/dim]",
            default=default_name
        )

    # Build full provider ID
    if instance_name:
        provider_id = f"{base_provider}:{instance_name}"
    else:
        provider_id = base_provider

    credentials = {}
    for cred in pinfo["credentials"]:
        prompt = pinfo["credential_prompts"].get(cred, cred)
        is_secret = cred in ("password", "api_token", "token", "secret", "app_secret", "secret_key", "secret_access_key")
        value = prompt_credential(prompt, help_url=help_url, is_secret=is_secret)
        if value:
            credentials[cred] = value

    if not credentials:
        console.print("[dim]Skipped[/dim]")
        return

    # Test connection with short timeout
    console.print("[dim]Testing connection...[/dim]", end=" ")
    try:
        p = create_provider(provider_id, credentials, test_mode=True)
        if p.test_connection():
            console.print("[green]OK[/green]")
            config.add_provider(client, provider_id, credentials)
            print_success(f"Added {pinfo['name']}" + (f" as '{instance_name}'" if instance_name else ""))
        else:
            console.print("[red]Failed[/red]")
            if Confirm.ask("Save anyway?", default=False):
                config.add_provider(client, provider_id, credentials)
    except Exception as ex:
        console.print(f"[red]Failed[/red]: {ex}")
        if Confirm.ask("Save anyway?", default=False):
            config.add_provider(client, provider_id, credentials)


# =============================================================================
# HELP FUNCTIONS
# =============================================================================

def _show_simple_usage() -> None:
    """Show simple usage when no arguments provided."""
    console.print("[bold]kaxorro[/bold] - Multi-provider infrastructure query tool\n")
    console.print("Usage: kaxorro [OPTIONS] COMMAND [ARGS]...\n")
    console.print("Run [cyan]kaxorro help[/cyan] for full help")
    console.print("Run [cyan]kaxorro help <command>[/cyan] for command-specific help")


def _show_help(command: Optional[str] = None) -> None:
    """Show help - full help or command-specific help."""
    if command is None:
        # Full help
        _show_full_help()
    else:
        # Command-specific help
        _show_command_help(command)


def _show_full_help() -> None:
    """Show full structured help."""
    console.print("[bold cyan]kaxorro[/bold cyan] - Multi-provider infrastructure query tool\n")

    console.print("[bold]GLOBAL COMMANDS[/bold]")
    console.print("  [cyan]list[/cyan], [cyan]ls[/cyan]              List all clients")
    console.print("  [cyan]enroll[/cyan] [name]        Create/enroll a new client")
    console.print("  [cyan]cancel[/cyan] [name]        Cancel (remove) a client")
    console.print("  [cyan]providers[/cyan]            List available providers")
    console.print("  [cyan]services[/cyan]             List available services")
    console.print("  [cyan]doctor[/cyan] [client]      Validate credentials")
    console.print("  [cyan]export[/cyan] <file>        Export configuration")
    console.print("  [cyan]import[/cyan] <file>        Import configuration")
    console.print()

    console.print("[bold]INVENTORY QUERIES (global)[/bold]")
    console.print("  [cyan]vms[/cyan]                  List VMs from ALL clients")
    console.print("  [cyan]hosts[/cyan]                List hosts from ALL clients")
    console.print("  [cyan]domains[/cyan]              List domains from ALL clients")
    console.print("  [cyan]pcs[/cyan]                  List physical servers from ALL clients")
    console.print()

    console.print("[bold]CLIENT COMMANDS[/bold]")
    console.print("  [cyan]<client>[/cyan]              Show client info")
    console.print("  [cyan]<client> vms[/cyan]          List VMs for this client")
    console.print("  [cyan]<client> domains[/cyan]      List domains for this client")
    console.print("  [cyan]<client> add[/cyan] <prov>   Add provider to client")
    console.print("  [cyan]<client> rm[/cyan] <prov>    Remove provider from client")
    console.print("  [cyan]<client> use[/cyan] <svc> <prov>  Bind service to provider")
    console.print("  [cyan]<client> forget[/cyan] <svc>      Remove binding")
    console.print()

    console.print("[bold]FLEXIBLE SYNTAX[/bold]")
    console.print("  Commands and client names can appear in any order:")
    console.print("  [dim]kaxorro acme vms[/dim]  =  [dim]kaxorro vms acme[/dim]  =  [dim]kaxorro list acme vms[/dim]")
    console.print()

    console.print("[bold]OUTPUT OPTIONS[/bold]")
    console.print("  [cyan]-P[/cyan], [cyan]--pretty[/cyan]          Pretty formatted (default)")
    console.print("  [cyan]-J[/cyan], [cyan]--json[/cyan]            JSON output")
    console.print("  [cyan]-T[/cyan], [cyan]--clean-text[/cyan]      Text for parsing (tab-delimited)")
    console.print("  [cyan]-A[/cyan], [cyan]--no-color[/cyan]        Pretty without ANSI colors")
    console.print("  [cyan]-1[/cyan], [cyan]--single[/cyan][=field]  Single field output")
    console.print("  [cyan]--format[/cyan] FIELDS       Custom columns")
    console.print("  [cyan]--full[/cyan]                All columns")
    console.print()

    console.print("[bold]FILTER OPTIONS[/bold]")
    console.print("  [cyan]-f[/cyan], [cyan]--filter[/cyan] EXPR     Filter results (e.g., status=active)")
    console.print("  [cyan]-g[/cyan], [cyan]--grep[/cyan] PATTERN    Search in all fields")
    console.print("  [cyan]-r[/cyan], [cyan]--refresh[/cyan]         Ignore cache")
    console.print("  [cyan]-w[/cyan], [cyan]--watch[/cyan] N         Refresh every N seconds")
    console.print()

    console.print("Run [cyan]kaxorro help <command>[/cyan] for more details on a command.")


COMMAND_HELP = {
    "list": {
        "name": "list / ls",
        "description": "List all clients or show client information.",
        "usage": [
            "kaxorro list",
            "kaxorro list <client>",
            "kaxorro list providers",
            "kaxorro list services",
            "kaxorro list providers <client>",
        ],
        "examples": [
            ("kaxorro list", "List all configured clients"),
            ("kaxorro list acme", "Show info for client 'acme'"),
            ("kaxorro list providers", "Show providers across all clients"),
            ("kaxorro list providers acme", "Show providers for 'acme'"),
        ],
    },
    "ls": {"alias": "list"},
    "enroll": {
        "name": "enroll",
        "description": "Create and configure a new client.",
        "usage": [
            "kaxorro enroll",
            "kaxorro enroll <name>",
        ],
        "examples": [
            ("kaxorro enroll", "Interactive mode (prompts for name)"),
            ("kaxorro enroll acme", "Create client named 'acme'"),
        ],
    },
    "cancel": {
        "name": "cancel",
        "description": "Cancel (remove) a client and all its configuration.",
        "usage": [
            "kaxorro cancel <name>",
            "kaxorro cancel <name> --yes",
            "kaxorro cancel <name> --force",
        ],
        "options": [
            ("-y, --yes", "Confirm without prompting"),
            ("-f, --force", "Force removal without any confirmation"),
        ],
        "examples": [
            ("kaxorro cancel acme", "Remove 'acme' (with confirmation)"),
            ("kaxorro cancel acme -y", "Remove 'acme' without prompting"),
        ],
    },
    "providers": {
        "name": "providers",
        "description": "List available providers and their services.",
        "usage": ["kaxorro providers"],
        "examples": [
            ("kaxorro providers", "Show all available provider types"),
        ],
    },
    "services": {
        "name": "services",
        "description": "List available services and their providers.",
        "usage": ["kaxorro services"],
        "examples": [
            ("kaxorro services", "Show all available service types"),
        ],
    },
    "vms": {
        "name": "vms",
        "description": "List virtual machines.",
        "usage": [
            "kaxorro vms",
            "kaxorro <client> vms",
            "kaxorro vms <client>",
        ],
        "options": [
            ("-f, --filter EXPR", "Filter results (e.g., status=running)"),
            ("-g, --grep PATTERN", "Search in all fields"),
            ("-1, --single[=field]", "Single field output"),
            ("--format FIELDS", "Custom columns"),
            ("--full", "All columns"),
        ],
        "examples": [
            ("kaxorro vms", "List VMs from ALL clients"),
            ("kaxorro acme vms", "List VMs from 'acme' only"),
            ("kaxorro vms -f status=running", "Only running VMs"),
            ("kaxorro vms -1", "Only VM names"),
        ],
    },
    "domains": {
        "name": "domains",
        "description": "List domains/DNS zones.",
        "usage": [
            "kaxorro domains",
            "kaxorro <client> domains",
        ],
        "examples": [
            ("kaxorro domains", "List domains from ALL clients"),
            ("kaxorro acme domains", "List domains from 'acme' only"),
        ],
    },
    "hosts": {
        "name": "hosts",
        "description": "List DNS records for a domain.",
        "usage": [
            "kaxorro hosts",
            "kaxorro <client> hosts <domain>",
        ],
        "examples": [
            ("kaxorro hosts", "List hosts from ALL clients"),
            ("kaxorro acme hosts example.com", "List records for example.com"),
        ],
    },
    "pcs": {
        "name": "pcs",
        "description": "List physical servers.",
        "usage": [
            "kaxorro pcs",
            "kaxorro <client> pcs",
        ],
        "examples": [
            ("kaxorro pcs", "List servers from ALL clients"),
            ("kaxorro acme pcs", "List servers from 'acme' only"),
        ],
    },
    "doctor": {
        "name": "doctor",
        "description": "Validate all configured credentials.",
        "usage": [
            "kaxorro doctor",
            "kaxorro doctor <client>",
        ],
        "examples": [
            ("kaxorro doctor", "Check all clients"),
            ("kaxorro doctor acme", "Check only 'acme'"),
        ],
    },
    "export": {
        "name": "export",
        "description": "Export configuration to a file.",
        "usage": [
            "kaxorro export <file>",
            "kaxorro export <file> --password <pass>",
        ],
        "options": [
            ("-p, --password", "Encrypt with password"),
        ],
        "examples": [
            ("kaxorro export backup.yaml", "Export to YAML"),
            ("kaxorro export backup.yaml -p secret", "Export encrypted"),
        ],
    },
    "import": {
        "name": "import",
        "description": "Import configuration from a file.",
        "usage": [
            "kaxorro import <file>",
            "kaxorro import <file> --password",
            "kaxorro import <file> --merge",
        ],
        "options": [
            ("-p, --password", "Decrypt with password"),
            ("-m, --merge", "Merge with existing config"),
        ],
        "examples": [
            ("kaxorro import backup.yaml", "Import (overwrites)"),
            ("kaxorro import backup.yaml --merge", "Merge with existing"),
        ],
    },
    "add": {
        "name": "add",
        "description": "Add a provider to a client.",
        "usage": ["kaxorro <client> add <provider>"],
        "examples": [
            ("kaxorro acme add cloudflare", "Add Cloudflare provider"),
            ("kaxorro acme add xcp-ng:dc1", "Add XCP-ng instance named 'dc1'"),
        ],
    },
    "rm": {
        "name": "rm",
        "description": "Remove a provider from a client.",
        "usage": ["kaxorro <client> rm <provider>"],
        "examples": [
            ("kaxorro acme rm cloudflare", "Remove Cloudflare provider"),
        ],
    },
    "use": {
        "name": "use",
        "description": "Bind a service to specific provider(s).",
        "usage": [
            "kaxorro <client> use <service> <provider>",
            "kaxorro <client> use <service> +<provider>",
        ],
        "examples": [
            ("kaxorro acme use domains cloudflare", "Use Cloudflare for domains"),
            ("kaxorro acme use domains +aws-route53", "Add Route53 to domains"),
        ],
    },
    "forget": {
        "name": "forget",
        "description": "Remove service binding (use defaults).",
        "usage": ["kaxorro <client> forget <service>"],
        "examples": [
            ("kaxorro acme forget domains", "Remove domains binding"),
        ],
    },
    "info": {
        "name": "info",
        "description": "Show client information.",
        "usage": [
            "kaxorro <client>",
            "kaxorro <client> info",
        ],
        "examples": [
            ("kaxorro acme", "Show info for 'acme'"),
            ("kaxorro acme info", "Same as above"),
        ],
    },
}


def _show_command_help(cmd: str) -> None:
    """Show help for a specific command."""
    cmd = cmd.lower()

    if cmd not in COMMAND_HELP:
        console.print(f"[yellow]Unknown command: {cmd}[/yellow]")
        console.print("\nRun [cyan]kaxorro help[/cyan] to see available commands.")
        return

    info = COMMAND_HELP[cmd]

    # Handle aliases
    if "alias" in info:
        info = COMMAND_HELP[info["alias"]]

    console.print(f"[bold cyan]{info['name']}[/bold cyan]\n")
    console.print(f"{info['description']}\n")

    console.print("[bold]Usage:[/bold]")
    for usage in info.get("usage", []):
        console.print(f"  {usage}")
    console.print()

    if "options" in info:
        console.print("[bold]Options:[/bold]")
        for opt, desc in info["options"]:
            console.print(f"  [cyan]{opt:<25}[/cyan] {desc}")
        console.print()

    console.print("[bold]Examples:[/bold]")
    for cmd_ex, desc in info.get("examples", []):
        console.print(f"  [dim]{cmd_ex}[/dim]")
        console.print(f"    {desc}")


# =============================================================================
# MAIN CLI DISPATCHER
# =============================================================================

def _help_callback(value: bool) -> None:
    """Custom help callback to show our structured help."""
    if value:
        _show_full_help()
        raise typer.Exit()


def _version_callback(value: bool) -> None:
    """Show version and exit."""
    if value:
        from . import __version__
        console.print(f"kaxorro {__version__}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    client_or_cmd: Optional[str] = typer.Argument(None, help="Client name or command"),
    subcmd: Optional[str] = typer.Argument(None, help="Subcommand or service"),
    arg: Optional[str] = typer.Argument(None, help="Additional argument"),
    arg2: Optional[str] = typer.Argument(None, help="Additional argument 2"),
    # Help and version options (custom handlers)
    help_flag: bool = typer.Option(False, "--help", "-h", callback=_help_callback, is_eager=True, help="Show help"),
    version_flag: bool = typer.Option(False, "--version", "-V", callback=_version_callback, is_eager=True, help="Show version"),
    # Output format options (--output=X or aliases)
    output: Optional[str] = typer.Option(None, "--output", "-o", help="Output format: pretty|json|text[=DELIM]|no-ansi"),
    pretty: bool = typer.Option(False, "--pretty", "-P", help="Pretty formatted output (default)"),
    json_out: bool = typer.Option(False, "--json", "-J", help="JSON output"),
    clean_text: Optional[str] = typer.Option(None, "--clean-text", "-T", help="Text output for parsing (optional delimiter)"),
    no_color: bool = typer.Option(False, "--no-color", "-A", help="Pretty output without ANSI colors"),
    # Field selection options
    single: Optional[str] = typer.Option(None, "--single", "-1", help="Single field output (optional field name)"),
    format: Optional[str] = typer.Option(None, "--format", help="Output specific fields (comma-separated)"),
    full: bool = typer.Option(False, "--full", "-F", help="Show all fields"),
    # Filter options
    filter_expr: Optional[List[str]] = typer.Option(None, "--filter", "-f", help="Filter results (e.g., --filter 'status=active')"),
    grep: Optional[str] = typer.Option(None, "--grep", "-g", help="Search pattern across all fields"),
    # Cache options
    refresh: bool = typer.Option(False, "--refresh", "-r", help="Ignore cache, force refresh"),
    cache_ttl: Optional[int] = typer.Option(None, "--cache-ttl", help="Cache TTL in seconds"),
    # Watch mode
    watch: Optional[int] = typer.Option(None, "--watch", "-w", help="Refresh every N seconds"),
    # Config options
    config_path: Optional[Path] = typer.Option(None, "--config", "-c", help="Config file path"),
    # Debug
    debug: bool = typer.Option(False, "--debug", "-d", help="Show HTTP debug logs"),
    debug_file: bool = typer.Option(False, "--debug-file", help="Also write debug logs to file"),
) -> None:
    """
    Kaxorro - Multi-provider infrastructure query tool.

    \b
    Global commands:
      kaxorro list|ls                 List all clients
      kaxorro enroll [name]           Create/enroll a new client
      kaxorro cancel [name] [-y|-f]   Cancel (remove) a client
      kaxorro providers               List available providers
      kaxorro services                List available services
      kaxorro vms                     List VMs from ALL clients
      kaxorro hosts                   List hosts from ALL clients
      kaxorro domains                 List domains from ALL clients
      kaxorro pcs                     List PCs from ALL clients

    \b
    Local commands (with client):
      kaxorro <client> list           Show client info
      kaxorro <client> vms            List VMs from this client
      kaxorro <client> domains        List domains from this client
      kaxorro list <client> vms       Same as above (flexible syntax)
      kaxorro vms <client>            Same as above

    \b
    Client management:
      kaxorro <client> add <provider>      Add provider
      kaxorro <client> rm <provider>       Remove provider
      kaxorro <client> use <svc> <prov>    Bind service to provider
      kaxorro <client> forget <svc>        Remove binding

    \b
    Output options:
      -P, --pretty, --output=pretty   Pretty formatted (default)
      -J, --json, --output=json       JSON output
      -T, --clean-text, --output=text Text for parsing (tab-delimited)
      -A, --no-color, --output=no-ansi Pretty without ANSI colors
      -1, --single[=field]            Single field output
      --format FIELDS                 Custom columns
      --full                          All columns

    \b
    Filter options:
      --filter / -f EXPR              Filter results (e.g., status=active)
      --grep / -g PATTERN             Search in all fields
      --refresh / -r                  Ignore cache
      --watch / -w N                  Refresh every N seconds
    """
    # Apply environment config
    env_config = get_env_config()

    # =================================================================
    # Validate and normalize output options
    # =================================================================

    # Resolve output format from various sources (mutually exclusive)
    output_modes = []
    if output:
        output_modes.append(f"--output={output}")
    if pretty:
        output_modes.append("--pretty/-P")
    if json_out:
        output_modes.append("--json/-J")
    if clean_text is not None:  # Can be empty string
        output_modes.append("--clean-text/-T")
    if no_color:
        output_modes.append("--no-color/-A")

    if len(output_modes) > 1:
        print_error(f"Options {' and '.join(output_modes)} are mutually exclusive")
        raise typer.Exit(1)

    # Validate --single vs --format vs --full (mutually exclusive)
    field_modes = []
    if single is not None:  # Can be empty string (flag without value)
        field_modes.append("--single/-1")
    if format:
        field_modes.append("--format")
    if full:
        field_modes.append("--full")

    if len(field_modes) > 1:
        print_error(f"Options {' and '.join(field_modes)} are mutually exclusive")
        raise typer.Exit(1)

    # Normalize output format to internal representation
    # Priority: explicit --output > aliases > defaults
    output_format = "pretty"  # default
    text_delimiter = "\t"  # default for text mode

    if output:
        if output.startswith("text"):
            output_format = "text"
            if "=" in output:
                text_delimiter = output.split("=", 1)[1]
        elif output == "json":
            output_format = "json"
        elif output == "no-ansi":
            output_format = "no-ansi"
        elif output == "pretty":
            output_format = "pretty"
        else:
            print_error(f"Unknown output format: {output}. Use: pretty|json|text[=DELIM]|no-ansi")
            raise typer.Exit(1)
    elif json_out:
        output_format = "json"
    elif clean_text is not None:
        output_format = "text"
        if clean_text:  # Non-empty = delimiter provided
            text_delimiter = clean_text
    elif no_color:
        output_format = "no-ansi"
    # pretty is already the default

    # Normalize single field option
    # single can be: None (not specified), "" (flag only), or "fieldname"
    use_single = single is not None
    single_field = single if single else None  # Empty string becomes None (use default)

    # Handle no-color mode (from output format or env)
    if output_format == "no-ansi" or env_config["no_color"]:
        set_no_color(True)

    # Enable debug logging if requested (env or flag)
    if debug or env_config["debug"]:
        enable_debug(to_file=debug_file)

    # Initialize cache with TTL
    if cache_ttl or env_config["cache_ttl"]:
        init_cache(ttl=cache_ttl or env_config["cache_ttl"])

    # If a subcommand was invoked, let it handle
    if ctx.invoked_subcommand is not None:
        return

    # Determine config path
    cfg_path = config_path or (Path(env_config["config_path"]) if env_config["config_path"] else None)

    # Use env client if no argument provided
    if not client_or_cmd and env_config["client"]:
        client_or_cmd = env_config["client"]

    # No arguments = show simple usage
    if not client_or_cmd:
        _show_simple_usage()
        return

    # Collect all arguments for flexible parsing
    args = [a for a in [client_or_cmd, subcmd, arg, arg2] if a is not None]

    # Define command sets
    COMMANDS_GLOBAL_ONLY = {"doctor", "export", "import"}
    COMMANDS_HELP = {"help"}
    COMMANDS_CATALOG = {"providers", "services"}  # Without client = show available options
    COMMANDS_INVENTORY = {"vms", "hosts", "domains", "pcs"}  # Without client = all clients
    COMMANDS_CLIENT_MGMT = {"enroll", "cancel"}  # Creates/removes clients
    COMMANDS_LIST = {"list", "ls"}  # List all clients or client info
    COMMANDS_CLIENT_OPS = {"info", "add", "rm", "use", "forget", "delete", "kill"}
    ALL_COMMANDS = (COMMANDS_GLOBAL_ONLY | COMMANDS_HELP | COMMANDS_CATALOG | COMMANDS_INVENTORY |
                    COMMANDS_CLIENT_MGMT | COMMANDS_LIST | COMMANDS_CLIENT_OPS)

    # Helper to parse flexible syntax
    def parse_args(args):
        """Parse args to extract client, command, and remaining args.

        Supports flexible order: client cmd args OR cmd client args OR cmd args client
        The first non-command word found is treated as client name.
        Options (starting with -) are never treated as client names.
        Options with required arguments consume the next value.
        """
        client = None
        command = None
        remaining = []

        # Options that require an argument (without = syntax)
        opts_with_arg = {"-g", "--grep", "-f", "--filter", "-w", "--watch",
                        "-c", "--config", "-o", "--output", "--format",
                        "-T", "--clean-text", "--cache-ttl"}

        i = 0
        while i < len(args):
            a = args[i]
            if a.startswith("-"):
                # Check if this option requires an argument
                opt_name = a.split("=")[0]  # Handle --grep=foo
                if "=" not in a and opt_name in opts_with_arg:
                    # Consume next arg as the option value
                    remaining.append(a)
                    if i + 1 < len(args) and not args[i + 1].startswith("-"):
                        remaining.append(args[i + 1])
                        i += 1
                else:
                    remaining.append(a)
            elif a in ALL_COMMANDS and command is None:
                command = a
            elif client is None and a not in ALL_COMMANDS:
                # First non-command, non-option word is the client name
                client = a
            else:
                # Everything else goes to remaining
                remaining.append(a)
            i += 1

        return client, command, remaining

    client_name, command, remaining = parse_args(args)

    # Process options that ended up in remaining (due to flexible arg order)
    # These override the Typer-parsed values
    if "--full" in remaining or "-F" in remaining:
        full = True
        remaining = [r for r in remaining if r not in ("--full", "-F")]
    if "--json" in remaining or "-J" in remaining:
        output_format = "json"
        remaining = [r for r in remaining if r not in ("--json", "-J")]
    if "--pretty" in remaining or "-P" in remaining:
        output_format = "pretty"
        remaining = [r for r in remaining if r not in ("--pretty", "-P")]
    if "--refresh" in remaining or "-r" in remaining:
        refresh = True
        remaining = [r for r in remaining if r not in ("--refresh", "-r")]
    # Handle --single/-1 (may have optional value)
    for r in remaining[:]:
        if r in ("--single", "-1"):
            use_single = True
            remaining.remove(r)
        elif r.startswith("--single="):
            use_single = True
            single_field = r.split("=", 1)[1]
            remaining.remove(r)

    # Handle --grep/-g (with space or =)
    i = 0
    while i < len(remaining):
        r = remaining[i]
        if r.startswith("--grep=") or r.startswith("-g="):
            grep = r.split("=", 1)[1]
            remaining.pop(i)
        elif r in ("--grep", "-g") and i + 1 < len(remaining):
            grep = remaining[i + 1]
            remaining.pop(i)
            remaining.pop(i)
        else:
            i += 1

    # Handle --filter/-f (with space or =, can be multiple)
    i = 0
    while i < len(remaining):
        r = remaining[i]
        if r.startswith("--filter=") or r.startswith("-f="):
            val = r.split("=", 1)[1]
            if filter_expr is None:
                filter_expr = []
            filter_expr.append(val)
            remaining.pop(i)
        elif r in ("--filter", "-f") and i + 1 < len(remaining):
            if filter_expr is None:
                filter_expr = []
            filter_expr.append(remaining[i + 1])
            remaining.pop(i)
            remaining.pop(i)
        else:
            i += 1

    # Normalize list/ls
    if command in ("list", "ls"):
        command = "list"

    try:
        config = Config(config_path=cfg_path)

        # Handle help command with different behaviors
        if command == "help":
            target = client_name or (remaining[0] if remaining else None)
            _show_help(target)
            return

        if command == "doctor":
            # doctor [client] - validate one or all clients
            target = client_name or (remaining[0] if remaining else None)
            cmd_doctor(target, cfg_path)
            return

        if command == "export":
            # export <file> [password]
            output_file = client_name or (remaining[0] if remaining else None)
            password = remaining[0] if client_name and remaining else (remaining[1] if len(remaining) > 1 else None)
            cmd_export(Path(output_file) if output_file else None, password, cfg_path)
            return

        if command == "import":
            # import <file> [password]
            input_file = client_name or (remaining[0] if remaining else None)
            password = remaining[0] if client_name and remaining else (remaining[1] if len(remaining) > 1 else None)
            cmd_import(Path(input_file) if input_file else None, password, cfg_path)
            return

        # Catalog commands: providers/services
        # Without client: show available options
        # With "list" prefix: show configured across all/one client
        if command == "providers":
            cmd_providers()
            return

        if command == "services":
            cmd_services()
            return

        # Client management commands
        if command == "enroll":
            cmd_enroll(client_name, cfg_path)
            return

        if command == "cancel":
            # Parse flags from remaining args
            yes_flag = "--yes" in remaining or "-y" in remaining
            force_flag = "--force" in remaining or "-f" in remaining
            cmd_cancel(client_name, yes=yes_flag, force=force_flag, config_path=cfg_path)
            return

        # List command - flexible behavior
        if command == "list":
            # Check what follows: could be client name, or subcommand (providers, services, etc.)
            if not client_name and not remaining:
                # kaxorro list - list all clients
                cmd_list(cfg_path)
                return

            # Check if first part after "list" is a known sub-item
            sub_item = None
            target_client = client_name

            # If client_name is a sub-item (providers, services, etc.), swap
            if client_name in COMMANDS_INVENTORY | COMMANDS_CATALOG:
                sub_item = client_name
                target_client = remaining[0] if remaining else None
            elif remaining and remaining[0] in COMMANDS_INVENTORY | COMMANDS_CATALOG:
                sub_item = remaining[0]
                # Target client already set

            if sub_item:
                # kaxorro list providers [client] - show configured providers
                # kaxorro list services [client] - show configured services
                # kaxorro list vms [client] - list vms
                # etc.
                _handle_list_subitem(config, sub_item, target_client, format, use_single, single_field,
                                     full, output_format, text_delimiter, filter_expr, grep, refresh, watch)
                return

            # kaxorro list <client> - show client info
            if target_client:
                resolved = config.resolve_alias(target_client)
                if config.client_exists(resolved):
                    _show_client_info(config, resolved)
                    return
                else:
                    print_error(f"Client '{resolved}' not found. Use 'kaxorro list' to see clients.")
                    raise typer.Exit(1)

            cmd_list(cfg_path)
            return

        # Inventory commands (vms, hosts, domains, pcs)
        # Without client: query ALL clients
        # With client: query specific client
        if command in COMMANDS_INVENTORY:
            if client_name:
                resolved = config.resolve_alias(client_name)
                if not config.client_exists(resolved):
                    print_error(f"Client '{resolved}' not found. Use 'kaxorro list' to see clients.")
                    raise typer.Exit(1)
                client_obj = config.get_client(resolved)
                _run_service_query(client_obj, command, remaining, format, use_single, single_field,
                                   full, output_format, text_delimiter, filter_expr, grep, refresh, watch)
            else:
                # Global: query all clients
                _run_global_service_query(config, command, remaining, format, use_single, single_field,
                                          full, output_format, text_delimiter, filter_expr, grep, refresh, watch)
            return

        # Client-specific operations (need client name)
        if client_name:
            resolved = config.resolve_alias(client_name)
            if not config.client_exists(resolved):
                print_error(f"Client '{resolved}' not found. Use 'kaxorro list' to see clients.")
                raise typer.Exit(1)

            # If no command but we have a client, show info
            if not command:
                _show_client_info(config, resolved)
                return

            # Handle client subcommands
            if command == "info":
                _show_client_info(config, resolved)
                return

            if command in ("delete", "kill"):
                print_info(f"Note: 'kaxorro {resolved} {command}' is deprecated. Use 'kaxorro cancel {resolved}' instead.")
                cmd_cancel(resolved, yes=False, force=False, config_path=cfg_path)
                return

            if command == "add":
                provider = remaining[0] if remaining else None
                if not provider:
                    print_error("Usage: kaxorro <client> add <provider>")
                    raise typer.Exit(1)
                _add_provider_interactive(config, resolved, provider)
                return

            if command == "rm":
                provider = remaining[0] if remaining else None
                if not provider:
                    print_error("Usage: kaxorro <client> rm <provider>")
                    raise typer.Exit(1)
                config.remove_provider(resolved, provider)
                print_success(f"Removed provider '{provider}'")
                return

            if command == "use":
                service = remaining[0] if len(remaining) > 0 else None
                provider = remaining[1] if len(remaining) > 1 else None
                if not service or not provider:
                    print_error("Usage: kaxorro <client> use <service> <provider>")
                    raise typer.Exit(1)
                _handle_use(config, resolved, service, provider)
                return

            if command == "forget":
                service = remaining[0] if len(remaining) > 0 else None
                provider = remaining[1] if len(remaining) > 1 else None
                if not service:
                    print_error("Usage: kaxorro <client> forget <service> [provider]")
                    raise typer.Exit(1)
                config.forget_use(resolved, service, provider)
                if provider:
                    print_success(f"Removed '{provider}' from '{service}' binding")
                else:
                    print_success(f"Removed '{service}' binding (using defaults)")
                return

            print_error(f"Unknown command: {command}")
            raise typer.Exit(1)

        # If we get here with a client_or_cmd that's not a command, it might be a client name
        if client_or_cmd:
            resolved = config.resolve_alias(client_or_cmd)
            if config.client_exists(resolved):
                _show_client_info(config, resolved)
                return
            else:
                print_error(f"Client '{resolved}' not found. Use 'kaxorro list' to see clients.")
                raise typer.Exit(1)

        console.print(ctx.get_help())

    except typer.Exit:
        raise
    except Exception as e:
        handle_error(e)


def _run_service_query(client, service: str, remaining: list, format_fields, use_single, single_field,
                       full, output_format, text_delimiter, filter_expr, grep, refresh, watch) -> None:
    """Run a service query for a single client."""
    handler = get_output_handler(service, format_fields, use_single, single_field, full, output_format, text_delimiter)

    query_kwargs = {"refresh": refresh}
    if service == "hosts" and remaining:
        query_kwargs["domain"] = remaining[0]

    def run_query():
        data = query_service(client, service, **query_kwargs)
        if filter_expr:
            filters = parse_filters(filter_expr)
            data = apply_filters(data, filters)
        if grep:
            data = grep_filter(data, grep)
        return data

    if watch:
        try:
            while True:
                console.clear()
                data = run_query()
                handler.output(data)
                console.print(f"\n[dim]Refreshing in {watch}s... (Ctrl+C to stop)[/dim]")
                time.sleep(watch)
                query_kwargs["refresh"] = True
        except KeyboardInterrupt:
            pass
    else:
        data = run_query()
        handler.output(data)


def _run_global_service_query(config: Config, service: str, remaining: list, format_fields, use_single, single_field,
                              full, output_format, text_delimiter, filter_expr, grep, refresh, watch) -> None:
    """Run a service query across ALL clients."""
    handler = get_output_handler(service, format_fields, use_single, single_field, full, output_format, text_delimiter)

    query_kwargs = {"refresh": refresh}
    if service == "hosts" and remaining:
        query_kwargs["domain"] = remaining[0]

    def run_query():
        all_data = []
        for client_name in config.list_clients():
            try:
                client = config.get_client(client_name)
                data = query_service(client, service, **query_kwargs)
                # Add client name to each result
                for item in data:
                    item["_client"] = client_name
                all_data.extend(data)
            except Exception:
                # Skip clients that fail
                pass
        if filter_expr:
            filters = parse_filters(filter_expr)
            all_data = apply_filters(all_data, filters)
        if grep:
            all_data = grep_filter(all_data, grep)
        return all_data

    if watch:
        try:
            while True:
                console.clear()
                data = run_query()
                handler.output(data)
                console.print(f"\n[dim]Refreshing in {watch}s... (Ctrl+C to stop)[/dim]")
                time.sleep(watch)
                query_kwargs["refresh"] = True
        except KeyboardInterrupt:
            pass
    else:
        data = run_query()
        handler.output(data)


def _handle_list_subitem(config: Config, sub_item: str, client_name: Optional[str], format_fields,
                         use_single, single_field, full, output_format, text_delimiter,
                         filter_expr, grep, refresh, watch) -> None:
    """Handle 'list providers', 'list services', 'list vms', etc."""
    if sub_item in ("providers", "services"):
        # Show configured providers/services across clients
        if client_name:
            resolved = config.resolve_alias(client_name)
            if not config.client_exists(resolved):
                print_error(f"Client '{resolved}' not found.")
                raise typer.Exit(1)
            _show_client_configured(config, resolved, sub_item)
        else:
            _show_all_configured(config, sub_item)
    else:
        # It's an inventory query (vms, hosts, domains, pcs)
        if client_name:
            resolved = config.resolve_alias(client_name)
            if not config.client_exists(resolved):
                print_error(f"Client '{resolved}' not found.")
                raise typer.Exit(1)
            client_obj = config.get_client(resolved)
            _run_service_query(client_obj, sub_item, [], format_fields, use_single, single_field,
                               full, output_format, text_delimiter, filter_expr, grep, refresh, watch)
        else:
            _run_global_service_query(config, sub_item, [], format_fields, use_single, single_field,
                                      full, output_format, text_delimiter, filter_expr, grep, refresh, watch)


def _show_client_configured(config: Config, client_name: str, item_type: str) -> None:
    """Show configured providers or services for a specific client."""
    info = config.get_client_info(client_name)

    if item_type == "providers":
        table = Table(show_header=True, header_style="bold cyan")
        table.add_column("PROVIDER")
        table.add_column("SERVICES")

        if info["providers"]:
            for pid, pinfo in info["providers"].items():
                services = ", ".join(pinfo["services"])
                table.add_row(pid, services)
            console.print(table)
        else:
            print_info(f"No providers configured for '{client_name}'")
    else:  # services
        table = Table(show_header=True, header_style="bold cyan")
        table.add_column("SERVICE")
        table.add_column("PROVIDERS")

        if info["use"]:
            for svc, providers in info["use"].items():
                table.add_row(svc, ", ".join(providers))
            console.print(table)
        else:
            print_info(f"No service bindings for '{client_name}' (using defaults)")


def _show_all_configured(config: Config, item_type: str) -> None:
    """Show configured providers or services across ALL clients."""
    clients = config.list_clients()

    if not clients:
        print_info("No clients configured.")
        return

    table = Table(show_header=True, header_style="bold cyan")
    table.add_column("CLIENT")

    if item_type == "providers":
        table.add_column("PROVIDER")
        table.add_column("SERVICES")

        for client_name in clients:
            info = config.get_client_info(client_name)
            if info["providers"]:
                for pid, pinfo in info["providers"].items():
                    services = ", ".join(pinfo["services"])
                    table.add_row(client_name, pid, services)
            else:
                table.add_row(client_name, "-", "-")
    else:  # services
        table.add_column("SERVICE")
        table.add_column("PROVIDERS")

        for client_name in clients:
            info = config.get_client_info(client_name)
            if info["use"]:
                for svc, providers in info["use"].items():
                    table.add_row(client_name, svc, ", ".join(providers))
            else:
                table.add_row(client_name, "(defaults)", "-")

    console.print(table)


def _show_client_info(config: Config, name: str) -> None:
    """Show detailed client info."""
    info = config.get_client_info(name)

    console.print()
    console.print(Panel.fit(f"[bold cyan]{name}[/bold cyan]", border_style="cyan"))

    # Providers
    console.print()
    console.print("[bold]Providers:[/bold]")
    if info["providers"]:
        for pid, pinfo in info["providers"].items():
            services = ", ".join(pinfo["services"])
            console.print(f"  [green]●[/green] {pid} ({services})")
    else:
        console.print("  [dim]None configured[/dim]")

    # Bindings
    console.print()
    console.print("[bold]Service bindings:[/bold]")
    if info["use"]:
        for service, providers in info["use"].items():
            console.print(f"  {service} → {', '.join(providers)}")
    else:
        console.print("  [dim]Using defaults (all available providers)[/dim]")

    console.print()


def _handle_use(config: Config, client: str, service: str, provider_spec: str) -> None:
    """Handle 'use' command with +provider or provider list syntax."""
    if provider_spec.startswith("+"):
        # Add to existing
        provider = provider_spec[1:]
        config.add_use(client, service, provider)
        print_success(f"Added '{provider}' to '{service}'")
    elif "," in provider_spec:
        # Set list
        providers = [p.strip() for p in provider_spec.split(",")]
        config.set_use(client, service, providers)
        print_success(f"Set '{service}' → {', '.join(providers)}")
    else:
        # Set single
        config.set_use(client, service, [provider_spec])
        print_success(f"Set '{service}' → {provider_spec}")


if __name__ == "__main__":
    app()
