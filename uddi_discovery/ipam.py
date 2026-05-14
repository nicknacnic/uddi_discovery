"""IPAM ensure/upsert primitives.

Everything is idempotent: each `ensure_*` returns the existing object if a
match is found, otherwise creates it. `upsert_host` does the address-lookup-
then-POST-or-PATCH dance.
"""

from __future__ import annotations

import ipaddress
from typing import Any

from .client import CSPClient, CSPError
from .paths import (
    DISCO_SCANNER_VALUE,
    IPAM_ADDRESS,
    IPAM_ADDRESS_BLOCK,
    IPAM_ADDRESS_BY_ID,
    IPAM_HOST,
    IPAM_IP_SPACE,
    IPAM_SUBNET,
)


def _filter_one(client: CSPClient, path: str, expr: str, *, fields: str = "id,address,cidr,name,tags,comment,space") -> dict[str, Any] | None:
    data = client.get(path, _filter=expr, _fields=fields)
    results = data.get("results") or []
    return results[0] if results else None


def get_ip_space(client: CSPClient, name: str) -> dict[str, Any]:
    """Fetch IP space by exact name. Raises if absent — we never auto-create."""
    found = _filter_one(client, IPAM_IP_SPACE, f'name=="{name}"', fields="id,name,comment")
    if not found:
        raise RuntimeError(
            f'IP space "{name}" not found in this tenant. '
            "Refusing to auto-create — verify your token is pointed at the right realm."
        )
    return found


def ensure_address_block(
    client: CSPClient,
    *,
    space_id: str,
    cidr: str,
    name: str | None = None,
    comment: str = "uddi_discovery container",
) -> dict[str, Any]:
    """Get-or-create an address block (`<address>/<cidr>` inside space)."""
    addr, _, prefix = cidr.partition("/")
    expr = f'space=="{space_id}" and address=="{addr}" and cidr=={prefix}'
    found = _filter_one(client, IPAM_ADDRESS_BLOCK, expr)
    if found:
        return found
    body: dict[str, Any] = {
        "space": space_id,
        "address": addr,
        "cidr": int(prefix),
        "comment": comment,
    }
    if name:
        body["name"] = name
    resp = client.post(IPAM_ADDRESS_BLOCK, body)
    return resp.get("result") or resp.get("results") or resp


def ensure_subnet(
    client: CSPClient,
    *,
    space_id: str,
    cidr: str,
    name: str | None = None,
    comment: str = "uddi_discovery subnet",
) -> dict[str, Any]:
    addr, _, prefix = cidr.partition("/")
    expr = f'space=="{space_id}" and address=="{addr}" and cidr=={prefix}'
    found = _filter_one(client, IPAM_SUBNET, expr)
    if found:
        return found
    body: dict[str, Any] = {
        "space": space_id,
        "address": addr,
        "cidr": int(prefix),
        "comment": comment,
    }
    if name:
        body["name"] = name
    resp = client.post(IPAM_SUBNET, body)
    return resp.get("result") or resp.get("results") or resp


def find_address(client: CSPClient, *, space_id: str, ip: str) -> dict[str, Any] | None:
    expr = f'space=="{space_id}" and address=="{ip}"'
    return _filter_one(client, IPAM_ADDRESS, expr, fields="id,address,tags,comment,host,names")


def upsert_host(
    client: CSPClient,
    *,
    space_id: str,
    ips: list[str] | str,
    hostname: str,
    tags: dict[str, str],
) -> tuple[str, dict[str, Any]]:
    """Idempotently land a synthetic host bound to one or more addresses.

    `ips` may be a single string or a list (for dual-stack v4+v6). All
    listed addresses go on the host's `addresses` array; each address
    record gets the same `disco_*` tags.

    Returns (action, record): "created" if no address pre-existed,
    "updated" if any did (the host POST is skipped and tags are PATCHed
    onto each existing address).
    """
    if isinstance(ips, str):
        ips = [ips]
    if not ips:
        raise ValueError("upsert_host requires at least one IP")

    existing_by_ip = {ip: find_address(client, space_id=space_id, ip=ip) for ip in ips}
    any_existing = any(existing_by_ip.values())

    if any_existing:
        # Pure PATCH path — merge tags onto every address that exists.
        for ip, addr in existing_by_ip.items():
            if not addr:
                continue
            merged = dict(addr.get("tags") or {})
            merged.update(tags)
            client.patch(
                f"/api/ddi/v1/{addr['id']}",
                {"tags": merged,
                 "comment": addr.get("comment") or f"uddi_discovery / {hostname}"},
            )
        return "updated", {"hostname": hostname, "addresses": ips}

    body = {
        "name": hostname,
        "addresses": [{"address": ip, "space": space_id} for ip in ips],
        "tags": tags,
        "comment": f"uddi_discovery / {hostname}",
    }
    resp = client.post(IPAM_HOST, body)
    # POST /ipam/host doesn't propagate tags to the address records.
    # Re-fetch each address and PATCH tags so disco_* filters work.
    for ip in ips:
        addr = find_address(client, space_id=space_id, ip=ip)
        if addr:
            client.patch(
                f"/api/ddi/v1/{addr['id']}",
                {"tags": tags, "comment": f"uddi_discovery / {hostname}"},
            )
    return "created", resp.get("result") or resp


def list_simulated(client: CSPClient, *, space_id: str) -> list[dict[str, Any]]:
    """Return ipam/address records tagged disco_scanner=uddi_discovery."""
    expr = f'space=="{space_id}" and tags.disco_scanner=="{DISCO_SCANNER_VALUE}"'
    data = client.get(IPAM_ADDRESS, _filter=expr, _fields="id,address,tags,comment,names,host")
    return data.get("results") or []


def delete_address(client: CSPClient, addr_id: str) -> None:
    # addr_id may be "ipam/address/<uuid>" — DELETE under /api/ddi/v1/
    if addr_id.startswith("ipam/"):
        client.delete(f"/api/ddi/v1/{addr_id}")
    else:
        client.delete(f"{IPAM_ADDRESS}/{addr_id}")
