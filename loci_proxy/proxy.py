"""
LOCI Local GPU Proxy
====================
Single OpenAI-compatible endpoint that routes inference to the right local backend:

  RTX 5060 Ti (CUDA)  → Ollama   :11434  — small/medium grade  (14B models)
  Arc Pro B70  (XPU)  → IPEX-LLM :8001   — large/max   grade  (32B models)

External access via Cloudflare Tunnel (cloudflared) — no port forwarding required.

Usage:
  pip install fastapi uvicorn httpx pyyaml python-dotenv
  python proxy.py

Then run:
  cloudflared tunnel --url http://localhost:8080

Your phone and agents use the resulting https://xxxx.trycloudflare.com URL.
"""

from __future__ import annotations

import os
import json
import time
import socket
import logging
import asyncio
import hmac
import math
from typing import AsyncIterator, Optional

import httpx
import yaml
from fastapi import FastAPI, Request, HTTPException, Header
from fastapi.responses import StreamingResponse, JSONResponse
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

load_dotenv()

CONFIG_PATH = os.environ.get("LOCI_PROXY_CONFIG", "proxy_config.yaml")

def load_config() -> dict:
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH) as f:
            return yaml.safe_load(f)
    return {}

cfg = load_config()

# Backend URLs
OLLAMA_URL   = cfg.get("ollama_url",   os.environ.get("OLLAMA_URL",   "http://localhost:11434"))
IPEX_URL     = cfg.get("ipex_url",     os.environ.get("IPEX_URL",     "http://localhost:8001"))

# API key — agents must send:  Authorization: Bearer <LOCI_API_KEY>
API_KEY      = os.environ.get("LOCI_API_KEY", cfg.get("api_key", ""))
if not isinstance(API_KEY, str):
    raise ValueError("LOCI API key must be a string")
API_KEY = API_KEY.strip()
NODE_ID = os.environ.get("LOCI_NODE_ID", socket.gethostname())

# Model routing: model name → backend ("ollama" or "ipex")
# Any model not listed falls back to "ollama"
MODEL_ROUTES: dict[str, str] = cfg.get("model_routes", {
    # 14B models → 5060 Ti via Ollama
    "qwen2.5-coder:14b":          "ollama",
    "qwen2.5-coder:14b-q4_k_m":   "ollama",
    "nomic-embed-text":            "ollama",
    # 32B models → Arc Pro B70 via IPEX-LLM
    "qwen2.5-coder:32b":          "ipex",
    "qwen2.5-coder:32b-q4_k_m":   "ipex",
})

# Timeout per backend (seconds) — 32B jobs can be slow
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
log = logging.getLogger("loci-proxy")

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(title="LOCI GPU Proxy", version="0.1.0")

# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

def _check_auth(authorization: Optional[str]) -> None:
    if not API_KEY:
        raise HTTPException(status_code=503, detail="Inference authentication is not configured")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Authorization header")
    token = authorization[len("Bearer "):]
    if not hmac.compare_digest(token.encode("utf-8"), API_KEY.encode("utf-8")):
        raise HTTPException(status_code=403, detail="Invalid API key")

# ---------------------------------------------------------------------------
# Backend selection
# ---------------------------------------------------------------------------

def _backend_for(model: str) -> tuple[str, str]:
    """Return (backend_name, base_url) for the requested model."""
    name = MODEL_ROUTES.get(model, "ollama")
    url  = IPEX_URL if name == "ipex" else OLLAMA_URL
    return name, url

# ---------------------------------------------------------------------------
# Streaming helper
# ---------------------------------------------------------------------------

async def _stream_response(client: httpx.AsyncClient, req: httpx.Request) -> AsyncIterator[bytes]:
    async with client.stream("POST", req.url, content=req.content, headers=req.headers) as r:
        r.raise_for_status()
        async for chunk in r.aiter_bytes():
            yield chunk

# ---------------------------------------------------------------------------
# /v1/models  — list available models from both backends
# ---------------------------------------------------------------------------

@app.get("/v1/models")
async def list_models(authorization: Optional[str] = Header(None)):
    _check_auth(authorization)
    models = []

    async with httpx.AsyncClient(timeout=5.0) as client:
        # Ollama: GET /api/tags
        try:
            r = await client.get(f"{OLLAMA_URL}/api/tags")
            for m in r.json().get("models", []):
                models.append({
                    "id": m["name"],
                    "object": "model",
                    "owned_by": "ollama",
                    "backend": "ollama",
                })
        except Exception as e:
            log.warning("Ollama /api/tags failed: %s", e)

        # IPEX-LLM: GET /v1/models (OpenAI-compatible)
        try:
            r = await client.get(f"{IPEX_URL}/v1/models")
            for m in r.json().get("data", []):
                models.append({
                    "id": m["id"],
                    "object": "model",
                    "owned_by": "ipex-llm",
                    "backend": "ipex",
                })
        except Exception as e:
            log.warning("IPEX-LLM /v1/models failed: %s", e)

    return {"object": "list", "data": models}

# ---------------------------------------------------------------------------
# /v1/chat/completions  — main inference endpoint
# ---------------------------------------------------------------------------

@app.post("/v1/chat/completions")
async def chat_completions(request: Request, authorization: Optional[str] = Header(None)):
    _check_auth(authorization)
    body = await request.json()
    model   = body.get("model", "qwen2.5-coder:14b")
    stream  = body.get("stream", False)
    backend, base_url = _backend_for(model)

    log.info("chat  model=%-30s  backend=%s  stream=%s", model, backend, stream)
    t0 = time.monotonic()

    if backend == "ollama":
        # Convert OpenAI chat format → Ollama /api/chat
        ollama_body = {
            "model":   model,
            "messages": body.get("messages", []),
            "stream":  stream,
            "options": {},
        }
        if "temperature" in body: ollama_body["options"]["temperature"] = body["temperature"]
        if "max_tokens"  in body: ollama_body["options"]["num_predict"] = body["max_tokens"]

        if stream:
            async def _ollama_stream():
                async with httpx.AsyncClient(timeout=TIMEOUTS["ollama"]) as client:
                    async with client.stream("POST", f"{OLLAMA_URL}/api/chat",
                                             json=ollama_body) as r:
                        r.raise_for_status()
                        async for line in r.aiter_lines():
                            if not line:
                                continue
                            try:
                                chunk = json.loads(line)
                                content = chunk.get("message", {}).get("content", "")
                                done    = chunk.get("done", False)
                                sse = {
                                    "id": f"chatcmpl-loci-{int(t0*1000)}",
                                    "object": "chat.completion.chunk",
                                    "choices": [{
                                        "index": 0,
                                        "delta": {"role": "assistant", "content": content},
                                        "finish_reason": "stop" if done else None,
                                    }],
                                }
                                yield f"data: {json.dumps(sse)}\n\n"
                                if done:
                                    yield "data: [DONE]\n\n"
                                    log.info("done  model=%-30s  backend=ollama  %.1fs",
                                             model, time.monotonic() - t0)
                            except json.JSONDecodeError:
                                pass
            return StreamingResponse(_ollama_stream(), media_type="text/event-stream")

        else:
            async with httpx.AsyncClient(timeout=TIMEOUTS["ollama"]) as client:
                r = await client.post(f"{OLLAMA_URL}/api/chat", json=ollama_body)
                r.raise_for_status()
                data = r.json()
            content = data.get("message", {}).get("content", "")
            log.info("done  model=%-30s  backend=ollama  %.1fs", model, time.monotonic() - t0)
            return JSONResponse({
                "id": f"chatcmpl-loci-{int(t0*1000)}",
                "object": "chat.completion",
                "choices": [{
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }],
                "model": model,
            })

    else:
        # IPEX-LLM exposes an OpenAI-compatible /v1/chat/completions — pass through
        if stream:
            async def _ipex_stream():
                async with httpx.AsyncClient(timeout=TIMEOUTS["ipex"]) as client:
                    async with client.stream("POST", f"{base_url}/v1/chat/completions",
                                             json=body) as r:
                        r.raise_for_status()
                        async for chunk in r.aiter_bytes():
                            yield chunk
                log.info("done  model=%-30s  backend=ipex  %.1fs", model, time.monotonic() - t0)
            return StreamingResponse(_ipex_stream(), media_type="text/event-stream")

        else:
            async with httpx.AsyncClient(timeout=TIMEOUTS["ipex"]) as client:
                r = await client.post(f"{base_url}/v1/chat/completions", json=body)
                r.raise_for_status()
            log.info("done  model=%-30s  backend=ipex  %.1fs", model, time.monotonic() - t0)
            return JSONResponse(r.json())

# ---------------------------------------------------------------------------
# /v1/completions  — legacy text completions (Ollama only for now)
# ---------------------------------------------------------------------------

@app.post("/v1/completions")
async def completions(request: Request, authorization: Optional[str] = Header(None)):
    _check_auth(authorization)
    body    = await request.json()
    model   = body.get("model", "qwen2.5-coder:14b")
    stream  = body.get("stream", False)
    backend, base_url = _backend_for(model)

    log.info("cmpl  model=%-30s  backend=%s  stream=%s", model, backend, stream)

    if backend == "ipex":
        # pass through to IPEX-LLM
        async with httpx.AsyncClient(timeout=TIMEOUTS["ipex"]) as client:
            r = await client.post(f"{base_url}/v1/completions", json=body)
            r.raise_for_status()
        return JSONResponse(r.json())

    # Ollama: /api/generate
    ollama_body = {
        "model":  model,
        "prompt": body.get("prompt", ""),
        "stream": False,
        "options": {},
    }
    if "temperature" in body: ollama_body["options"]["temperature"] = body["temperature"]
    if "max_tokens"  in body: ollama_body["options"]["num_predict"] = body["max_tokens"]

    async with httpx.AsyncClient(timeout=TIMEOUTS["ollama"]) as client:
        r = await client.post(f"{OLLAMA_URL}/api/generate", json=ollama_body)
        r.raise_for_status()
        data = r.json()

    return JSONResponse({
        "id": f"cmpl-loci-{int(time.monotonic()*1000)}",
        "object": "text_completion",
        "choices": [{"text": data.get("response", ""), "index": 0, "finish_reason": "stop"}],
        "model": model,
    })

# ---------------------------------------------------------------------------
# /v1/embeddings  — nomic-embed-text via Ollama
# ---------------------------------------------------------------------------

@app.post("/v1/embeddings")
async def embeddings(request: Request, authorization: Optional[str] = Header(None)):
    _check_auth(authorization)
    body  = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(status_code=422, detail="Expected a JSON object")
    model = body.get("model", "nomic-embed-text:v1.5")
    inp = body.get("input")
    texts = [inp] if isinstance(inp, str) else inp
    if (not isinstance(model, str) or not model.strip()
            or not isinstance(texts, list) or not 1 <= len(texts) <= 64
            or any(not isinstance(t, str) or not t.strip() for t in texts)):
        raise HTTPException(status_code=422, detail="Expected 1–64 nonempty text inputs and a model name")
    if sum(len(t.encode("utf-8")) for t in texts) > 65536:
        raise HTTPException(status_code=413, detail="Embedding input exceeds 64 KiB")
    try:
        async with httpx.AsyncClient(timeout=TIMEOUTS["ollama"]) as client:
            r = await client.post(f"{OLLAMA_URL}/api/embed",
                                  json={"model": model, "input": texts, "truncate": False})
            r.raise_for_status()
            data = r.json()
        vectors = data.get("embeddings") if isinstance(data, dict) else None
        if (not isinstance(vectors, list) or len(vectors) != len(texts)
                or any(not isinstance(v, list) or not v for v in vectors)):
            raise ValueError("Incomplete embedding response")
        dim = len(vectors[0])
        if any(len(v) != dim or any(type(x) not in (int, float) or not math.isfinite(x)
                                   for x in v) for v in vectors):
            raise ValueError("Invalid embedding vectors")
    except (httpx.HTTPError, ValueError, TypeError, OverflowError):
        raise HTTPException(status_code=502, detail="Embedding backend returned no complete valid result") from None

    return JSONResponse({
        "object": "list",
        "data": [{"object": "embedding", "index": i, "embedding": v}
                 for i, v in enumerate(vectors)],
        "model": model,
    })

# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------

@app.get("/health")
async def health():
    status = {}
    async with httpx.AsyncClient(timeout=3.0) as client:
        for name, url in [("ollama", OLLAMA_URL), ("ipex", IPEX_URL)]:
            try:
                r = await client.get(url + ("/api/tags" if name == "ollama" else "/v1/models"))
                status[name] = "ok" if r.status_code < 400 else f"http {r.status_code}"
            except Exception as e:
                status[name] = f"unreachable: {e}"
    return {"status": "healthy", "node_id": NODE_ID, "backends": status}

# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("LOCI_PROXY_PORT", 8080))
    log.info("LOCI GPU Proxy starting on port %d", port)
    log.info("  Ollama  → %s", OLLAMA_URL)
    log.info("  IPEX    → %s", IPEX_URL)
    log.info("  Auth    → %s", "enabled" if API_KEY else "DISABLED (set LOCI_API_KEY)")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
