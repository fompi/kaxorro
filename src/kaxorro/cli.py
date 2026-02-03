"""CLI interface for kaxorro."""

import sys
import time
import webbrowser
from pathlib import Path
from typing import List, Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from .cache import get_cache, init_cache
from .config import Config, get_env_config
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
    no_args_is_help=True,
    invoke_without_command=True,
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


def get_output_handler(service: str, format: Optional[str], simple: bool, full: bool, json: bool) -> OutputHandler:
    """Create output handler for a service."""
    svc = get_service(service)
    return OutputHandler(
        format_fields=format,
        simple=simple,
        full=full,
        force_json=json,
        default_simple_field=svc["simple_field"],
        default_columns=svc["default_columns"],
        all_columns=svc["all_columns"],
    )


# =============================================================================
# GLOBAL COMMANDS
# =============================================================================

@app.command("list")
def cmd_list(config_path: Optional[Path] = None) -> None:
    """List all configured clients."""
    try:
        config = Config(config_path=config_path)
        clients = config.list_clients()
        aliases = config.list_aliases()

        if not clients:
            print_info("No clients configured. Use 'kaxorro new <name>' to create one.")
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


@app.command("new")
def cmd_new(
    name: Optional[str] = typer.Argument(None, help="Client name to create"),
    config_path: Optional[Path] = None,
) -> None:
    """Create and configure a new client."""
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
    config_path: Optional[Path] = None,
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
    config_path: Optional[Path] = None,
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
    config_path: Optional[Path] = None,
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


@app.command("alias")
def cmd_alias(
    alias_spec: Optional[str] = typer.Argument(None, help="Alias spec: 'a=client' to set, 'a' to remove"),
    config_path: Optional[Path] = None,
) -> None:
    """Manage client aliases. Use 'alias a=acme' to set, 'alias a' to remove."""
    try:
        config = Config(config_path=config_path)

        if not alias_spec:
            # List aliases
            aliases = config.list_aliases()
            if not aliases:
                print_info("No aliases configured. Use 'kaxorro alias a=clientname' to create one.")
                return
            for alias, target in aliases.items():
                console.print(f"  {alias} → {target}")
            return

        if "=" in alias_spec:
            # Set alias
            parts = alias_spec.split("=", 1)
            alias_name = parts[0].strip()
            target = parts[1].strip()
            config.set_alias(alias_name, target)
            print_success(f"Alias '{alias_name}' → '{target}'")
        else:
            # Remove alias
            config.remove_alias(alias_spec)
            print_success(f"Removed alias '{alias_spec}'")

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
# MAIN CLI DISPATCHER
# =============================================================================

@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    client_or_cmd: Optional[str] = typer.Argument(None, help="Client name or command"),
    subcmd: Optional[str] = typer.Argument(None, help="Subcommand or service"),
    arg: Optional[str] = typer.Argument(None, help="Additional argument"),
    arg2: Optional[str] = typer.Argument(None, help="Additional argument 2"),
    # Output options
    format: Optional[str] = typer.Option(None, "--format", help="Output specific fields"),
    simple: bool = typer.Option(False, "--simple", "-s", help="Simple output (never JSON)"),
    full: bool = typer.Option(False, "--full", "-F", help="Show all fields"),
    json_out: bool = typer.Option(False, "--json", "-j", help="Force JSON output"),
    no_color: bool = typer.Option(False, "--no-color", help="Disable colored output"),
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
      kaxorro list              List clients
      kaxorro new <name>        Create client
      kaxorro providers         List available providers
      kaxorro services          List available services

    \b
    Client commands:
      kaxorro <client> info                Show client config
      kaxorro <client> kill                Delete client (alias: delete)
      kaxorro <client> add <provider>      Add provider
      kaxorro <client> rm <provider>       Remove provider

    \b
    Service bindings:
      kaxorro <client> use <svc> <provider>   Set provider for service
      kaxorro <client> use <svc> +<provider>  Add provider to service
      kaxorro <client> forget <svc>           Remove binding

    \b
    Query services:
      kaxorro <client> domains             List domains
      kaxorro <client> hosts [domain]      List DNS records
      kaxorro <client> vms                 List VMs
      kaxorro <client> pcs                 List physical servers

    \b
    Options:
      --debug / -d                         Show HTTP communication logs
      --no-color                           Disable colored output
      --config PATH                        Use alternate config file
      --filter / -f EXPR                   Filter results (e.g., status=active)
      --grep / -g PATTERN                  Search in all fields
      --refresh / -r                       Ignore cache
      --watch / -w N                       Refresh every N seconds
    """
    # Apply environment config
    env_config = get_env_config()

    # Handle no-color (env or flag)
    if no_color or env_config["no_color"]:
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

    # No arguments = show help
    if not client_or_cmd:
        console.print(ctx.get_help())
        return

    # Check if it's a global command (without --)
    if client_or_cmd in ("list", "new", "providers", "services", "help", "doctor", "export", "import", "alias"):
        # Re-invoke as command
        if client_or_cmd == "list":
            cmd_list(cfg_path)
        elif client_or_cmd == "new":
            cmd_new(subcmd, cfg_path)
        elif client_or_cmd == "providers":
            cmd_providers()
        elif client_or_cmd == "services":
            cmd_services()
        elif client_or_cmd == "doctor":
            cmd_doctor(subcmd, cfg_path)
        elif client_or_cmd == "export":
            cmd_export(Path(subcmd) if subcmd else None, arg, cfg_path)
        elif client_or_cmd == "import":
            cmd_import(Path(subcmd) if subcmd else None, arg, cfg_path)
        elif client_or_cmd == "alias":
            cmd_alias(subcmd, cfg_path)
        elif client_or_cmd == "help":
            console.print(ctx.get_help())
        return

    # Otherwise, treat as client name
    client_name = client_or_cmd

    try:
        config = Config(config_path=cfg_path)

        # Resolve alias
        client_name = config.resolve_alias(client_name)

        # Check if client exists
        if not config.client_exists(client_name):
            print_error(f"Client '{client_name}' not found. Use 'kaxorro list' to see clients.")
            raise typer.Exit(1)

        # No subcommand = show info
        if not subcmd:
            _show_client_info(config, client_name)
            return

        # Client subcommands
        if subcmd == "info":
            _show_client_info(config, client_name)

        elif subcmd == "delete" or subcmd == "kill":
            if Confirm.ask(f"[red]Delete client '{client_name}' and all its data?[/red]", default=False):
                config.delete_client(client_name)
                print_success(f"Deleted client '{client_name}'")

        elif subcmd == "add":
            if not arg:
                print_error("Usage: kaxorro <client> add <provider>")
                raise typer.Exit(1)
            _add_provider_interactive(config, client_name, arg)

        elif subcmd == "rm":
            if not arg:
                print_error("Usage: kaxorro <client> rm <provider>")
                raise typer.Exit(1)
            config.remove_provider(client_name, arg)
            print_success(f"Removed provider '{arg}'")

        elif subcmd == "use":
            if not arg or not arg2:
                print_error("Usage: kaxorro <client> use <service> <provider>")
                raise typer.Exit(1)
            _handle_use(config, client_name, arg, arg2)

        elif subcmd == "forget":
            if not arg:
                print_error("Usage: kaxorro <client> forget <service> [provider]")
                raise typer.Exit(1)
            config.forget_use(client_name, arg, arg2)
            if arg2:
                print_success(f"Removed '{arg2}' from '{arg}' binding")
            else:
                print_success(f"Removed '{arg}' binding (using defaults)")

        # Services
        elif subcmd in ("domains", "hosts", "vms", "pcs"):
            client = config.get_client(client_name)
            handler = get_output_handler(subcmd, format, simple, full, json_out)

            # Build query kwargs
            query_kwargs = {"refresh": refresh}
            if subcmd == "hosts":
                query_kwargs["domain"] = arg

            # Run query (with optional watch mode)
            def run_query():
                data = query_service(client, subcmd, **query_kwargs)
                # Apply filters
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
                        query_kwargs["refresh"] = True  # Force refresh on subsequent calls
                except KeyboardInterrupt:
                    pass
            else:
                data = run_query()
                handler.output(data)

        else:
            print_error(f"Unknown command: {subcmd}")
            raise typer.Exit(1)

    except typer.Exit:
        raise
    except Exception as e:
        handle_error(e)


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
