"""
tests/proxy/test_main.py
========================
Tests for loci_proxy/main.py

Covers:
  1. /health  — {"status":"healthy","node_id":"..."}
  2. /mcp/    — 400 on empty/bad body, 400 on missing method
  3. /mcp/    — 200 for ping (no subprocess)
  4. Auth     — 401/403 when LOCI_SECRET_KEY set, wrong token
  5. Auth     — 200 when secret key matches
  6. LOCI_SECRET_KEY env var is honoured (alias for LOCI_API_KEY)

The HTTP-layer tests require fastapi + httpx (loci_proxy/requirements.txt).
When those packages are absent (CI without proxy deps) only the pure-logic
tests run; the HTTP tests are auto-skipped.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import os
import socket
from unittest.mock import patch

import pytest


# ── Skip marker ───────────────────────────────────────────────────────────────

fastapi = pytest.importorskip("fastapi", reason="fastapi not installed (run: pip install fastapi httpx)")
# If we reach here, fastapi is available; import the rest
from fastapi.testclient import TestClient  # noqa: E402


# ── Helpers ──────────────────────────────────────────────────────────────────

def _client(secret_key: str | None = None, node_id: str = "test-node") -> TestClient:
    """
    Reload loci_proxy.main so env-var constants (SECRET_KEY, NODE_ID) are
    picked up fresh for each parametrised test.
    """
    env_patch: dict[str, str] = {"LOCI_NODE_ID": node_id}
    if secret_key is not None:
        env_patch["LOCI_SECRET_KEY"] = secret_key

    with patch.dict(os.environ, env_patch, clear=False):
        # remove key if caller wants "unset"
        if secret_key is None:
            os.environ.pop("LOCI_SECRET_KEY", None)
            os.environ.pop("LOCI_API_KEY", None)

        import loci_proxy.main as m
        importlib.reload(m)
        return TestClient(m.app)


def _ping(id_: int = 1) -> bytes:
    return json.dumps({"jsonrpc": "2.0", "id": id_, "method": "ping"}).encode()


# ── /health ───────────────────────────────────────────────────────────────────

class TestHealthEndpoint:
    def test_status_is_healthy(self):
        c = _client(node_id="garena")
        r = c.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "healthy"

    def test_contains_node_id(self):
        c = _client(node_id="garena")
        assert c.get("/health").json()["node_id"] == "garena"

    def test_node_id_defaults_to_hostname_when_env_unset(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("LOCI_NODE_ID", None)
            import loci_proxy.main as m
            importlib.reload(m)
            r = TestClient(m.app).get("/health")
            assert r.json()["node_id"] == socket.gethostname()


# ── /mcp/ body validation ─────────────────────────────────────────────────────

class TestMcpValidation:
    def setup_method(self):
        self.c = _client(secret_key=None)

    def test_empty_body_400(self):
        r = self.c.post("/mcp/", content=b"")
        assert r.status_code == 400
        assert "Empty" in r.json()["detail"]

    def test_non_json_body_400(self):
        r = self.c.post("/mcp/", content=b"not-json",
                        headers={"Content-Type": "application/json"})
        assert r.status_code == 400
        assert "Invalid JSON" in r.json()["detail"]

    def test_missing_method_field_400(self):
        body = json.dumps({"jsonrpc": "2.0", "id": 1}).encode()
        r = self.c.post("/mcp/", content=body,
                        headers={"Content-Type": "application/json"})
        assert r.status_code == 400
        assert "method" in r.json()["detail"].lower()


# ── /mcp/ ping ────────────────────────────────────────────────────────────────

class TestMcpPing:
    def setup_method(self):
        self.c = _client(secret_key=None)

    def test_ping_returns_healthy(self):
        r = self.c.post("/mcp/", content=_ping(42),
                        headers={"Content-Type": "application/json"})
        assert r.status_code == 200
        data = r.json()
        assert data["result"] == "healthy"
        assert data["id"] == 42

    def test_ping_works_without_auth_key(self):
        r = self.c.post("/mcp/", content=_ping(),
                        headers={"Content-Type": "application/json"})
        assert r.status_code == 200

    def test_mcp_without_trailing_slash(self):
        r = self.c.post("/mcp", content=_ping(),
                        headers={"Content-Type": "application/json"})
        assert r.status_code == 200


# ── Auth ─────────────────────────────────────────────────────────────────────

class TestAuth:
    def test_missing_header_401(self):
        c = _client(secret_key="s3cr3t")
        r = c.post("/mcp/", content=_ping(),
                   headers={"Content-Type": "application/json"})
        assert r.status_code == 401

    def test_wrong_token_403(self):
        c = _client(secret_key="s3cr3t")
        r = c.post("/mcp/", content=_ping(),
                   headers={"Content-Type": "application/json",
                             "Authorization": "Bearer wrong"})
        assert r.status_code == 403

    def test_correct_token_200(self):
        c = _client(secret_key="s3cr3t")
        r = c.post("/mcp/", content=_ping(),
                   headers={"Content-Type": "application/json",
                             "Authorization": "Bearer s3cr3t"})
        assert r.status_code == 200

    def test_no_secret_key_allows_any_caller(self):
        """When LOCI_SECRET_KEY is unset, proxy is open (trusted LAN/VPS)."""
        c = _client(secret_key=None)
        r = c.post("/mcp/", content=_ping(),
                   headers={"Content-Type": "application/json"})
        assert r.status_code == 200

    def test_loci_secret_key_honoured_over_loci_api_key(self):
        """LOCI_SECRET_KEY is what docker-compose injects; it must win."""
        env = {"LOCI_SECRET_KEY": "docker-secret", "LOCI_NODE_ID": "vps"}
        with patch.dict(os.environ, env, clear=False):
            import loci_proxy.main as m
            importlib.reload(m)
            c = TestClient(m.app)

            bad = c.post("/mcp/", content=_ping(),
                         headers={"Authorization": "Bearer wrong",
                                  "Content-Type": "application/json"})
            assert bad.status_code == 403

            ok = c.post("/mcp/", content=_ping(),
                        headers={"Authorization": "Bearer docker-secret",
                                 "Content-Type": "application/json"})
            assert ok.status_code == 200
