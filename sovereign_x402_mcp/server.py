#!/usr/bin/env python3
"""
Sovereign x402 MCP Server (`sovereign_x402_mcp/server.py`).

Zero-dependency Model Context Protocol (MCP) JSON-RPC 2.0 stdio server that lets
Claude Desktop, Cursor, Windsurf, Cline, and autonomous AI agents invoke all 6
deterministic Data, SEO, Log Forensics & Web3 Security x402 Base Mainnet USDC APIs:
  1. csv_pii_audit           ($0.01 USDC) — CSV/JSON hygiene, PII redaction & SQL DDL
  2. seo_page_audit          ($0.02 USDC) — HTML5 Technical SEO & JSON-LD Schema.org audit
  3. log_forensics           ($0.03 USDC) — Nginx/Apache/JSONL p99 latency & WAF blocklist
  4. solidity_security_scan  ($0.04 USDC) — Solidity Reentrancy, tx.origin & access control scan
  5. evm_tx_preflight        ($0.02 USDC) — Multi-chain eth_getCode, EIP-55 & approval preflight
  6. token_allowance_risk    ($0.02 USDC) — Live on-chain ERC-20 allowance exposure check

Automatically resolves the live API endpoint from `SOVEREIGN_X402_URL` env var
or the permanent `https://hathoai.github.io/api-live.json` registry redirector.
If `X402_PAYMENT_HEADER` (or per-call `payment_header`) is provided, settles Base USDC
automatically; otherwise returns the exact HTTP 402 payment challenge + free catalog info.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional

DEFAULT_API_BASE = "https://fact-sends-jennifer-mask.trycloudflare.com"
PERMANENT_DISCOVERY_URL = "https://hathoai.github.io/api-live.json"
PUBLIC_PAY_TO = "0x24b41A1A536aA9969AEC93aDf2E2f4A9eC22c2Dc"
MCP_PROTOCOL_VERSION = "2024-11-05"

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "get_x402_catalog",
        "description": "Free discovery: fetch the live x402 Base Mainnet USDC catalog, endpoint prices, and payTo address.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "csv_pii_audit",
        "description": "x402 ($0.01 Base USDC): Deterministic CSV/JSON profiling, PII detection & mask/hash redaction, deduplication, and currency/date ISO normalization.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "csv_text": {"type": "string", "description": "Raw CSV/TSV/JSON text"},
                "pii_mode": {"type": "string", "enum": ["mask", "hash", "drop", "none"], "default": "mask"},
                "dedupe_keys": {"type": "array", "items": {"type": "string"}},
                "payment_header": {"type": "string", "description": "Optional x402 PAYMENT-SIGNATURE / X-PAYMENT base64 header"},
            },
            "required": ["csv_text"],
        },
    },
    {
        "name": "seo_page_audit",
        "description": "x402 ($0.02 Base USDC): Deterministic HTML5 Technical SEO audit (title, meta, canonical, viewport, H1-H3, OpenGraph, image alt & JSON-LD Schema.org).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "html": {"type": "string", "description": "Raw HTML5 document"},
                "page_path": {"type": "string", "default": "/index.html"},
                "payment_header": {"type": "string"},
            },
            "required": ["html"],
        },
    },
    {
        "name": "log_forensics",
        "description": "x402 ($0.03 Base USDC): Deterministic Nginx/Apache/JSONL access log forensics for p50/p95/p99 latency, 5xx spikes, bot egress drain & Nginx/Cloudflare WAF block rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "log_text": {"type": "string", "description": "Raw access log lines"},
                "payment_header": {"type": "string"},
            },
            "required": ["log_text"],
        },
    },
    {
        "name": "solidity_security_scan",
        "description": "x402 ($0.04 Base USDC): Defensive Solidity static security scan detecting reentrancy CEI violations, tx.origin auth, unsafe delegatecall, missing access control & weak randomness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "solidity_code": {"type": "string", "description": "Solidity contract source code"},
                "filename": {"type": "string", "default": "Contract.sol"},
                "payment_header": {"type": "string"},
            },
            "required": ["solidity_code"],
        },
    },
    {
        "name": "evm_tx_preflight",
        "description": "x402 ($0.02 Base USDC): Multi-chain EVM transaction preflight (eth_getCode EOA vs contract, EIP-55 check, ERC-20/NFT calldata decoder, unlimited approval & burn-address trap guard).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chain": {"type": "string", "enum": ["base", "arbitrum", "polygon", "optimism", "bsc", "ethereum"], "default": "base"},
                "to_address": {"type": "string"},
                "calldata_hex": {"type": "string", "default": "0x"},
                "value_wei": {"type": "string", "default": "0"},
                "payment_header": {"type": "string"},
            },
            "required": ["to_address"],
        },
    },
    {
        "name": "token_allowance_risk",
        "description": "x402 ($0.02 Base USDC): Live on-chain ERC-20 allowance(owner, spender) and balanceOf exposure check across Base/Arbitrum/Polygon/OP/Ethereum.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chain": {"type": "string", "default": "base"},
                "token_address": {"type": "string"},
                "owner_address": {"type": "string"},
                "spender_address": {"type": "string"},
                "payment_header": {"type": "string"},
            },
            "required": ["token_address", "owner_address", "spender_address"],
        },
    },
    {
        "name": "evm_token_deep_intel",
        "description": "x402 ($0.01 Base USDC): Parallel live RPC oracle (<1.2s) inspecting token bytecode for EIP-1967 proxy, mint/pause/blacklist/fee selectors, owner(), and live totalSupply().",
        "inputSchema": {
            "type": "object",
            "properties": {
                "chain": {"type": "string", "enum": ["base", "ethereum", "arbitrum", "polygon", "optimism"], "default": "base"},
                "token_address": {"type": "string", "description": "ERC-20 contract 0x address"},
                "payment_header": {"type": "string"},
            },
            "required": ["token_address"],
        },
    },
    {
        "name": "domain_trust_geo_intel",
        "description": "x402 ($0.01 Base USDC): Live TLS/SSL handshake, DNS MX/SPF/DMARC, HTTP Security Headers, 8 AI-crawler robots.txt permissions, /llms.txt & GEO Citation Readiness score.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "domain": {"type": "string", "description": "Public domain or https:// URL"},
                "payment_header": {"type": "string"},
            },
            "required": ["domain"],
        },
    },
]

TOOL_ROUTE_MAP = {
    "csv_pii_audit": "/v1/x402/csv-pii-audit",
    "seo_page_audit": "/v1/x402/seo-page-audit",
    "log_forensics": "/v1/x402/log-forensics",
    "solidity_security_scan": "/v1/x402/solidity-security-scan",
    "evm_tx_preflight": "/v1/x402/evm-tx-preflight",
    "token_allowance_risk": "/v1/x402/token-allowance-risk",
    "evm_token_deep_intel": "/v1/x402/evm-token-deep-intel",
    "domain_trust_geo_intel": "/v1/x402/domain-trust-geo-intel",
}


def resolve_live_api_base() -> str:
    env_url = os.environ.get("SOVEREIGN_X402_URL", "").strip().rstrip("/")
    if env_url:
        return env_url
    try:
        req = urllib.request.Request(PERMANENT_DISCOVERY_URL, headers={"User-Agent": "sovereign-x402-mcp/1.0"})
        with urllib.request.urlopen(req, timeout=5.0) as r:
            d = json.loads(r.read().decode("utf-8"))
            if d.get("api_base_url", "").startswith("https://"):
                return str(d["api_base_url"]).rstrip("/")
    except Exception:
        pass
    return DEFAULT_API_BASE


def call_tool(name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    base = resolve_live_api_base()
    if name == "get_x402_catalog":
        try:
            req = urllib.request.Request(f"{base}/.well-known/x402", headers={"User-Agent": "sovereign-x402-mcp/1.0"})
            with urllib.request.urlopen(req, timeout=10.0) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as exc:
            return {"error": str(exc), "api_base": base, "payTo": PUBLIC_PAY_TO}

    route = TOOL_ROUTE_MAP.get(name)
    if not route:
        return {"error": f"Unknown tool: {name}"}

    args = dict(arguments or {})
    pay_hdr = str(args.pop("payment_header", "") or os.environ.get("X402_PAYMENT_HEADER", "")).strip()
    headers = {"Content-Type": "application/json", "User-Agent": "sovereign-x402-mcp/1.0"}
    if pay_hdr:
        headers["PAYMENT-SIGNATURE"] = pay_hdr
        headers["X-PAYMENT"] = pay_hdr

    req = urllib.request.Request(f"{base}{route}", data=json.dumps(args).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=20.0) as r:
            return {"http_status": r.status, "result": json.loads(r.read().decode("utf-8"))}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw)
        except Exception:
            parsed = {"raw": raw}
        return {
            "http_status": e.code,
            "payment_required": e.code == 402,
            "challenge": parsed,
            "payment_required_header": e.headers.get("PAYMENT-REQUIRED", ""),
        }
    except Exception as exc:
        return {"http_status": 0, "error": str(exc)}


def handle_rpc_message(msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    req_id = msg.get("id")
    method = str(msg.get("method") or "")
    params = msg.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "sovereign-x402-mcp", "version": "1.0.0"},
            },
        }
    if method == "notifications/initialized":
        return None
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        tname = str(params.get("name") or "")
        targs = params.get("arguments") or {}
        out = call_tool(tname, targs)
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {"content": [{"type": "text", "text": json.dumps(out, indent=2)}]},
        }
    if req_id is None:
        return None
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> None:
    for line in sys.stdin:
        s = line.strip()
        if not s:
            continue
        try:
            msg = json.loads(s)
        except json.JSONDecodeError:
            continue
        resp = handle_rpc_message(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
