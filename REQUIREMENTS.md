> **Unqualified deployment reference.** Source consolidation does not authorize
> running the commands below, changing drivers/firmware/fstab, downloading models,
> restarting services or publishing a shared-store endpoint. Hardware/model and
> performance recommendations in this document are proposals, not measured
> readiness certificates. The deployment entrypoint provides a non-mutating plan
> only; see `docs/reviews/main-consolidation-20261205.md`.

# LOCI Memory Engine — System Requirements

> **v0.3.1 · Billo Tech · Dec 2026**

---

## Deployment Targets

| Target | Role | GPU Inference |
|--------|------|--------------|
| [Workstation (Garena)](#workstation-garena) | Primary compute node | Arc Pro B70 (35B MoE) + RTX 5060 Ti (Vesica) |
| [VPS (Hostinger Glassbox)](#vps-glassbox) | Persistence layer, MCP relay, Glassbox bridge | None |
| [Laptop](#laptop) | Lightweight client, MCP stdio, no-GPU mode | Optional (MPS/MUSA/Vulkan) |

---

## Workstation (Garena)

### Minimum
| Component | Requirement |
|-----------|------------|
| CPU | 6-core x86-64, AVX2, 3.0+ GHz |
| RAM | 16 GB DDR4-3200 (host only; no GPU inference) |
| Storage | 100 GB NVMe (models + DB) |
| OS | Ubuntu 22.04 LTS / Fedora 38+ / Arch (systemd) |
| Python | 3.10+ |
| Kernel | 6.5+ (xe driver for Arc; 6.1+ for NVIDIA open) |

### Recommended — matches Garena hardware
| Component | Specification |
|-----------|--------------|
| CPU | AMD Ryzen 9 / Intel Core Ultra |
| RAM | **32 GB DDR5-5200** (XMP1 required) |
| GPU 0 — Arc | **Intel Arc Pro B70** · 32 GB GDDR6 · 608 GB/s bandwidth · PCIe x16 · xe driver |
| GPU 1 — Vesica | **NVIDIA RTX 5060 Ti** · 16 GB GDDR7 · 448 GB/s · Blackwell sm_120 · CUDA 12.8+ |
| Storage | 1 TB NVMe Gen4 (models) + 512 GB OS drive |
| Inter-bus | `/dev/shm` 7.9 GB/s (tmpfs, recommended 12 GB allocation) |
| OS | Ubuntu 24.04 LTS or Fedora 41 (xe + nvidia-open stack) |
| Python | 3.11+ |

### Inference Services
| Service | Port | GPU | Model |
|---------|------|-----|-------|
| `loci-ollama-arc` | 11435 | Arc Pro B70 (Vulkan/SYCL xe) | Qwen3.6-35B-A3B MoE Q4_K_XL |
| `loci-ollama-vesica` | 11434 | RTX 5060 Ti (CUDA 12.8) | Vesica/VSC model |
| `loci-mcp` | stdio | — | MCP daemon |
| `loci-sync` | — | — | Node sync daemon |
| `arc` (FastAPI + WS) | 7860 | Both | Arc runtime |

### GPU Driver Stack

**Intel Arc Pro B70 (Vulkan / xe / SYCL)**
```bash
# Kernel xe driver — verify
lspci | grep -i arc
cat /sys/kernel/debug/dri/*/name 2>/dev/null | grep xe

# Vulkan
sudo apt install vulkan-tools
vulkaninfo --summary | grep -E 'deviceName|driverName'

# SYCL for direct compute (optional — Ollama uses Vulkan)
# Intel oneAPI Base Toolkit: https://www.intel.com/content/www/us/en/developer/tools/oneapi/base-toolkit.html
```

**NVIDIA RTX 5060 Ti (CUDA 12.8+ / sm_120)**
```bash
# Minimum driver: 570.x (Blackwell sm_120 support)
nvidia-smi  # verify 16 GB, sm_120
nvcc --version  # 12.8+

# Open kernel module recommended for Blackwell
sudo apt install nvidia-open-575
```

**Shared Memory Bus**
```bash
# Allocate 12 GB to /dev/shm for inter-GPU tensor passing
echo 'tmpfs /dev/shm tmpfs defaults,size=12G 0 0' | sudo tee -a /etc/fstab
sudo mount -o remount /dev/shm
df -h /dev/shm  # verify
```

---

## VPS (Glassbox)

### Minimum
| Component | Requirement |
|-----------|------------|
| vCPU | 2 vCPU |
| RAM | 4 GB |
| Storage | 40 GB SSD |
| OS | Ubuntu 22.04 LTS |
| Python | 3.10+ |
| Ports | 443 (HTTPS/nginx), 9443 (Glassbox bridge direct) |

### Recommended — Hostinger KVM 8
| Component | Specification |
|-----------|--------------|
| vCPU | 8 vCPU |
| RAM | 16 GB |
| Storage | 100 GB NVMe |
| Bandwidth | 1 Gbps unmetered |
| OS | Ubuntu 24.04 LTS |
| Python | 3.11+ |

### Services
| Service | Port | Description |
|---------|------|-------------|
| nginx | 443 | TLS termination, reverse proxy |
| `loci-proxy` (uvicorn) | 9443 | Glassbox FastAPI bridge |
| `loci-mcp` | stdio | MCP daemon (read-only replica) |

---

## Laptop

### Minimum (MCP client only, no local inference)
| Component | Requirement |
|-----------|------------|
| CPU | 4-core x86-64 or Apple Silicon M-series |
| RAM | 8 GB |
| Storage | 20 GB free |
| OS | Ubuntu 22.04 / macOS 13+ / Windows 11 (WSL2) |
| Python | 3.10+ |
| Network | Stable internet for VPS MCP relay |

### Recommended (local small-model inference)
| Component | Specification |
|-----------|--------------|
| CPU | 8-core, 3.5+ GHz |
| RAM | 16 GB (32 GB preferred for 7B+ models) |
| GPU | NVIDIA RTX 4060 / AMD RX 7600 / Apple M3 Pro (Metal) or better |
| VRAM | 8 GB minimum (12 GB for 13B Q4) |
| Storage | 100 GB NVMe |
| OS | Ubuntu 24.04 / macOS 14 |

### Laptop Inference (optional)
```bash
# Lightweight model for laptop
ollama pull qwen2.5:7b-instruct-q4_K_M  # 4.1 GB, 8 GB VRAM
# MCP server (connects to workstation or VPS instead if no GPU)
python3 -m loci_engine.mcp_server --relay wss://glassbox.billo.tech:9443
```

---

## Shared Software Dependencies

### Python Packages
```
httpx>=0.27
ollama>=0.3
sqlite-vec>=0.1.6
pypdf>=4.0
langchain-core>=0.2
langchain-text-splitters>=0.2
mcp>=1.2,<2        # MCP daemon
fastapi>=0.110     # Glassbox bridge
pydantic>=2
uvicorn[standard]>=0.29
```

### System Packages (all targets)
```bash
# Common
python3-venv git curl wget rsync chrony

# Workstation only
intel-opencl-icd intel-gpu-tools clinfo   # Arc diagnostics
vulkan-tools                               # Vulkan enumeration
nvidia-open-575 cuda-toolkit-12-8          # RTX 5060 Ti

# VPS only
nginx certbot python3-certbot-nginx
```

### Ollama
- Version: **0.6+** (xe driver Vulkan backend GA)
- Pull Qwen3.6-35B-A3B MoE on Arc: `OLLAMA_HOST=127.0.0.1:11435 ollama pull qwen2.5:72b-instruct-q4_K_XL` *(adjust to actual model tag)*
- Pull Vesica model on RTX: `OLLAMA_HOST=127.0.0.1:11434 ollama pull <vesica-tag>`

---

## Network Topology

```
Laptop ──────────────────────────────────────────────────────────┐
                                                                  │  SSH / MCP stdio
Workstation (Garena) ──────── local LAN ──── VPS Glassbox ◄──── ┘
  Arc B70 :11435                               nginx :443
  RTX 5060 Ti :11434                           loci-proxy :9443
  Arc runtime :7860                            glassbox.billo.tech
  loci-mcp stdio
  loci-sync daemon
```

---

## Quick-Start Per Target

```bash
# Workstation
git clone https://github.com/arko-sanyal-loci/LOCI-MEMORY-ENGINE ~/loci-memory-engine
cd ~/loci-memory-engine
cp config/nodes.env.example config/nodes.env   # fill in IPs
bash scripts/deploy.sh --target workstation

# VPS (run as deploy user, not root)
bash scripts/deploy.sh --target vps

# Laptop
bash scripts/deploy.sh --target laptop
```

See `scripts/deploy.sh --help` for all flags.
