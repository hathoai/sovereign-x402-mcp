import json
import os
import urllib.error
from io import BytesIO
from unittest.mock import patch

from sovereign_x402_mcp.server import (
    PUBLIC_PAY_TO,
    TOOLS,
    call_tool,
    handle_rpc_message,
)


class _DummyResp:
    def __init__(self, payload: dict, status: int = 200):
        self._data = json.dumps(payload).encode("utf-8")
        self.status = status

    def read(self) -> bytes:
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_initialize_handshake():
    resp = handle_rpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert resp is not None
    assert resp["id"] == 1
    assert resp["result"]["serverInfo"]["name"] == "sovereign-x402-mcp"
    assert "tools" in resp["result"]["capabilities"]


def test_tools_list_contains_all_nine_tools():
    resp = handle_rpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tools = resp["result"]["tools"]
    names = [t["name"] for t in tools]
    assert len(tools) == len(TOOLS) == 9
    for expected in [
        "get_x402_catalog",
        "csv_pii_audit",
        "seo_page_audit",
        "log_forensics",
        "solidity_security_scan",
        "evm_tx_preflight",
        "token_allowance_risk",
        "evm_token_deep_intel",
        "domain_trust_geo_intel",
    ]:
        assert expected in names


def test_notification_returns_none():
    assert handle_rpc_message({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_unknown_method_returns_rpc_error():
    resp = handle_rpc_message({"jsonrpc": "2.0", "id": 99, "method": "nonexistent/method"})
    assert resp["error"]["code"] == -32601


def test_get_x402_catalog_mocked():
    fake_catalog = {"x402Version": 2, "payTo": PUBLIC_PAY_TO, "endpoints": 6}
    with patch.dict(os.environ, {"SOVEREIGN_X402_URL": "https://example.test"}):
        with patch("urllib.request.urlopen", return_value=_DummyResp(fake_catalog)):
            out = call_tool("get_x402_catalog", {})
            assert out["payTo"] == PUBLIC_PAY_TO
            assert out["endpoints"] == 6


def test_paid_tool_returns_structured_402_challenge():
    challenge_body = json.dumps({"x402Version": 2, "error": "Payment required"}).encode("utf-8")
    err = urllib.error.HTTPError(
        url="https://example.test/v1/x402/solidity-security-scan",
        code=402,
        msg="Payment Required",
        hdrs={"PAYMENT-REQUIRED": "base64-challenge-token"},
        fp=BytesIO(challenge_body),
    )
    with patch.dict(os.environ, {"SOVEREIGN_X402_URL": "https://example.test"}):
        with patch("urllib.request.urlopen", side_effect=err):
            resp = handle_rpc_message(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {
                        "name": "solidity_security_scan",
                        "arguments": {"solidity_code": "pragma solidity ^0.8.0; contract A {}"},
                    },
                }
            )
            payload = json.loads(resp["result"]["content"][0]["text"])
            assert payload["http_status"] == 402
            assert payload["payment_required"] is True
            assert payload["payment_required_header"] == "base64-challenge-token"
