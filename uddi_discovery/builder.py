"""High-level pipelines composed from `ipam.py` + `simulator.py`.

`build_demo_network`: ensure container → ensure subnet → upsert N themed hosts.
`simulate_into_subnet`: skip hierarchy, just upsert N hosts into a given CIDR.
`clear_simulated`: remove every disco_scanner-tagged address (preserves
hierarchy).
"""

from __future__ import annotations

import ipaddress
from typing import Any

from .client import CSPClient
from .ipam import (
    delete_address,
    ensure_address_block,
    ensure_subnet,
    get_ip_space,
    list_simulated,
    upsert_host,
)
from .simulator import generate, generate_dual
from .tag_schema import to_tags


SANDBOX_V4 = ipaddress.ip_network("198.18.0.0/15")          # RFC 2544 TEST-NET-2
SANDBOX_V6 = ipaddress.ip_network("2001:db8::/32")          # RFC 3849 documentation prefix


def _validate_cidr(cidr: str, *, allow_any: bool):
    net = ipaddress.ip_network(cidr, strict=False)
    if allow_any:
        return net
    if isinstance(net, ipaddress.IPv6Network):
        if not net.subnet_of(SANDBOX_V6):
            raise ValueError(
                f"refusing to operate on {cidr}: must be inside 2001:db8::/32 "
                "(RFC 3849 documentation prefix). Pass allow_any_cidr=True to override."
            )
    else:
        if not net.subnet_of(SANDBOX_V4):
            raise ValueError(
                f"refusing to operate on {cidr}: must be inside 198.18.0.0/15 "
                "(TEST-NET-2 sandbox). Pass allow_any_cidr=True to override."
            )
    return net


def _ensure_hierarchy(
    client: CSPClient,
    *,
    space_id: str,
    container_cidr: str,
    subnet_cidr: str,
    label: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    cont_net = ipaddress.ip_network(container_cidr, strict=False)
    sub_net = ipaddress.ip_network(subnet_cidr, strict=False)
    if sub_net.version != cont_net.version:
        raise ValueError(
            f"protocol mismatch: subnet {subnet_cidr} is IPv{sub_net.version}, "
            f"container {container_cidr} is IPv{cont_net.version}"
        )
    if not sub_net.subnet_of(cont_net):
        raise ValueError(f"subnet {subnet_cidr} is not inside container {container_cidr}")
    block = ensure_address_block(
        client, space_id=space_id, cidr=container_cidr,
        name=f"uddi-disco-{label}-{container_cidr.replace('/', '_').replace(':', '-')}",
    )
    subnet = ensure_subnet(
        client, space_id=space_id, cidr=subnet_cidr,
        name=f"uddi-disco-{label}-{subnet_cidr.replace('/', '_').replace(':', '-')}",
    )
    return block, subnet


def build_demo_network(
    client: CSPClient,
    *,
    ip_space: str,
    container_cidr: str | None = None,
    subnet_cidr: str | None = None,
    container_cidr_v6: str | None = None,
    subnet_cidr_v6: str | None = None,
    theme: str = "random",
    host_count: int = 10,
    seed: int | None = None,
    allow_any_cidr: bool = False,
) -> dict[str, Any]:
    """End-to-end demo build. Idempotent. Supports v4-only, v6-only, dual-stack.

    Argument combos:
      - v4-only:    container_cidr + subnet_cidr
      - v6-only:    container_cidr_v6 + subnet_cidr_v6
      - dual-stack: all four
    """
    has_v4 = bool(container_cidr and subnet_cidr)
    has_v6 = bool(container_cidr_v6 and subnet_cidr_v6)
    if not (has_v4 or has_v6):
        raise ValueError("provide at least one of (container_cidr+subnet_cidr) or (container_cidr_v6+subnet_cidr_v6)")
    if container_cidr and not subnet_cidr:
        raise ValueError("container_cidr requires subnet_cidr")
    if container_cidr_v6 and not subnet_cidr_v6:
        raise ValueError("container_cidr_v6 requires subnet_cidr_v6")

    for c in filter(None, [container_cidr, subnet_cidr, container_cidr_v6, subnet_cidr_v6]):
        _validate_cidr(c, allow_any=allow_any_cidr)

    space = get_ip_space(client, ip_space)
    space_id = space["id"]

    result: dict[str, Any] = {
        "ip_space": space["name"], "theme": theme,
        "created": 0, "updated": 0, "sample": [], "space_id": space_id,
    }

    if has_v4:
        block, subnet = _ensure_hierarchy(client, space_id=space_id,
                                           container_cidr=container_cidr,
                                           subnet_cidr=subnet_cidr, label="v4")
        result["container"] = container_cidr
        result["subnet"] = subnet_cidr
        result["container_id"] = block.get("id")
        result["subnet_id"] = subnet.get("id")
    if has_v6:
        block6, subnet6 = _ensure_hierarchy(client, space_id=space_id,
                                             container_cidr=container_cidr_v6,
                                             subnet_cidr=subnet_cidr_v6, label="v6")
        result["container_v6"] = container_cidr_v6
        result["subnet_v6"] = subnet_cidr_v6
        result["container_v6_id"] = block6.get("id")
        result["subnet_v6_id"] = subnet6.get("id")

    if has_v4 and has_v6:
        rows = generate_dual(subnet_cidr, subnet_cidr_v6, count=host_count,
                             theme=theme, seed=seed)
        for row in rows:
            extra = {"disco_ipv4": row["ip"], "disco_ipv6": row["ip_v6"]}
            tags = {**to_tags(row["fields"], theme=theme), **extra}
            action, _ = upsert_host(
                client, space_id=space_id, ips=[row["ip"], row["ip_v6"]],
                hostname=row["hostname"], tags=tags,
            )
            result["created" if action == "created" else "updated"] += 1
            if len(result["sample"]) < 3:
                result["sample"].append(f"{row['ip']} / {row['ip_v6']}  {row['hostname']}")
    else:
        which_cidr = subnet_cidr if has_v4 else subnet_cidr_v6
        rows = generate(which_cidr, count=host_count, theme=theme, seed=seed)
        for row in rows:
            tags = to_tags(row["fields"], theme=theme)
            action, _ = upsert_host(
                client, space_id=space_id, ips=row["ip"],
                hostname=row["hostname"], tags=tags,
            )
            result["created" if action == "created" else "updated"] += 1
            if len(result["sample"]) < 3:
                result["sample"].append(f"{row['ip']} {row['hostname']}")

    return result


def simulate_into_subnet(
    client: CSPClient,
    *,
    ip_space: str,
    cidr: str | None = None,
    cidr_v6: str | None = None,
    theme: str = "random",
    host_count: int = 10,
    seed: int | None = None,
    allow_any_cidr: bool = False,
) -> dict[str, Any]:
    """Drop N themed hosts into an existing subnet (no hierarchy creation).

    v4-only, v6-only, or dual-stack — same combinatorics as build_demo_network.
    """
    if not (cidr or cidr_v6):
        raise ValueError("provide cidr and/or cidr_v6")
    for c in filter(None, [cidr, cidr_v6]):
        _validate_cidr(c, allow_any=allow_any_cidr)
    space = get_ip_space(client, ip_space)
    space_id = space["id"]
    created = updated = 0
    if cidr and cidr_v6:
        rows = generate_dual(cidr, cidr_v6, count=host_count, theme=theme, seed=seed)
        for row in rows:
            extra = {"disco_ipv4": row["ip"], "disco_ipv6": row["ip_v6"]}
            tags = {**to_tags(row["fields"], theme=theme), **extra}
            action, _ = upsert_host(client, space_id=space_id,
                                    ips=[row["ip"], row["ip_v6"]],
                                    hostname=row["hostname"], tags=tags)
            if action == "created":
                created += 1
            else:
                updated += 1
    else:
        which = cidr or cidr_v6
        rows = generate(which, count=host_count, theme=theme, seed=seed)
        for row in rows:
            tags = to_tags(row["fields"], theme=theme)
            action, _ = upsert_host(client, space_id=space_id, ips=row["ip"],
                                    hostname=row["hostname"], tags=tags)
            if action == "created":
                created += 1
            else:
                updated += 1
    return {
        "ip_space": space["name"], "cidr": cidr, "cidr_v6": cidr_v6,
        "theme": theme, "created": created, "updated": updated,
    }


def clear_simulated(client: CSPClient, *, ip_space: str) -> dict[str, Any]:
    space = get_ip_space(client, ip_space)
    addrs = list_simulated(client, space_id=space["id"])
    deleted = 0
    for a in addrs:
        delete_address(client, a["id"])
        deleted += 1
    return {"ip_space": space["name"], "deleted": deleted}


def list_simulated_records(client: CSPClient, *, ip_space: str) -> dict[str, Any]:
    space = get_ip_space(client, ip_space)
    addrs = list_simulated(client, space_id=space["id"])
    return {
        "ip_space": space["name"],
        "count": len(addrs),
        "records": [
            {"ip": a.get("address"),
             "names": a.get("names") or [],
             "theme": (a.get("tags") or {}).get("disco_theme"),
             "id": a.get("id")}
            for a in addrs
        ],
    }
