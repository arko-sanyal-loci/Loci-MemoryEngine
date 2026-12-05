# LOCI GPU Proxy — Setup Guide

Read [SAFETY.md](SAFETY.md) before using these examples. An empty key now denies
inference; the direct entry point binds to loopback. Hardware/model/IPEX claims
below are unverified examples, not observations of the existing two-Ollama setup.
No multi-user memory authorization or deployment approval follows from this guide.

One-time setup. After this your phone and all agents hit one HTTPS URL and
your local GPUs do the work — no cloud tokens burned.

---

## Architecture

```
Phone / Agent
     │
     ▼  HTTPS (API key required)
Cloudflare Tunnel  (free, no port forwarding)
     │
     ▼
localhost:8080  ← LOCI Proxy (proxy.py)
     │
     ├──► localhost:11434  Ollama (CUDA)   RTX 5060 Ti  14B models
     └──► localhost:8001   IPEX-LLM (XPU)  Arc Pro B70  32B models
```

---

## Step 1 — Install Python dependencies

```bash
pip install fastapi uvicorn httpx pyyaml python-dotenv
```

---

## Step 2 — Start Ollama (RTX 5060 Ti, CUDA)

Install Ollama from https://ollama.com and pull your models:

```bash
ollama pull qwen2.5-coder:14b
ollama pull nomic-embed-text
```

Ollama auto-detects the RTX 5060 Ti via CUDA. It listens on port 11434 by default.

---

## Step 3 — Start IPEX-LLM server (Arc Pro B70, XPU)

IPEX-LLM gives much better Arc throughput than raw Vulkan.

### Windows (Intel Arc XPU)

```powershell
# Install IPEX-LLM (one-time)
pip install --pre --upgrade ipex-llm[xpu] --extra-index-url https://pytorch-extension.intel.com/release-whl/stable/xpu/us/

# Download your 32B model in GGUF format, e.g.:
# huggingface-cli download Qwen/Qwen2.5-Coder-32B-Instruct-GGUF --include "*.q4_k_m.gguf"

# Start the server on port 8001
python -m ipex_llm.serving.fastapi.openai_api_server \
  --served-model-name "qwen2.5-coder:32b" \
  --model /path/to/Qwen2.5-Coder-32B-Q4_K_M.gguf \
  --device xpu \
  --port 8001
```

### Alternative: Ollama with Vulkan (simpler, slightly lower throughput)

If you prefer one tool for both cards, Ollama has experimental Vulkan support.
Run a second Ollama instance for Arc on a different port:

```bash
# Windows — set env vars before starting second instance
set OLLAMA_HOST=127.0.0.1:8001
set CUDA_VISIBLE_DEVICES=""          # hide NVIDIA from this instance
ollama serve
```

Then set `ipex_url: "http://localhost:8001"` in proxy_config.yaml and change
the backend for 32B models to "ipex" (the proxy doesn't care which server
it is, just which URL answers).

---

## Step 4 — Configure the proxy

Edit `proxy_config.yaml`:

1. Set `api_key` to something strong (e.g. `openssl rand -hex 32` output)
2. Adjust `model_routes` if you use different model names
3. Adjust ports if you changed defaults

---

## Step 5 — Start the proxy

**Windows:**
```
start_proxy.bat
```

**Linux/macOS:**
```bash
chmod +x start_proxy.sh && ./start_proxy.sh
```

Check it's running:
```bash
curl http://localhost:8080/health
```

---

## Step 6 — Expose via Cloudflare Tunnel (free, no port forwarding)

```bash
# Install cloudflared (one-time)
# Windows: https://github.com/cloudflare/cloudflared/releases  → .exe
# Linux:   curl -L https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 -o cloudflared && chmod +x cloudflared

# Start a quick tunnel (temporary URL — changes on restart)
cloudflared tunnel --url http://localhost:8080
```

Cloudflared prints a URL like:
```
https://abc-def-ghi.trycloudflare.com
```

That's your endpoint. For a **permanent URL**, create a named tunnel:

```bash
cloudflared login
cloudflared tunnel create loci-gpu
cloudflared tunnel route dns loci-gpu gpu.yourdomain.com
cloudflared tunnel run loci-gpu
```

---

## Step 7 — Use from phone / agents

Set base URL to your Cloudflare URL and Authorization header:

```python
import openai

client = openai.OpenAI(
    base_url="https://abc-def-ghi.trycloudflare.com/v1",
    api_key="YOUR_LOCI_API_KEY",
)

# Small job → routes to 5060 Ti automatically
response = client.chat.completions.create(
    model="qwen2.5-coder:14b",
    messages=[{"role": "user", "content": "Write a binary search in Python."}],
)

# Large job → routes to Arc Pro B70 automatically
response = client.chat.completions.create(
    model="qwen2.5-coder:32b",
    messages=[{"role": "user", "content": "Review this 2000-line codebase..."}],
)
```

For broker.py: set `OLLAMA_HOST` to the Cloudflare URL and pass model names
that match the routing table in `proxy_config.yaml`.

---

## Endpoints

| Endpoint | Description |
|---|---|
| `GET  /health` | Backend status check |
| `GET  /v1/models` | List all models from both backends |
| `POST /v1/chat/completions` | Main inference (streaming supported) |
| `POST /v1/completions` | Legacy text completion |
| `POST /v1/embeddings` | Embeddings via nomic-embed-text |

---

## Security

- Always set `api_key` before exposing via Cloudflare Tunnel.
- Cloudflare Tunnel encrypts all traffic end-to-end.
- The proxy binds to `0.0.0.0` locally but Cloudflare is the only entry point.
- Rotate the API key: change it in `proxy_config.yaml` and restart.
