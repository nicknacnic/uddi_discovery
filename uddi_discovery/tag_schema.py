"""Canonical `disco_*` tag namespace for simulated discovery records.

Names mirror the empirically-confirmed NIOS `discoverydata.*` writable fields
(see `nios_discovery_csv-internal/schema/discovery_schema.json`) so themed row
dicts from the NIOS repo translate directly to UDDI tag dicts.

UDDI tags are flat string→string. Anything non-string is coerced.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .paths import DISCO_SCANNER_VALUE


# Maps logical NIOS CSV field names → UDDI tag keys.
FIELD_TO_TAG: dict[str, str] = {
    "discovered_name": "disco_discovered_name",
    "ap_name": "disco_ap_name",
    "device_vendor": "disco_vendor",
    "device_model": "disco_model",
    "device_type": "disco_device_type",
    "os": "disco_os",
    "open_ports": "disco_open_ports",
    "mac_address": "disco_mac",
    "netbios_name": "disco_netbios_name",
    "device_contact": "disco_device_contact",
    "device_location": "disco_device_location",
    "device_management_ip": "disco_device_management_ip",
    "device_port_name": "disco_device_port_name",
    "device_port_type": "disco_device_port_type",
    "device_port_speed": "disco_device_port_speed",
    "bgp_as": "disco_bgp_as",
    "vlan_id": "disco_vlan_id",
    "vlan_name": "disco_vlan_name",
    "network_segment_name": "disco_network_segment",
    "tenant": "disco_tenant",
    "discoverer": "disco_discoverer",
}


def to_tags(fields: dict[str, Any], *, theme: str | None = None) -> dict[str, str]:
    """Convert a generator field-dict (NIOS CSV names) into UDDI tags.

    Always stamps `disco_scanner` and `disco_first_seen`. Theme name, when
    given, is stamped as `disco_theme` so tagged readbacks can group.
    """
    out: dict[str, str] = {
        "disco_scanner": DISCO_SCANNER_VALUE,
        "disco_first_seen": datetime.now(tz=timezone.utc).isoformat(timespec="seconds"),
    }
    if theme:
        out["disco_theme"] = theme
    for k, v in fields.items():
        if v is None or v == "":
            continue
        tag = FIELD_TO_TAG.get(k)
        if tag is None:
            continue
        out[tag] = str(v)
    return out
