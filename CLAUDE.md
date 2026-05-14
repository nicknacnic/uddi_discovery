# uddi_discovery — agent notes

MCP + CLI tool that *simulates* discovery against Infoblox Universal DDI by writing `ipam/host` records with `disco_*` tags. Mirrors the pattern of `nios_discovery_csv-internal` but retargeted to the public UDDI API. There is no UDDI-side `setdiscoverycsv` equivalent; UAI surfaces simulated hosts via its DDI provider pull on the next reconciliation cycle.

## Hard rules

- **Shared `.env`:** symlinked to `../reef/.env`. Never duplicate `INFOBLOX_API_KEY`. Approval gate var is `UDDI_APPLY_APPROVAL` (not REEF's — distinct so a one-key REEF gate doesn't unintentionally auth UDDI writes).
- **Tenant guardrails:** all test writes must target IP space `LAYER8` (NOT `default-LAYER8`) and CIDRs inside `198.18.0.0/15` (TEST-NET-2). The MCP/CLI tools refuse other ranges by default — override with `--allow_any_cidr` only when the user explicitly asks.
- **Idempotent upsert:** check before POST; PATCH existing addresses instead of duplicating.
- **No address_block / subnet deletion** in `uddi_clear_simulated` — only `ipam/address` rows tagged `disco_scanner=uddi_discovery`. Hierarchy is durable.
- **Rate limit:** start at 5 req/s; back off on 429. CSP rate-limits aggressively.

## Endpoints used (all `/api/ddi/v1`)

- `GET  /ipam/ip_space?_filter=name=="…"`
- `POST /ipam/address_block`
- `POST /ipam/subnet`
- `GET  /ipam/address?_filter=address=="…" and space=="…"`
- `POST /ipam/host`
- `PATCH /ipam/address/{id}`
- `DELETE /ipam/address/{id}`

Auth: `Authorization: Token $INFOBLOX_API_KEY`. Base: `https://csp.infoblox.com`.
