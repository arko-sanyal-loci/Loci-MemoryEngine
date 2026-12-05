# Contributing to LOCI Memory Engine

## Branch Strategy

This repo is worked on by multiple automated agents (Codex, Claude Code) and
the founding engineer simultaneously. To prevent constant `main` divergence, all
agents **must** follow these rules.

### Branch naming

| Author | Prefix | Example |
|--------|--------|---------|
| Codex | `codex/<slug>` | `codex/entropy-trading-engine` |
| Claude Code | `claude/<slug>` | `claude/proxy-mcp-bridge` |
| Human direct | `feat/<slug>` or `fix/<slug>` | `feat/mcp-2x-migration` |
| Dependabot | `dependabot/pip/<pkg>` | *(auto-generated)* |

### Merge discipline

- **No direct push to `main`** — every change must arrive through a pull request.
- Each PR targets `main`; reviewers are optional for bot authors, mandatory for
  security-sensitive changes (`loci_engine/glassbox.py`, `heat.py`,
  `ethical_core.py`).
- After merging, delete the source branch.

### Protected files (never modify without a human review comment in the PR)

```
loci_engine/heat.py
loci_engine/ethical_core.py
loci_engine/glassbox.py
pyproject.toml   (dependency pins only — see below)
```

### pyproject.toml pin policy

The following pins are intentional and **locked**:

| Package | Pin | Reason |
|---------|-----|--------|
| `mcp` | `>=1.2,<2` | `mcp.server.fastmcp` renamed in mcp 2.x — needs migration first |
| `reportlab` | `==4.4.9` | Deterministic PDF bytes in CI — update only with regenerated PDF |

Dependabot PRs that touch either of these will be closed automatically.

### Dependabot PR lifecycle

Dependabot opens PRs for `loci_proxy/requirements.txt`,
`loci_proxy/requirements_gui.txt`, and `pyproject.toml`. The triage rule:

1. **Target file is `pyproject.toml`** → check against the locked-pin table above.
   If the pin is locked, close the PR immediately with an explanation.
2. **Target file is `requirements*.txt`** → evaluate the version range; merge if
   it doesn't create an unsatisfiable constraint with FastAPI/Starlette.
3. **Starlette** → starlette is a transitive FastAPI dependency. Dependabot must
   not set a starlette version that conflicts with the installed FastAPI; close
   any PR requesting a version outside the 0.3x–0.4x range.

## Running tests locally

```bash
# Install dev deps
pip install -e ".[dev,bridge,mcp]"

# Run all tests
pytest -ra

# Regenerate manifest after changing loci_engine/
bash scripts/ops/update_manifest.sh
pytest tests/test_manifest.py -v
```

## Deployment (VPS)

See `docker-compose.yml` and `loci_proxy/Dockerfile`.
Secrets required: `LOCI_SECRET_KEY`, `LOCI_NODE_ID`.
Target: `glassbox.billo.tech:9443` (Hostinger VPS, `loci` user).

## Merging features from sibling repos

If a feature lives in a separate repo under the `arko-sanyal-loci` org and belongs
in the LOCI core (memory tier logic, Glassbox operations, MCP tools, CARD router),
open a PR here from a `feat/<slug>` branch with:

1. The ported files in the correct module path.
2. Tests under `tests/`.
3. Manifest regenerated via `scripts/ops/update_manifest.sh`.
4. A note in the PR body linking the source repo and commit.
