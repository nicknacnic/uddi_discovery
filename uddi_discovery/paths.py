"""CSP API path constants — UDDI/DDI IPAM subset.

Single source of truth for endpoint paths. Mirrors the pattern of
`reef/reef/csp_paths.py`, scoped to the surface this project writes.
"""

from __future__ import annotations

CSP_BASE = "https://csp.infoblox.com"

# DDI / IPAM
IPAM_IP_SPACE = "/api/ddi/v1/ipam/ip_space"
IPAM_ADDRESS_BLOCK = "/api/ddi/v1/ipam/address_block"
IPAM_SUBNET = "/api/ddi/v1/ipam/subnet"
IPAM_ADDRESS = "/api/ddi/v1/ipam/address"
IPAM_HOST = "/api/ddi/v1/ipam/host"
IPAM_HOST_BY_ID = "/api/ddi/v1/ipam/host/{host_id}"
IPAM_ADDRESS_BY_ID = "/api/ddi/v1/ipam/address/{address_id}"

# Identity / sanity
V2_CURRENT_USER = "/v2/current_user"

# Tag namespace used to mark synthetic discovery records.
DISCO_SCANNER_VALUE = "uddi_discovery"
