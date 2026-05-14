> **Superseded by [infoblox_discovery](https://github.com/nicknacnic/infoblox_discovery)** — one library, one MCP, supports both UDDI and NIOS with autodetected fan-out. This repo is archived.

# uddi_discovery

MCP-driven discovery *simulator* for Infoblox Universal DDI (UDDI / Cloud
Services Portal). Writes `ipam/host` records with `disco_*` tags so that
generated devices show up in IPAM and — on the next reconciliation —
in Universal Asset Insights as DDI-sourced assets.

There is no public "submit discovered assets" API in UDDI/UAI: UAI pulls
from configured providers (ServiceNow, CrowdStrike, AD, AWS, the DDI
itself), and CTEM's `/api/attack-surface/v1/assets` is read-only
externally. The closest analogue to NIOS's `setdiscoverycsv` trick is to
write through the public DDI IPAM CRUD endpoints and let UAI's provider
pull do the rest. That is what this project does.

Supports IPv4-only, IPv6-only, and dual-stack builds. Sandbox prefixes
are `198.18.0.0/15` (RFC 2544 TEST-NET-2) and `2001:db8::/32` (RFC 3849
documentation); `--allow-any-cidr` overrides.

## Prior art

- [seefor/bloxone-discovery](https://github.com/seefor/bloxone-discovery)
  by Sif Baksh — the minimum-viable working example of writing nmap-found
  hosts to BloxOne DDI via the `ipam/host` + `disco_*` tag pattern.
  This project's `ipam/host` payload shape is modelled directly on
  Sif's `scan2b1ddi.py`.
- An internal NIOS-side equivalent (not public) that populates
  `ipv4address.discovered_data` via the WAPI `setdiscoverycsv` trick;
  this project ports its themes, simulator structure, and MCP layout.

## Install

```bash
python3 -m venv .venv
.venv/bin/pip install -e .
ln -sf ../reef/.env .env   # share INFOBLOX_API_KEY with REEF
```

`.env` must define `INFOBLOX_API_KEY` (read/write CSP token) and
`UDDI_APPLY_APPROVAL` (any non-empty string; required to authorise writes).

## CLI

```bash
# v4-only demo
uddi-discovery build --container-cidr 198.18.0.0/16 \
                     --subnet-cidr 198.18.10.0/24 \
                     --theme tng --count 5 \
                     --approval-token "$UDDI_APPLY_APPROVAL"

# v6-only demo
uddi-discovery build --container-cidr-v6 2001:db8:dead::/48 \
                     --subnet-cidr-v6 2001:db8:dead::/64 \
                     --theme bsg --count 4 \
                     --approval-token "$UDDI_APPLY_APPROVAL"

# dual-stack demo
uddi-discovery build --container-cidr    198.18.0.0/16   \
                     --subnet-cidr       198.18.20.0/24  \
                     --container-cidr-v6 2001:db8:beef::/48 \
                     --subnet-cidr-v6    2001:db8:beef::/64 \
                     --theme tng --count 3 \
                     --approval-token "$UDDI_APPLY_APPROVAL"

uddi-discovery list                       # filter by disco_scanner tag
uddi-discovery clear --approval-token ... # remove tagged addresses (hierarchy preserved)
```

## MCP

`mcp_server.py` exposes the same tools over FastMCP stdio:

- `uddi_build_demo_network` — container → subnet → N themed hosts (v4 / v6 / dual)
- `uddi_simulate_discovery` — drop N themed hosts into an existing subnet
- `uddi_list_simulated` — read-only enumeration of `disco_scanner=uddi_discovery`
- `uddi_clear_simulated` — delete every tagged address
- `uddi_list_themes` — `bsg / darknet / random / tng`

Writes require both `UDDI_APPLY_APPROVAL` env var and a matching
`approval_token` arg (REEF's two-key gate).

## Safety

- All writes refuse CIDRs outside the RFC sandbox prefixes unless
  `--allow-any-cidr` is set.
- `ipam/address_block` and `ipam/subnet` are durable: `clear` removes
  only `ipam/address` rows tagged `disco_scanner=uddi_discovery`.
- Idempotent on re-run: existing addresses get a PATCH, not a duplicate POST.
- POST `/api/ddi/v1/ipam/host` does not propagate the host's tags to its
  address records; `upsert_host` PATCHes each address after the host
  POST so `disco_*` filters work on the first run, not only on reruns.
