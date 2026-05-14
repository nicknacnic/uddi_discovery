"""CLI mirror of the MCP tools.

Useful for end-to-end testing without spinning up the MCP transport. Subcommand
names match the MCP tool names with the `uddi_` prefix stripped.
"""

from __future__ import annotations

import json
import os
import sys

import click

from .builder import (
    build_demo_network,
    clear_simulated,
    list_simulated_records,
    simulate_into_subnet,
)
from .client import CSPClient
from .themes import THEMES


def _gate_or_die(approval_token: str) -> None:
    expected = os.environ.get("UDDI_APPLY_APPROVAL")
    if not expected:
        click.echo("error: UDDI_APPLY_APPROVAL env var not set", err=True)
        sys.exit(2)
    if approval_token != expected:
        click.echo("error: --approval-token does not match UDDI_APPLY_APPROVAL", err=True)
        sys.exit(2)


def _out(obj) -> None:
    click.echo(json.dumps(obj, indent=2, default=str))


@click.group()
def main() -> None:
    """uddi-discovery — simulate discovery against UDDI."""


@main.command()
@click.option("--container-cidr", default=None, help="v4 address_block CIDR, e.g. 198.18.0.0/16")
@click.option("--subnet-cidr", default=None, help="v4 subnet CIDR inside the container")
@click.option("--container-cidr-v6", default=None, help="v6 address_block CIDR, e.g. 2001:db8::/48")
@click.option("--subnet-cidr-v6", default=None, help="v6 subnet CIDR inside the v6 container")
@click.option("--theme", default="random", type=click.Choice(sorted(THEMES)))
@click.option("--count", "host_count", default=10, type=int)
@click.option("--ip-space", default="LAYER8")
@click.option("--approval-token", default="")
@click.option("--seed", default=None, type=int)
@click.option("--allow-any-cidr", is_flag=True)
def build(container_cidr, subnet_cidr, container_cidr_v6, subnet_cidr_v6,
          theme, host_count, ip_space, approval_token, seed, allow_any_cidr):
    """Build demo network: container → subnet → N themed hosts. v4, v6, or dual-stack."""
    _gate_or_die(approval_token)
    with CSPClient() as c:
        _out(build_demo_network(
            c, ip_space=ip_space,
            container_cidr=container_cidr, subnet_cidr=subnet_cidr,
            container_cidr_v6=container_cidr_v6, subnet_cidr_v6=subnet_cidr_v6,
            theme=theme, host_count=host_count,
            seed=seed, allow_any_cidr=allow_any_cidr,
        ))


@main.command()
@click.option("--cidr", default=None, help="existing v4 subnet CIDR")
@click.option("--cidr-v6", default=None, help="existing v6 subnet CIDR")
@click.option("--theme", default="random", type=click.Choice(sorted(THEMES)))
@click.option("--count", "host_count", default=10, type=int)
@click.option("--ip-space", default="LAYER8")
@click.option("--approval-token", default="")
@click.option("--seed", default=None, type=int)
@click.option("--allow-any-cidr", is_flag=True)
def simulate(cidr, cidr_v6, theme, host_count, ip_space, approval_token, seed, allow_any_cidr):
    """Drop N themed hosts into an existing subnet. v4, v6, or dual-stack."""
    _gate_or_die(approval_token)
    with CSPClient() as c:
        _out(simulate_into_subnet(
            c, ip_space=ip_space, cidr=cidr, cidr_v6=cidr_v6,
            theme=theme, host_count=host_count, seed=seed,
            allow_any_cidr=allow_any_cidr,
        ))


@main.command(name="list")
@click.option("--ip-space", default="LAYER8")
def list_(ip_space):
    """List all simulated addresses."""
    with CSPClient() as c:
        _out(list_simulated_records(c, ip_space=ip_space))


@main.command()
@click.option("--ip-space", default="LAYER8")
@click.option("--approval-token", default="")
def clear(ip_space, approval_token):
    """Delete every simulated address (preserves subnet/container)."""
    _gate_or_die(approval_token)
    with CSPClient() as c:
        _out(clear_simulated(c, ip_space=ip_space))


@main.command()
def themes():
    """List cosmetic themes."""
    _out(sorted(THEMES))


if __name__ == "__main__":
    main()
