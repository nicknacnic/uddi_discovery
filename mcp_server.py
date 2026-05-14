#!/usr/bin/env python3
"""FastMCP stdio server exposing the uddi_discovery toolkit.

Run: `python mcp_server.py`. Register via `~/.claude.json` as a stdio MCP
server pointing at this file. Reads INFOBLOX_API_KEY and UDDI_APPLY_APPROVAL
from `../reef/.env` (symlinked at `./.env`).

All write tools require BOTH:
  1. env var UDDI_APPLY_APPROVAL set to a non-empty value
  2. `approval_token` arg matching that env var

This is the same two-key gate REEF uses — prevents accidental writes when the
MCP server is left running.
"""

from __future__ import annotations

import os
import sys
from typing import Any

from uddi_discovery.builder import (
    build_demo_network,
    clear_simulated,
    list_simulated_records,
    simulate_into_subnet,
)
from uddi_discovery.client import CSPClient


def _gate(approval_token: str) -> dict[str, Any] | None:
    expected = os.environ.get("UDDI_APPLY_APPROVAL")
    if not expected:
        return {"error": "UDDI_APPLY_APPROVAL env var not set — refusing write"}
    if approval_token != expected:
        return {"error": "approval_token does not match UDDI_APPLY_APPROVAL env"}
    return None


def main() -> int:
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError:
        print("ERROR: mcp package not installed. Run: pip install mcp", file=sys.stderr)
        return 2

    mcp = FastMCP("uddi_discovery")

    @mcp.tool()
    def uddi_build_demo_network(
        container_cidr: str | None = None,
        subnet_cidr: str | None = None,
        container_cidr_v6: str | None = None,
        subnet_cidr_v6: str | None = None,
        theme: str = "random",
        host_count: int = 10,
        ip_space: str = "LAYER8",
        approval_token: str = "",
        seed: int | None = None,
        allow_any_cidr: bool = False,
    ) -> dict:
        """Build a hierarchical demo network: address_block → subnet → N themed
        hosts tagged disco_scanner=uddi_discovery. Idempotent. Supports
        IPv4-only, IPv6-only, or dual-stack — provide the corresponding pair(s)
        of CIDRs. v4 sandbox: 198.18.0.0/15. v6 sandbox: 2001:db8::/32."""
        gate = _gate(approval_token)
        if gate:
            return gate
        with CSPClient() as c:
            return build_demo_network(
                c, ip_space=ip_space,
                container_cidr=container_cidr, subnet_cidr=subnet_cidr,
                container_cidr_v6=container_cidr_v6, subnet_cidr_v6=subnet_cidr_v6,
                theme=theme, host_count=host_count,
                seed=seed, allow_any_cidr=allow_any_cidr,
            )

    @mcp.tool()
    def uddi_simulate_discovery(
        cidr: str | None = None,
        cidr_v6: str | None = None,
        theme: str = "random",
        host_count: int = 10,
        ip_space: str = "LAYER8",
        approval_token: str = "",
        seed: int | None = None,
        allow_any_cidr: bool = False,
    ) -> dict:
        """Drop N themed hosts into an existing subnet without touching
        hierarchy. Tags + idempotent. Pass cidr, cidr_v6, or both (dual-stack)."""
        gate = _gate(approval_token)
        if gate:
            return gate
        with CSPClient() as c:
            return simulate_into_subnet(
                c, ip_space=ip_space, cidr=cidr, cidr_v6=cidr_v6,
                theme=theme, host_count=host_count, seed=seed,
                allow_any_cidr=allow_any_cidr,
            )

    @mcp.tool()
    def uddi_list_simulated(ip_space: str = "LAYER8") -> dict:
        """Read-only: list every ipam/address tagged
        disco_scanner=uddi_discovery in the named IP space."""
        with CSPClient() as c:
            return list_simulated_records(c, ip_space=ip_space)

    @mcp.tool()
    def uddi_clear_simulated(
        ip_space: str = "LAYER8",
        approval_token: str = "",
    ) -> dict:
        """Delete every ipam/address tagged disco_scanner=uddi_discovery.
        Preserves address_block and subnet hierarchy."""
        gate = _gate(approval_token)
        if gate:
            return gate
        with CSPClient() as c:
            return clear_simulated(c, ip_space=ip_space)

    @mcp.tool()
    def uddi_list_themes() -> list[str]:
        """List available cosmetic themes."""
        from uddi_discovery.themes import THEMES
        return sorted(THEMES)

    mcp.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
