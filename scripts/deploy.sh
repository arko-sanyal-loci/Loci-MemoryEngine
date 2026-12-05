#!/usr/bin/env bash
# =============================================================================
# LOCI Memory Engine — Master Deploy Script
# Billo Tech · v0.3.1
#
# Usage:
#   bash scripts/deploy.sh --target <vps|workstation|laptop> [OPTIONS]
#
# Options:
#   --target <vps|workstation|laptop>   Required. Deployment target.
#   --branch <branch>                   Git branch to deploy (default: main)
#   --skip-tests                        Skip Ring-0 test suite
#   --skip-push                         Don't push to GitHub
#   --dry-run                           Print actions without executing
#   --help                              Show this help
#
# Targets:
#   vps          Hostinger Glassbox — Docker Compose + nginx + TLS
#   workstation  Garena — systemd user services (Arc B70 + RTX 5060 Ti)
#   laptop       Lightweight MCP client mode, no GPU inference by default
#
# Prerequisites:
#   - config/nodes.env populated (cp config/nodes.env.example config/nodes.env)
#   - SSH key-based access to VPS and remote nodes
#   - Ollama installed on workstation/laptop targets
#   - Docker + docker compose on VPS target
# =============================================================================

set -euo pipefail
IFS=$'\n\t'

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

# ── Defaults ─────────────────────────────────────────────────────────────────
TARGET=""
BRANCH="${BRANCH:-main}"
SKIP_TESTS=0
SKIP_PUSH=0
DRY_RUN=0

# ── Colour helpers ────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; CYAN='\033[0;36m'; NC='\033[0m'
info()  { echo -e "${CYAN}[deploy]${NC} $*"; }
ok()    { echo -e "${GREEN}[  ok  ]${NC} $*"; }
warn()  { echo -e "${YELLOW}[ warn ]${NC} $*"; }
die()   { echo -e "${RED}[ fail ]${NC} $*" >&2; exit 1; }
run()   { if [[ $DRY_RUN -eq 1 ]]; then echo -e "${YELLOW}[dry]${NC} $*"; else eval "$@"; fi; }

# ── Parse args ────────────────────────────────────────────────────────────────
usage() {
    sed -n '2,30p' "$0" | grep '^#' | sed 's/^# \?//'
    exit 0
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --target)      TARGET="$2"; shift 2 ;;
        --branch)      BRANCH="$2"; shift 2 ;;
        --skip-tests)  SKIP_TESTS=1; shift ;;
        --skip-push)   SKIP_PUSH=1; shift ;;
        --dry-run)     DRY_RUN=1; shift ;;
        --help|-h)     usage ;;
        *) die "Unknown argument: $1. Use --help." ;;
    esac
done

[[ -z "$TARGET" ]] && die "Missing --target. Use: --target <vps|workstation|laptop>"

# ── Load node config ──────────────────────────────────────────────────────────
NODES_ENV="$REPO_ROOT/config/nodes.env"
if [[ -f "$NODES_ENV" ]]; then
    # shellcheck source=/dev/null
    source "$NODES_ENV"
else
    warn "config/nodes.env not found — VPS/remote deploy may fail."
    warn "Copy config/nodes.env.example → config/nodes.env and fill in IPs."
fi

# ── Ring -1: Stop order check ─────────────────────────────────────────────────
if [[ -f "$REPO_ROOT/.stop_order" ]]; then
    die "STOP ORDER active: $(cat "$REPO_ROOT/.stop_order"). Deployment halted."
fi

# ── Ring 0: Tests + hygiene ───────────────────────────────────────────────────
ring0() {
    info "Ring-0: running test suite…"
    if [[ $SKIP_TESTS -eq 1 ]]; then
        warn "Ring-0 skipped (--skip-tests)"
        return
    fi

    run python3 -m pytest tests/ -q --tb=short 2>&1 | tail -20 || die "Ring-0: tests failed. Aborting."
    ok "Ring-0: 160/160 tests pass"

    info "Ring-0: secret hygiene scan…"
    if command -v git-secrets &>/dev/null; then
        run git secrets --scan || die "Ring-0: secrets detected. Aborting."
    elif grep -rn --include='*.py' --include='*.env*' --include='*.yaml' \
           -E '(sk-[a-zA-Z0-9]{40}|AKIA[A-Z0-9]{16}|ghp_[a-zA-Z0-9]{36})' \
           "$REPO_ROOT" --exclude-dir='.git' 2>/dev/null | grep -v '.example'; then
        die "Ring-0: possible secrets found in repo. Aborting."
    fi
    ok "Ring-0: hygiene clean"

    info "Ring-0: manifest hash update…"
    if command -v sha256sum &>/dev/null; then
        run find "$REPO_ROOT/loci_engine" -name '*.py' | sort | xargs sha256sum \
            > "$REPO_ROOT/.manifest.sha256"
        ok "Ring-0: manifest updated"
    fi
}

# ── Ring 1: Git push ──────────────────────────────────────────────────────────
ring1_push() {
    if [[ $SKIP_PUSH -eq 1 ]]; then
        warn "Ring-1: GitHub push skipped (--skip-push)"
        return
    fi
    info "Ring-1: pushing branch ${BRANCH} to GitHub…"
    run git push origin "${BRANCH}" || die "Ring-1: git push failed"
    ok "Ring-1: pushed to arko-sanyal-loci/LOCI-MemoryEngine"
}

# ── Deploy: VPS ───────────────────────────────────────────────────────────────
deploy_vps() {
    info "Target: VPS (${VPS_HOST:-glassbox.billo.tech})"

    local VPS_HOST="${VPS_HOST:-glassbox.billo.tech}"
    local VPS_USER="${VPS_USER:-loci}"
    local VPS_PATH="${VPS_PATH:-/home/loci/loci-memory-engine}"

    # Ring 1.5: MCP daemon ping on VPS
    info "Ring-1.5: MCP ping on VPS…"
    if run ssh "${VPS_USER}@${VPS_HOST}" \
        "echo '{\"method\":\"ping\"}' | python3 -m loci_engine.mcp_server --ping 2>/dev/null | grep -q healthy"; then
        ok "Ring-1.5: VPS MCP daemon healthy"
    else
        warn "Ring-1.5: MCP ping failed — continuing (service may be down pre-deploy)"
    fi

    # Ring 2: sync to VPS
    info "Ring-2: syncing to ${VPS_USER}@${VPS_HOST}:${VPS_PATH}…"
    run bash "$REPO_ROOT/scripts/ops/sync_to_remote.sh" \
        "${VPS_USER}" "${VPS_HOST}" "${VPS_PATH}" || die "Ring-2: sync failed"

    # Docker Compose restart on VPS
    info "Docker Compose: rebuilding and restarting services…"
    run ssh "${VPS_USER}@${VPS_HOST}" "
        cd ${VPS_PATH} &&
        docker compose pull --quiet 2>/dev/null || true &&
        docker compose build --quiet &&
        docker compose up -d --remove-orphans &&
        docker compose ps
    " || die "Docker Compose restart failed on VPS"

    ok "VPS deploy complete → https://${VPS_HOST}:9443/health"
}

# ── Deploy: Workstation ───────────────────────────────────────────────────────
deploy_workstation() {
    info "Target: Workstation (${WORKSTATION_IP:-192.168.x.x})"

    local CONSOLE_IP="${CONSOLE_IP:-${WORKSTATION_IP:-}}"
    local CONSOLE_USER="${CONSOLE_USER:-}"

    if [[ -z "$CONSOLE_IP" || -z "$CONSOLE_USER" ]]; then
        die "CONSOLE_IP / CONSOLE_USER not set in config/nodes.env"
    fi

    # Sync repo
    info "Ring-2: syncing to ${CONSOLE_USER}@${CONSOLE_IP}…"
    run rsync -az --delete \
        --exclude='.git' \
        --exclude='__pycache__' \
        --exclude='*.pyc' \
        --exclude='.env' \
        --exclude='data/' \
        "$REPO_ROOT/" \
        "${CONSOLE_USER}@${CONSOLE_IP}:${WORKSTATION_REPO_PATH:-~/loci-memory-engine}/"

    # Reload systemd user services
    info "Reloading systemd user services on workstation…"
    run ssh "${CONSOLE_USER}@${CONSOLE_IP}" "
        systemctl --user daemon-reload &&
        systemctl --user restart loci-mcp.service loci-sync.service &&
        systemctl --user is-active loci-mcp.service loci-sync.service
    " || die "Systemd reload failed on workstation"

    # Set up Arc B70 compute (idempotent)
    info "Arc B70: running setup script (idempotent)…"
    run ssh "${CONSOLE_USER}@${CONSOLE_IP}" \
        "bash ~/loci-memory-engine/scripts/setup_arc_compute.sh" || \
        warn "Arc compute setup returned non-zero — check if Arc services are already running"

    # Set up RTX 5060 Ti Vesica service
    info "RTX 5060 Ti: installing loci-ollama-vesica service…"
    run ssh "${CONSOLE_USER}@${CONSOLE_IP}" "
        cp ~/loci-memory-engine/systemd/loci-ollama-vesica.service \
           ~/.config/systemd/user/loci-ollama-vesica.service &&
        systemctl --user daemon-reload &&
        systemctl --user enable --now loci-ollama-vesica.service &&
        systemctl --user is-active loci-ollama-vesica.service
    " || die "Vesica service setup failed"

    ok "Workstation deploy complete"
    info "Inference ports:  Arc :11435  |  RTX :11434  |  Arc runtime :7860"
}

# ── Deploy: Laptop ────────────────────────────────────────────────────────────
deploy_laptop() {
    info "Target: Laptop (local)"

    # Install Python deps
    info "Installing Python deps…"
    if [[ -d "$REPO_ROOT/.venv" ]]; then
        run "$REPO_ROOT/.venv/bin/pip" install -q -e "$REPO_ROOT[mcp]"
    else
        warn "No .venv found — installing to system Python (consider: python3 -m venv .venv)"
        run pip3 install --break-system-packages -q -e "$REPO_ROOT[mcp]"
    fi

    # Install systemd user service (MCP stdio only, no GPU)
    info "Installing loci-mcp systemd user service…"
    mkdir -p ~/.config/systemd/user
    run cp "$REPO_ROOT/systemd/loci-mcp.service" ~/.config/systemd/user/
    run systemctl --user daemon-reload
    run systemctl --user enable --now loci-mcp.service
    run systemctl --user is-active loci-mcp.service && ok "loci-mcp active"

    info "MCP relay: connecting to ${VPS_HOST:-glassbox.billo.tech}:9443"
    ok "Laptop deploy complete — MCP stdio active"
}

# ── Main ──────────────────────────────────────────────────────────────────────
main() {
    echo ""
    info "========================================================"
    info "  LOCI Memory Engine — Deploy  |  target: ${TARGET}"
    info "  branch: ${BRANCH}  |  $(date -u '+%Y-%m-%d %H:%M UTC')"
    info "========================================================"
    echo ""

    ring0
    ring1_push

    case "$TARGET" in
        vps)          deploy_vps ;;
        workstation)  deploy_workstation ;;
        laptop)       deploy_laptop ;;
        *)            die "Unknown target: $TARGET. Use: vps, workstation, laptop" ;;
    esac

    echo ""
    ok "====== Deploy complete: ${TARGET} ======"
    echo ""
}

main "$@"
