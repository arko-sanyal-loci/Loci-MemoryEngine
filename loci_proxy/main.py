"""
loci_proxy/main.py
==================
Glassbox-bridge entry point for the LOCI VPS stack.

Extends proxy.py (OpenAI-compatible GPU router) with:
  - /health  → {"status":"healthy","node_id":"..."}
  - /mcp/    → JSON-RPC 2.0 forwarding to loci_engine.mcp_server
  - LOCI_SECRET_KEY  auth (aliases LOCI_API_KEY for backwards compat)

The existing GPU-routing endpoints (/v1/chat/completions, /v1/models,
/v1/embeddings, /v1/completions) are preserved unchanged from proxy.py.
"""

from __future__ import annotations

import os
import json
import socket
import logging
import asyncio
import subprocess
import sys
from typing import Optional

import httpx
from fastapi import FastAPI, Request, HTTPException, Header
from fastapi.responses import JSONResponse

# ── Import base app from proxy.py ────────────────────────────────────────────
from loci_proxy.proxy import app, _check_auth as _proxy_check_auth, API_KEY as _PROXY_API_KEY

log = logging.getLogger("loci-proxy.main")

# ── Auth: LOCI_SECRET_KEY takes precedence; fall back to LOCI_API_KEY ────────
SECRET_KEY = (
    os.environ.get("LOCI_SECRET_KEY", "").strip()
    or os.environ.get("LOCI_API_KEY", "").strip()
)
NODE_ID = os.environ.get("LOCI_NODE_ID", socket.gethostname())


def _check_secret(authorization: Optional[str]) -> None:
    """Validate Authorization: Bearer <LOCI_SECRET_KEY>."""
    if not SECRET_KEY:
        return  # open — trusted LAN / VPS-internal only
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Authorization header")
    token = authorization[len("Bearer "):]
    if token != SECRET_KEY:
        raise HTTPException(status_code=403, detail="Invalid secret key")


# ── /health — override proxy.py's /health ────────────────────────────────────
# The imported base app already registered /health. FastAPI resolves routes in
# registration order, and module reloads would otherwise keep returning the
# stale base handler (including its previous NODE_ID). Remove only the GET
# health routes before registering this wrapper's authoritative contract.
app.router.routes[:] = [
    route for route in app.router.routes
    if not (getattr(route, "path", None) == "/health"
            and "GET" in (getattr(route, "methods", None) or set()))
]

@app.get("/health", include_in_schema=True)
async def health():
    """
    Returns {"status":"healthy","node_id":"<hostname>"}.
    Required by Dockerfile HEALTHCHECK and docker-compose service checks.
    """
    return JSONResponse({"status": "healthy", "node_id": NODE_ID})


# ── /mcp/ — JSON-RPC 2.0 forwarding to loci_engine.mcp_server ───────────────
#
# The MCP server speaks stdio (JSON-RPC 2.0, spec 2024-11-05).
# We bridge HTTP POST bodies → stdin, capture stdout → HTTP response.
# A production deployment should run mcp_server as a persistent sidecar;
# this implementation spawns per-request (suitable for low-volume VPS use).
#
# 9 supported MCP tools:
#   memory_read, memory_write, memory_query, memory_delete,
#   glassbox_append, glassbox_query, card_route, heat_get, node_ping

_MCP_LAUNCH = [sys.executable, "-m", "loci_engine.mcp_server", "--stdio"]


async def _run_mcp_rpc(payload: bytes, timeout: float = 30.0) -> dict:
    """Spawn mcp_server --stdio, send one JSON-RPC request, return parsed response."""
    try:
        proc = await asyncio.create_subprocess_exec(
            *_MCP_LAUNCH,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        # Append newline — mcp_server reads line-delimited JSON
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(input=payload + b"\n"),
            timeout=timeout,
        )
    except asyncio.TimeoutError:
        try:
            proc.kill()
        except Exception:
            pass
        raise HTTPException(status_code=504, detail="MCP server timeout")
    except Exception as exc:
        log.error("MCP spawn error: %s", exc)
        raise HTTPException(status_code=500, detail=f"MCP spawn error: {exc}")

    if proc.returncode not in (0, None) and not stdout:
        err = stderr.decode(errors="replace")[:200]
        log.error("MCP server exited %d: %s", proc.returncode, err)
        raise HTTPException(status_code=500, detail=f"MCP server error: {err}")

    raw = stdout.strip()
    if not raw:
        raise HTTPException(status_code=500, detail="MCP server returned empty response")

    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        log.error("MCP bad JSON: %r", raw[:200])
        raise HTTPException(status_code=500, detail=f"MCP malformed response: {exc}")


@app.post("/mcp/")
@app.post("/mcp")
async def mcp_jsonrpc(request: Request, authorization: Optional[str] = Header(None)):
    """
    JSON-RPC 2.0 proxy to loci_engine.mcp_server.
    Accepts any valid JSON-RPC request body and forwards to MCP stdio.
    """
    _check_secret(authorization)

    body_bytes = await request.body()
    if not body_bytes:
        raise HTTPException(status_code=400, detail="Empty request body")

    # Validate JSON-RPC envelope
    try:
        rpc = json.loads(body_bytes)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON")

    if not isinstance(rpc, dict) or "method" not in rpc:
        raise HTTPException(status_code=400, detail="Missing JSON-RPC 'method' field")

    method = rpc.get("method", "")
    log.info("mcp  method=%s  id=%s", method, rpc.get("id"))

    # Special case: health ping — no subprocess needed
    if method == "ping":
        return JSONResponse({
            "jsonrpc": "2.0",
            "id": rpc.get("id"),
            "result": "healthy",
        })

    result = await _run_mcp_rpc(body_bytes)
    return JSONResponse(result)
