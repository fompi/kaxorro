"""CLI interface for clientdata."""

import sys
from pathlib import Path
from typing import Annotated, Optional

import typer
import yaml
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt

from .config import CONFIG_PATH, Config, get_cloudflare_config, get_hetzner_config
from .exceptions import ClientDataError, ConfigNotFoundError
from .output import InvalidFieldError, OutputHandler, print_error, print_info
from .providers.cloudflare import (
    RECORD_COLUMNS_ALL,
    RECORD_COLUMNS_DEFAULT,
    RECORD_SIMPLE_FIELD,
    ZONE_COLUMNS_ALL,
    ZONE_COLUMNS_DEFAULT,
    ZONE_SIMPLE_FIELD,
    CloudflareClient,
)
from .providers.hetzner import (
    SERVER_COLUMNS_ALL,
    SERVER_COLUMNS_DEFAULT,
    SERVER_SIMPLE_FIELD,
    VM_COLUMNS_ALL,
    VM_COLUMNS_DEFAULT,
    VM_SIMPLE_FIELD,
    HetznerCloudClient,
    HetznerRobotClient,
)

app = typer.Typer(
    name="clientdata",
    help="Query client infrastructure data from Cloudflare and Hetzner.",
    no_args_is_help=True,
)

console = Console()


# Common options
ClientOption = Annotated[
    str,
    typer.Option(
        "--client",
        "-c",
        help="Client name from configuration",
        envvar="CLIENTDATA_CLIENT",
    ),
]

FormatOption = Annotated[
    Optional[str],
    typer.Option(
        "--format",
        "-f",
        help="Output specific fields (comma-separated)",
    ),
]

SimpleOption = Annotated[
    bool,
    typer.Option(
        "--simple",
        "-s",
        help="Output only the most relevant field (never JSON)",
    ),
]

FullOption = Annotated[
    bool,
    typer.Option(
        "--full",
        "-F",
        help="Show all available fields",
    ),
]

JsonOption = Annotated[
    bool,
    typer.Option(
        "--json",
        "-j",
        help="Force JSON output",
    ),
]


def handle_error(e: Exception) -> None:
    """Handle exceptions and exit."""
    if isinstance(e, InvalidFieldError):
        print_error(str(e))
    elif isinstance(e, ClientDataError):
        print_error(str(e))
    else:
        print_error(f"Unexpected error: {e}")
    raise typer.Exit(1)


@app.command("login")
def login(
    client_name: Annotated[
        Optional[str],
        typer.Argument(help="Client name to configure"),
    ] = None,
) -> None:
    """Configure credentials for a client interactively."""
    console.print()
    console.print(Panel.fit(
        "[bold cyan]clientdata login[/bold cyan]\n"
        "Configure API credentials for a client",
        border_style="cyan",
    ))
    console.print()

    # Get client name
    if not client_name:
        client_name = Prompt.ask(
            "[bold]Client name[/bold]",
            default="default",
        )

    # Load existing config or create new
    config_data = {"clients": {}}
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH) as f:
            config_data = yaml.safe_load(f) or {"clients": {}}
        if "clients" not in config_data:
            config_data["clients"] = {}

    # Get existing client data or empty
    client_data = config_data["clients"].get(client_name, {})

    # Cloudflare
    console.print()
    console.print("[bold yellow]── Cloudflare ──[/bold yellow]")
    console.print("[dim]Get your API token at: https://dash.cloudflare.com/profile/api-tokens[/dim]")
    console.print("[dim]Required permissions: Zone:Read, DNS:Read[/dim]")
    console.print()

    existing_cf = client_data.get("cloudflare", {}).get("api_token", "")
    masked_cf = f"{existing_cf[:8]}...{existing_cf[-4:]}" if len(existing_cf) > 12 else ""

    if masked_cf:
        console.print(f"[dim]Current token: {masked_cf}[/dim]")

    cf_token = Prompt.ask(
        "Cloudflare API Token",
        default="",
        show_default=False,
        password=True,
    )

    if cf_token:
        client_data["cloudflare"] = {"api_token": cf_token}
        # Test the token
        console.print("[dim]Testing Cloudflare connection...[/dim]", end=" ")
        try:
            from .config import CloudflareConfig
            with CloudflareClient(CloudflareConfig(api_token=cf_token)) as cf:
                zones = cf.list_zones()
            console.print(f"[green]OK[/green] ({len(zones)} zones found)")
        except Exception as e:
            console.print(f"[red]Failed[/red]: {e}")
            if not Confirm.ask("Save anyway?", default=False):
                client_data.pop("cloudflare", None)
    elif not existing_cf:
        console.print("[dim]Skipped[/dim]")

    # Hetzner Cloud
    console.print()
    console.print("[bold yellow]── Hetzner Cloud ──[/bold yellow]")
    console.print("[dim]Get your API token at: https://console.hetzner.cloud → Project → Security → API Tokens[/dim]")
    console.print()

    existing_hc = client_data.get("hetzner", {}).get("cloud_token", "")
    masked_hc = f"{existing_hc[:8]}...{existing_hc[-4:]}" if len(existing_hc) > 12 else ""

    if masked_hc:
        console.print(f"[dim]Current token: {masked_hc}[/dim]")

    hc_token = Prompt.ask(
        "Hetzner Cloud Token",
        default="",
        show_default=False,
        password=True,
    )

    if hc_token:
        if "hetzner" not in client_data:
            client_data["hetzner"] = {}
        client_data["hetzner"]["cloud_token"] = hc_token
        # Test the token
        console.print("[dim]Testing Hetzner Cloud connection...[/dim]", end=" ")
        try:
            from .config import HetznerConfig
            with HetznerCloudClient(HetznerConfig(cloud_token=hc_token)) as hc:
                servers = hc.list_servers()
            console.print(f"[green]OK[/green] ({len(servers)} servers found)")
        except Exception as e:
            console.print(f"[red]Failed[/red]: {e}")
            if not Confirm.ask("Save anyway?", default=False):
                client_data.get("hetzner", {}).pop("cloud_token", None)
    elif not existing_hc:
        console.print("[dim]Skipped[/dim]")

    # Hetzner Robot
    console.print()
    console.print("[bold yellow]── Hetzner Robot (dedicated servers) ──[/bold yellow]")
    console.print("[dim]Get credentials at: https://robot.hetzner.com → Settings → Webservice and app settings[/dim]")
    console.print("[dim]Username format: #ws+XXXXX[/dim]")
    console.print()

    existing_ru = client_data.get("hetzner", {}).get("robot_user", "")
    existing_rp = client_data.get("hetzner", {}).get("robot_password", "")

    if existing_ru:
        console.print(f"[dim]Current user: {existing_ru}[/dim]")

    robot_user = Prompt.ask(
        "Robot Username",
        default=existing_ru or "",
        show_default=bool(existing_ru),
    )

    robot_pass = ""
    if robot_user:
        robot_pass = Prompt.ask(
            "Robot Password",
            default="",
            show_default=False,
            password=True,
        )

    if robot_user and robot_pass:
        if "hetzner" not in client_data:
            client_data["hetzner"] = {}
        client_data["hetzner"]["robot_user"] = robot_user
        client_data["hetzner"]["robot_password"] = robot_pass
        # Test credentials
        console.print("[dim]Testing Hetzner Robot connection...[/dim]", end=" ")
        try:
            from .config import HetznerConfig
            with HetznerRobotClient(HetznerConfig(robot_user=robot_user, robot_password=robot_pass)) as hr:
                servers = hr.list_servers()
            console.print(f"[green]OK[/green] ({len(servers)} servers found)")
        except Exception as e:
            console.print(f"[red]Failed[/red]: {e}")
            if not Confirm.ask("Save anyway?", default=False):
                client_data.get("hetzner", {}).pop("robot_user", None)
                client_data.get("hetzner", {}).pop("robot_password", None)
    elif not existing_ru:
        console.print("[dim]Skipped[/dim]")

    # Clean up empty hetzner section
    if "hetzner" in client_data and not client_data["hetzner"]:
        del client_data["hetzner"]

    # Save if we have any data
    if client_data:
        config_data["clients"][client_name] = client_data

        # Write config
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(CONFIG_PATH, "w") as f:
            yaml.dump(config_data, f, default_flow_style=False, sort_keys=False)

        # Set permissions to user-only
        CONFIG_PATH.chmod(0o600)

        console.print()
        console.print(f"[green]Configuration saved to {CONFIG_PATH}[/green]")
        console.print()
        console.print("[bold]Try it out:[/bold]")

        if client_data.get("cloudflare"):
            console.print(f"  clientdata cf-zones -c {client_name}")
        if client_data.get("hetzner", {}).get("cloud_token"):
            console.print(f"  clientdata hz-vms -c {client_name}")
        if client_data.get("hetzner", {}).get("robot_user"):
            console.print(f"  clientdata hz-pcs -c {client_name}")
    else:
        console.print()
        console.print("[yellow]No credentials configured. Nothing saved.[/yellow]")


@app.command("cf-zones")
def cf_zones(
    client: ClientOption,
    format: FormatOption = None,
    simple: SimpleOption = False,
    full: FullOption = False,
    json: JsonOption = False,
) -> None:
    """List DNS zones configured in Cloudflare."""
    try:
        config = Config()
        client_config = config.get_client(client)
        cf_config = get_cloudflare_config(client_config)

        with CloudflareClient(cf_config) as cf:
            zones = cf.list_zones()

        handler = OutputHandler(
            format_fields=format,
            simple=simple,
            full=full,
            force_json=json,
            default_simple_field=ZONE_SIMPLE_FIELD,
            default_columns=ZONE_COLUMNS_DEFAULT,
            all_columns=ZONE_COLUMNS_ALL,
        )
        handler.output(zones)

    except Exception as e:
        handle_error(e)


@app.command("cf-zone-data")
def cf_zone_data(
    zone: Annotated[str, typer.Argument(help="Zone/domain name")],
    client: ClientOption,
    type: Annotated[
        Optional[str],
        typer.Option(
            "--type",
            "-t",
            help="Filter by record type(s), comma-separated (e.g., a,cname,mx)",
        ),
    ] = None,
    format: FormatOption = None,
    simple: SimpleOption = False,
    full: FullOption = False,
    json: JsonOption = False,
) -> None:
    """List DNS records for a zone in Cloudflare."""
    try:
        config = Config()
        client_config = config.get_client(client)
        cf_config = get_cloudflare_config(client_config)

        # Parse record types
        record_types = None
        if type:
            record_types = [t.strip().upper() for t in type.split(",")]

        with CloudflareClient(cf_config) as cf:
            records = cf.list_dns_records(zone, record_types)

        handler = OutputHandler(
            format_fields=format,
            simple=simple,
            full=full,
            force_json=json,
            default_simple_field=RECORD_SIMPLE_FIELD,
            default_columns=RECORD_COLUMNS_DEFAULT,
            all_columns=RECORD_COLUMNS_ALL,
        )
        handler.output(records)

    except Exception as e:
        handle_error(e)


@app.command("hz-vms")
def hz_vms(
    client: ClientOption,
    format: FormatOption = None,
    simple: SimpleOption = False,
    full: FullOption = False,
    json: JsonOption = False,
) -> None:
    """List virtual machines in Hetzner Cloud."""
    try:
        config = Config()
        client_config = config.get_client(client)
        hz_config = get_hetzner_config(client_config)

        with HetznerCloudClient(hz_config) as hcloud:
            servers = hcloud.list_servers()

        handler = OutputHandler(
            format_fields=format,
            simple=simple,
            full=full,
            force_json=json,
            default_simple_field=VM_SIMPLE_FIELD,
            default_columns=VM_COLUMNS_DEFAULT,
            all_columns=VM_COLUMNS_ALL,
        )
        handler.output(servers)

    except Exception as e:
        handle_error(e)


@app.command("hz-pcs")
def hz_pcs(
    client: ClientOption,
    format: FormatOption = None,
    simple: SimpleOption = False,
    full: FullOption = False,
    json: JsonOption = False,
) -> None:
    """List physical/dedicated servers in Hetzner Robot."""
    try:
        config = Config()
        client_config = config.get_client(client)
        hz_config = get_hetzner_config(client_config)

        with HetznerRobotClient(hz_config) as robot:
            servers = robot.list_servers()

        handler = OutputHandler(
            format_fields=format,
            simple=simple,
            full=full,
            force_json=json,
            default_simple_field=SERVER_SIMPLE_FIELD,
            default_columns=SERVER_COLUMNS_DEFAULT,
            all_columns=SERVER_COLUMNS_ALL,
        )
        handler.output(servers)

    except Exception as e:
        handle_error(e)


@app.command("clients")
def list_clients() -> None:
    """List all configured clients."""
    try:
        config = Config()
        clients = config.list_clients()

        if not clients:
            print_error("No clients configured")
            raise typer.Exit(1)

        for c in clients:
            print(c)

    except ConfigNotFoundError:
        print_error("No configuration file found. Run 'clientdata login' to create one.")
        raise typer.Exit(1)
    except Exception as e:
        handle_error(e)


if __name__ == "__main__":
    app()
