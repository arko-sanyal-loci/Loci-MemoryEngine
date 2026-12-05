"""
LOCI GPU Proxy — GUI Edition
=============================
Extends proxy.py with:
  • Google OAuth 2.0 login (dashboard access)
  • Minimal web dashboard (dark theme, tier status, backend health)
  • Session-based auth for the browser; Bearer-token auth for API clients

Usage:
  pip install -r requirements_gui.txt
  cp .env.example .env   # fill in GOOGLE_CLIENT_ID, etc.
  python proxy_server.py

Then visit http://localhost:8081 (or your Cloudflare tunnel URL) in a browser.
API clients continue to use Bearer <LOCI_API_KEY> as before.

Google Cloud Console → OAuth 2.0 → Authorized redirect URI:
  http://localhost:8081/auth/callback           (dev)
  https://YOUR_TUNNEL.trycloudflare.com/auth/callback  (prod)
"""

from __future__ import annotations

import os
import json
import time
import logging
import asyncio
import hmac
import math
import secrets
from pathlib import Path
from typing import AsyncIterator, Optional

import httpx
import yaml
from dotenv import load_dotenv
from fastapi import FastAPI, Request, HTTPException, Header, Depends
from fastapi.responses import (
    StreamingResponse,
    JSONResponse,
    HTMLResponse,
    RedirectResponse,
)
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

# ---------------------------------------------------------------------------
# Bootstrap — load env before authlib so GOOGLE_* vars are present
# ---------------------------------------------------------------------------

load_dotenv(override=False)   # never overwrite a real env var

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

CONFIG_PATH = Path(os.environ.get("LOCI_PROXY_CONFIG", Path(__file__).parent / "proxy_config.yaml"))

def _load_cfg() -> dict:
    if CONFIG_PATH.exists():
        with CONFIG_PATH.open() as f:
            return yaml.safe_load(f) or {}
    return {}

cfg = _load_cfg()

OLLAMA_URL   = cfg.get("ollama_url",   os.environ.get("OLLAMA_URL",  "http://localhost:11434"))
IPEX_URL     = cfg.get("ipex_url",     os.environ.get("IPEX_URL",    "http://localhost:8001"))
API_KEY      = (os.environ.get("LOCI_API_KEY") or cfg.get("api_key", "")).strip()
MODEL_ROUTES: dict[str, str] = cfg.get("model_routes", {})

GOOGLE_CLIENT_ID     = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
SESSION_SECRET       = os.environ.get("SESSION_SECRET", secrets.token_hex(32))
HTTPS_ONLY           = os.environ.get("HTTPS_ONLY", "false").lower() == "true"
# Comma-separated list of allowed email addresses. Empty = allow all Google accounts.
_ALLOWED_RAW = os.environ.get("ALLOWED_EMAILS", "")
ALLOWED_EMAILS: set[str] = {e.strip() for e in _ALLOWED_RAW.split(",") if e.strip()}
GUI_PORT = int(os.environ.get("LOCI_GUI_PORT", 8081))

TIMEOUTS = {
    "ollama": httpx.Timeout(10.0, read=300.0),
    "ipex":   httpx.Timeout(10.0, read=600.0),
}

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("loci-gui")

# ---------------------------------------------------------------------------
# OAuth — only imported when credentials are configured
# ---------------------------------------------------------------------------

_oauth_enabled = bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)
oauth = None

if _oauth_enabled:
    try:
        from authlib.integrations.starlette_client import OAuth, OAuthError
        oauth = OAuth()
        oauth.register(
            name="google",
            client_id=GOOGLE_CLIENT_ID,
            client_secret=GOOGLE_CLIENT_SECRET,
            server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
            client_kwargs={"scope": "openid email profile"},
        )
        log.info("Google OAuth: enabled  (allowed=%s)",
                 ", ".join(sorted(ALLOWED_EMAILS)) if ALLOWED_EMAILS else "all accounts")
    except ImportError:
        log.warning("authlib not installed — OAuth disabled. pip install authlib")
        _oauth_enabled = False
else:
    log.warning("Google OAuth: disabled (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET not set)")

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(title="LOCI Proxy GUI", version="1.0.0", docs_url=None, redoc_url=None)
app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET,
    https_only=HTTPS_ONLY,
    max_age=86400 * 7,   # 1 week
)

STATIC_DIR = Path(__file__).parent / "static"
if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

def _bearer_ok(authorization: Optional[str]) -> bool:
    """Return True when the Bearer token matches the configured API key."""
    if not API_KEY or API_KEY == "CHANGE_ME_BEFORE_RUNNING":
        return False
    if not authorization or not authorization.startswith("Bearer "):
        return False
    token = authorization[len("Bearer "):]
    return hmac.compare_digest(token.encode(), API_KEY.encode())


def _session_user(request: Request) -> Optional[dict]:
    return request.session.get("user")


def _require_bearer(authorization: Optional[str]) -> None:
    """Raise 401/403 if Bearer token is invalid."""
    if not API_KEY or API_KEY == "CHANGE_ME_BEFORE_RUNNING":
        raise HTTPException(status_code=503, detail="Inference auth not configured (set LOCI_API_KEY)")
    if not _bearer_ok(authorization):
        raise HTTPException(status_code=401, detail="Invalid or missing Bearer token")


def _require_any_auth(request: Request, authorization: Optional[str]) -> dict | bool:
    """Allow session user OR valid Bearer token; raise if neither."""
    user = _session_user(request)
    if user:
        return user
    if _bearer_ok(authorization):
        return True
    if not API_KEY or API_KEY == "CHANGE_ME_BEFORE_RUNNING":
        raise HTTPException(status_code=503, detail="Auth not configured")
    raise HTTPException(status_code=401, detail="Authentication required")


# ---------------------------------------------------------------------------
# Backend selection
# ---------------------------------------------------------------------------

def _backend_for(model: str) -> tuple[str, str]:
    name = MODEL_ROUTES.get(model, "ollama")
    url  = IPEX_URL if name == "ipex" else OLLAMA_URL
    return name, url

# ---------------------------------------------------------------------------
# OAuth routes
# ---------------------------------------------------------------------------

@app.get("/login")
async def login(request: Request):
    if not _oauth_enabled or oauth is None:
        return HTMLResponse(
            "<h2>Google OAuth not configured.</h2>"
            "<p>Set <code>GOOGLE_CLIENT_ID</code> and <code>GOOGLE_CLIENT_SECRET</code> in your .env file.</p>",
            status_code=503,
        )
    redirect_uri = str(request.url_for("auth_callback"))
    return await oauth.google.authorize_redirect(request, redirect_uri)


@app.get("/auth/callback", name="auth_callback")
async def auth_callback(request: Request):
    if not _oauth_enabled or oauth is None:
        return RedirectResponse("/")

    from authlib.integrations.starlette_client import OAuthError
    try:
        token = await oauth.google.authorize_access_token(request)
    except OAuthError as exc:
        log.warning("OAuth error: %s", exc)
        return HTMLResponse(f"<h2>OAuth error</h2><pre>{exc}</pre>", status_code=400)

    user_info = token.get("userinfo") or {}
    email = user_info.get("email", "")

    if ALLOWED_EMAILS and email not in ALLOWED_EMAILS:
        log.warning("Access denied for %s", email)
        return HTMLResponse(
            f"<h2>Access denied</h2><p><b>{email}</b> is not on the allowed list.</p>"
            "<p>Ask the LOCI admin to add your email to <code>ALLOWED_EMAILS</code>.</p>",
            status_code=403,
        )

    request.session["user"] = {
        "email":   email,
        "name":    user_info.get("name", ""),
        "picture": user_info.get("picture", ""),
    }
    log.info("Login: %s (%s)", user_info.get("name", "?"), email)
    return RedirectResponse("/")


@app.get("/logout")
async def logout(request: Request):
    name = (request.session.get("user") or {}).get("name", "?")
    request.session.clear()
    log.info("Logout: %s", name)
    return RedirectResponse("/login")


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    user = _session_user(request)
    if not user:
        # If OAuth is configured, redirect to login; otherwise show no-auth notice
        if _oauth_enabled:
            return RedirectResponse("/login")
        # OAuth not configured — show dashboard in read-only mode
        user = {"email": "local", "name": "Local Session", "picture": ""}

    index = STATIC_DIR / "index.html"
    if index.exists():
        return HTMLResponse(index.read_text(encoding="utf-8"))

    # Fallback minimal page if static dir is missing
    return HTMLResponse(f"""<!doctype html>
<html><head><title>LOCI Proxy</title>
<style>body{{background:#0d1117;color:#e6edf3;font-family:system-ui;padding:2rem}}</style>
</head><body>
<h1>LOCI Proxy GUI</h1>
<p>Logged in as <b>{user['name']}</b> ({user['email']})</p>
<p>Static dashboard not found. Place <code>loci_proxy/static/index.html</code> and restart.</p>
<p><a href="/logout" style="color:#58a6ff">Logout</a></p>
</body></html>""")


# ---------------------------------------------------------------------------
# Status API (dashboard polling)
# ---------------------------------------------------------------------------

TIER_INFO = {
    "small": {
        "grades": "1–4",
        "model": "qwen2.5-coder:14b-q4_k_m",
        "vram_gb": 9.0,
        "vram_total_gb": 16.0,
        "tok_s": "45–55",
        "backend": "ollama",
        "device": "RTX 5060 Ti",
    },
    "medium": {
        "grades": "5–7",
        "model": "codestral:22b-q4_k_m",
        "vram_gb": 12.4,
        "vram_total_gb": 16.0,
        "tok_s": "22–28",
        "backend": "ollama",
        "device": "RTX 5060 Ti",
    },
    "large": {
        "grades": "8–10",
        "model": "qwen2.5-coder:32b-q4_k_m",
        "vram_gb": 20.0,
        "vram_total_gb": 32.0,
        "tok_s": "18–22",
        "backend": "ipex",
        "device": "Intel Arc B70",
    },
}


@app.get("/api/status")
async def api_status(request: Request, authorization: Optional[str] = Header(None)):
    _require_any_auth(request, authorization)
    user = _session_user(request)

    ollama_ok = False
    ipex_ok   = False
    ollama_models: list[str] = []
    ipex_models:   list[str] = []

    async with httpx.AsyncClient(timeout=3.0) as client:
        try:
            r = await client.get(f"{OLLAMA_URL}/api/tags")
            if r.status_code < 400:
                ollama_ok = True
                ollama_models = [m["name"] for m in r.json().get("models", [])]
        except Exception:
            pass
        try:
            r = await client.get(f"{IPEX_URL}/v1/models")
            if r.status_code < 400:
                ipex_ok = True
                ipex_models = [m["id"] for m in r.json().get("data", [])]
        except Exception:
            pass

    return {
        "user": user,
        "oauth_enabled": _oauth_enabled,
        "backends": {
            "ollama": {"url": OLLAMA_URL, "healthy": ollama_ok, "models": ollama_models},
            "ipex":   {"url": IPEX_URL,   "healthy": ipex_ok,   "models": ipex_models},
        },
        "tiers": TIER_INFO,
        "model_routes": MODEL_ROUTES,
        "timestamp": time.time(),
    }


# ---------------------------------------------------------------------------
# Public health check (no auth — for uptime monitors / Cloudflare)
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    status: dict = {}
    async with httpx.AsyncClient(timeout=3.0) as client:
        for name, url, path in [
            ("ollama", OLLAMA_URL, "/api/tags"),
            ("ipex",   IPEX_URL,   "/v1/models"),
        ]:
            try:
                r = await client.get(url + path)
                status[name] = "ok" if r.status_code < 400 else f"http {r.status_code}"
            except Exception as e:
                status[name] = f"unreachable"
    all_ok = all(v == "ok" for v in status.values())
    return JSONResponse({"status": "ok" if all_ok else "degraded", "backends": status},
                        status_code=200 if all_ok else 503)


# ---------------------------------------------------------------------------
# Inference endpoints — Bearer token OR session auth
# ---------------------------------------------------------------------------

@app.get("/v1/models")
async def list_models(request: Request, authorization: Optional[str] = Header(None)):
    _require_any_auth(request, authorization)
    models = []
    async with httpx.AsyncClient(timeout=5.0) as client:
        try:
            r = await client.get(f"{OLLAMA_URL}/api/tags")
            for m in r.json().get("models", []):
                models.append({"id": m["name"], "object": "model", "owned_by": "ollama", "backend": "ollama"})
        except Exception:
            pass
        try:
            r = await client.get(f"{IPEX_URL}/v1/models")
            for m in r.json().get("data", []):
                models.append({"id": m["id"], "object": "model", "owned_by": "ipex-llm", "backend": "ipex"})
        except Exception:
            pass
    return {"object": "list", "data": models}


@app.post("/v1/chat/completions")
async def chat_completions(request: Request, authorization: Optional[str] = Header(None)):
    _require_any_auth(request, authorization)
    body    = await request.json()
    model   = body.get("model", "qwen2.5-coder:14b")
    stream  = body.get("stream", False)
    backend, base_url = _backend_for(model)
    t0 = time.monotonic()
    log.info("chat  model=%-30s  backend=%s  stream=%s", model, backend, stream)

    if backend == "ollama":
        ollama_body = {
            "model": model, "messages": body.get("messages", []),
            "stream": stream, "options": {},
        }
        if "temperature" in body: ollama_body["options"]["temperature"] = body["temperature"]
        if "max_tokens"  in body: ollama_body["options"]["num_predict"] = body["max_tokens"]

        if stream:
            async def _stream():
                async with httpx.AsyncClient(timeout=TIMEOUTS["ollama"]) as c:
                    async with c.stream("POST", f"{OLLAMA_URL}/api/chat", json=ollama_body) as r:
                        r.raise_for_status()
                        async for line in r.aiter_lines():
                            if not line:
                                continue
                            try:
                                chunk = json.loads(line)
                                content = chunk.get("message", {}).get("content", "")
                                done = chunk.get("done", False)
                                sse = {
                                    "id": f"chatcmpl-loci-{int(t0*1000)}",
                                    "object": "chat.completion.chunk",
                                    "choices": [{"index": 0,
                                                 "delta": {"role": "assistant", "content": content},
                                                 "finish_reason": "stop" if done else None}],
                                }
                                yield f"data: {json.dumps(sse)}\n\n"
                                if done:
                                    yield "data: [DONE]\n\n"
                            except json.JSONDecodeError:
                                pass
            return StreamingResponse(_stream(), media_type="text/event-stream")

        async with httpx.AsyncClient(timeout=TIMEOUTS["ollama"]) as c:
            r = await c.post(f"{OLLAMA_URL}/api/chat", json=ollama_body)
            r.raise_for_status()
            data = r.json()
        content = data.get("message", {}).get("content", "")
        log.info("done  model=%-30s  %.1fs", model, time.monotonic() - t0)
        return JSONResponse({"id": f"chatcmpl-loci-{int(t0*1000)}", "object": "chat.completion",
                             "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                                         "finish_reason": "stop"}], "model": model})
    else:
        # IPEX-LLM — pass through
        if stream:
            async def _ipex_stream():
                async with httpx.AsyncClient(timeout=TIMEOUTS["ipex"]) as c:
                    async with c.stream("POST", f"{base_url}/v1/chat/completions", json=body) as r:
                        r.raise_for_status()
                        async for chunk in r.aiter_bytes():
                            yield chunk
            return StreamingResponse(_ipex_stream(), media_type="text/event-stream")
        async with httpx.AsyncClient(timeout=TIMEOUTS["ipex"]) as c:
            r = await c.post(f"{base_url}/v1/chat/completions", json=body)
            r.raise_for_status()
        return JSONResponse(r.json())


@app.post("/v1/completions")
async def completions(request: Request, authorization: Optional[str] = Header(None)):
    _require_any_auth(request, authorization)
    body = await request.json()
    model = body.get("model", "qwen2.5-coder:14b")
    backend, base_url = _backend_for(model)
    if backend == "ipex":
        async with httpx.AsyncClient(timeout=TIMEOUTS["ipex"]) as c:
            r = await c.post(f"{base_url}/v1/completions", json=body)
            r.raise_for_status()
        return JSONResponse(r.json())
    ollama_body = {"model": model, "prompt": body.get("prompt", ""), "stream": False, "options": {}}
    if "temperature" in body: ollama_body["options"]["temperature"] = body["temperature"]
    if "max_tokens"  in body: ollama_body["options"]["num_predict"] = body["max_tokens"]
    async with httpx.AsyncClient(timeout=TIMEOUTS["ollama"]) as c:
        r = await c.post(f"{OLLAMA_URL}/api/generate", json=ollama_body)
        r.raise_for_status()
        data = r.json()
    return JSONResponse({"id": f"cmpl-loci-{int(time.monotonic()*1000)}", "object": "text_completion",
                         "choices": [{"text": data.get("response", ""), "index": 0, "finish_reason": "stop"}],
                         "model": model})


@app.post("/v1/embeddings")
async def embeddings(request: Request, authorization: Optional[str] = Header(None)):
    _require_any_auth(request, authorization)
    body  = await request.json()
    model = body.get("model", "nomic-embed-text:v1.5")
    inp   = body.get("input")
    texts = [inp] if isinstance(inp, str) else inp
    if not texts or not isinstance(texts, list):
        raise HTTPException(status_code=422, detail="Expected input texts")
    async with httpx.AsyncClient(timeout=TIMEOUTS["ollama"]) as c:
        r = await c.post(f"{OLLAMA_URL}/api/embed", json={"model": model, "input": texts})
        r.raise_for_status()
        data = r.json()
    vectors = data.get("embeddings", [])
    return JSONResponse({
        "object": "list",
        "data": [{"object": "embedding", "index": i, "embedding": v} for i, v in enumerate(vectors)],
        "model": model,
    })


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn

    log.info("╔══════════════════════════════════════════╗")
    log.info("║   LOCI Proxy GUI  — Billo Tech           ║")
    log.info("╚══════════════════════════════════════════╝")
    log.info("Dashboard:  http://localhost:%d", GUI_PORT)
    log.info("Ollama:     %s", OLLAMA_URL)
    log.info("IPEX-LLM:   %s", IPEX_URL)
    log.info("Auth key:   %s", "configured" if API_KEY and API_KEY != "CHANGE_ME_BEFORE_RUNNING" else "⚠ NOT SET")
    log.info("OAuth:      %s", "enabled" if _oauth_enabled else "disabled")
    if ALLOWED_EMAILS:
        log.info("Allowed:    %s", ", ".join(sorted(ALLOWED_EMAILS)))

    uvicorn.run(app, host="0.0.0.0", port=GUI_PORT, log_level="warning")
