"""Slim themed-host generator for UDDI demo networks.

Picks a weighted device profile (endpoint/server/printer/switch/etc.), fills
plausible vendor/model/OS/ports/MAC fields, then layers a cosmetic theme
override (darknet/bsg/tng/random) on top. The output is a list of dicts keyed
by NIOS CSV field names so `tag_schema.to_tags` can convert them directly.
"""

from __future__ import annotations

import dataclasses
import ipaddress
import random
from typing import Iterable

from .themes import THEMES, apply as apply_theme


@dataclasses.dataclass
class _Profile:
    name: str
    weight: int
    vendor: str
    models: tuple[str, ...]
    device_type: str
    oui: tuple[str, ...]
    os_pool: tuple[str, ...]
    open_ports_pool: tuple[str, ...]
    host_prefix: str
    port_speed: str = "1G"


_PROFILES: tuple[_Profile, ...] = (
    _Profile("endpoint_win", 35, "Dell",
             ("Latitude 7440", "OptiPlex 7080", "Latitude 5440"),
             "Endpoint", ("a45e60", "f4b520", "d4ae52"),
             ("Windows 11 24H2", "Windows 11 23H2", "Windows 10 22H2"),
             ("TCP:135,139,445,3389 UDP:137,138", "TCP:445 UDP:137"),
             "ws"),
    _Profile("endpoint_mac", 20, "Apple",
             ("MacBook Pro 14", "MacBook Air 13", "Mac mini M2"),
             "Endpoint", ("3c2200", "f0182b", "8866a5"),
             ("macOS Sonoma 14.5", "macOS Sequoia 15.1"),
             ("TCP:22,88,445,548 UDP:5353",),
             "mac"),
    _Profile("server_linux", 15, "Dell",
             ("PowerEdge R740", "PowerEdge R750"),
             "Server", ("a45e60", "d4ae52"),
             ("Ubuntu 22.04.4 LTS", "RHEL 9.4", "Rocky Linux 9.3"),
             ("TCP:22,80,443 UDP:", "TCP:22,53,80,443 UDP:53"),
             "srv", "10G"),
    _Profile("printer", 7, "HP",
             ("LaserJet Pro M428fdw", "OfficeJet Pro 9015"),
             "Printer", ("9457a5", "9c5c8e"),
             ("HP FutureSmart 5",),
             ("TCP:80,443,515,631,9100 UDP:161,5353",),
             "prn"),
    _Profile("iot_camera", 4, "Axis",
             ("M3215-LVE", "P3265-LVE"),
             "IP Camera", ("accc8e", "b8a44f"),
             ("AXIS OS 11.10",),
             ("TCP:80,443,554 UDP:5353",),
             "cam"),
    _Profile("voip_phone", 3, "Cisco",
             ("CP-8865", "CP-8841"),
             "VoIP Phone", ("00170e", "6c41f7"),
             ("Cisco IP Phone 14.2",),
             ("TCP:80,443,5060 UDP:5060",),
             "phone"),
    _Profile("wireless_ap", 5, "Aruba",
             ("AP-635", "AP-505"),
             "Wireless AP", ("00408c", "b4cef6"),
             ("ArubaOS 8.11.2.1",),
             ("TCP:22,443 UDP:161,514",),
             "ap"),
    _Profile("switch", 5, "Cisco",
             ("Catalyst 9300-48P", "Nexus 9336C"),
             "Switch", ("00170e", "001ac1"),
             ("Cisco IOS XE 17.12.3",),
             ("TCP:22,443 UDP:161,162",),
             "sw", "10G"),
    _Profile("router", 1, "Cisco",
             ("ISR 4451-X", "ASR 1001-X"),
             "Router", ("00170e",),
             ("Cisco IOS XE 17.12.3",),
             ("TCP:22,179,443 UDP:161",),
             "rtr", "10G"),
)


def _mac(rng: random.Random, oui: str) -> str:
    parts = [oui[i:i + 2] for i in (0, 2, 4)] + [f"{rng.randint(0,255):02x}" for _ in range(3)]
    return ":".join(parts)


def _pick_profile(rng: random.Random) -> _Profile:
    total = sum(p.weight for p in _PROFILES)
    target = rng.randrange(total)
    acc = 0
    for p in _PROFILES:
        acc += p.weight
        if target < acc:
            return p
    return _PROFILES[-1]


_REALISTIC_LOCATIONS = ("HQ Floor 2 IDF", "DC1 Rack A12", "Branch-NY Closet 1",
                        "Server Room", "Lobby")
_REALISTIC_CONTACTS = ("noc@example.com", "netops@example.com",
                       "helpdesk@example.com")


def _default_hostname(rng: random.Random, p: _Profile, idx: int) -> str:
    site = rng.choice(("hq", "ny", "sf", "lon"))
    return f"{p.host_prefix}-{site}-{idx:03d}.corp.example.com"


def _pick_v6(rng: random.Random, net: ipaddress.IPv6Network, count: int) -> list[ipaddress.IPv6Address]:
    """Pick `count` random IPv6 host addresses inside `net`.

    For /64 (typical) the host count is 2^64 — far too many to enumerate.
    Sample random ints across [1, num_addresses-2] instead.
    """
    base = int(net.network_address)
    span = net.num_addresses
    if span < 4:
        # tiny prefix (/126, /127), fall back to enumerate
        all_hosts = list(net.hosts())
        if count > len(all_hosts):
            raise ValueError(f"count={count} exceeds usable hosts ({len(all_hosts)}) in {net}")
        return sorted(rng.sample(all_hosts, count))
    seen: set[int] = set()
    while len(seen) < count:
        offset = rng.randrange(1, span - 1)
        seen.add(offset)
    return sorted(ipaddress.IPv6Address(base + o) for o in seen)


def generate(
    cidr: str,
    *,
    count: int,
    theme: str = "random",
    seed: int | None = None,
    reserved_first: int = 1,
    reserved_last: int = 1,
) -> list[dict]:
    """Yield `count` host records spread across usable IPs in `cidr`.

    Accepts both IPv4 and IPv6 CIDRs. For IPv6, samples random interface
    IDs across the prefix's address space rather than enumerating hosts.

    Each record contains:
      ip, hostname (used as the host record's `name`),
      and field-keyed metadata feeding `tag_schema.to_tags`.
    """
    if theme not in THEMES:
        raise ValueError(f"unknown theme '{theme}'; valid: {sorted(THEMES)}")

    rng = random.Random(seed)
    net = ipaddress.ip_network(cidr, strict=False)
    if isinstance(net, ipaddress.IPv6Network):
        picked = _pick_v6(rng, net, count)
    else:
        hosts = list(net.hosts())
        if reserved_first or reserved_last:
            end = -reserved_last if reserved_last else None
            hosts = hosts[reserved_first:end]
        if count > len(hosts):
            raise ValueError(f"count={count} exceeds usable hosts ({len(hosts)}) in {cidr}")
        picked = rng.sample(hosts, count)
        picked.sort()

    out: list[dict] = []
    for idx, ip in enumerate(picked, start=1):
        p = _pick_profile(rng)
        themed_name = apply_theme(theme, "discovered_name", p.name, rng=rng)
        themed_loc = apply_theme(theme, "device_location", p.name, rng=rng)
        themed_contact = apply_theme(theme, "device_contact", p.name, rng=rng)
        themed_vendor = apply_theme(theme, "device_vendor", p.name, rng=rng)
        themed_model = apply_theme(theme, "device_model", p.name, rng=rng)
        themed_discoverer = apply_theme(theme, "discoverer", p.name, rng=rng)
        themed_tenant = apply_theme(theme, "tenant", p.name, rng=rng)

        hostname = themed_name or _default_hostname(rng, p, idx)
        fields = {
            "discovered_name": hostname,
            "device_vendor": themed_vendor or p.vendor,
            "device_model": themed_model or rng.choice(p.models),
            "device_type": p.device_type,
            "os": rng.choice(p.os_pool),
            "open_ports": rng.choice(p.open_ports_pool),
            "mac_address": _mac(rng, rng.choice(p.oui)),
            "device_location": themed_loc or rng.choice(_REALISTIC_LOCATIONS),
            "device_contact": themed_contact or rng.choice(_REALISTIC_CONTACTS),
            "device_port_speed": p.port_speed,
            "discoverer": themed_discoverer or "uddi_discovery simulator",
        }
        if themed_tenant:
            fields["tenant"] = themed_tenant
        out.append({"ip": str(ip), "hostname": hostname, "fields": fields})
    return out


def generate_dual(
    cidr_v4: str,
    cidr_v6: str,
    *,
    count: int,
    theme: str = "random",
    seed: int | None = None,
    reserved_first: int = 1,
    reserved_last: int = 1,
) -> list[dict]:
    """Generate `count` dual-stack host records: each has both v4 and v6.

    Both CIDRs must each support `count` distinct picks. The same hostname
    + field set apply to the paired addresses; both go into the host record's
    `addresses` array on POST.
    """
    v4_rows = generate(cidr_v4, count=count, theme=theme, seed=seed,
                       reserved_first=reserved_first, reserved_last=reserved_last)
    # offset the v6 RNG so paired picks aren't deterministic mirrors
    v6_seed = None if seed is None else seed ^ 0xA5A5A5A5
    v6_rows = generate(cidr_v6, count=count, theme=theme, seed=v6_seed,
                       reserved_first=reserved_first, reserved_last=reserved_last)
    out: list[dict] = []
    for v4, v6 in zip(v4_rows, v6_rows, strict=True):
        # Keep v4's hostname/fields as canonical; pair the v6.
        out.append({
            "ip": v4["ip"],
            "ip_v6": v6["ip"],
            "hostname": v4["hostname"],
            "fields": v4["fields"],
        })
    return out
