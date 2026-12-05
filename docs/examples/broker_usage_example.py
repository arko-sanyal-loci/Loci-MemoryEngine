"""
Historical Sonnet design example, retained for source provenance; not executable
runtime guidance. LociCore is not the current canonical API. Ambient memory and
speculative dispatch below are rejected by current broker guards; 48GB does not
represent one allocatable workstation device. See the dated broker guard review.

One object, one slot table, one VRAM budget.
No separate process to drift from the model.
"""

from loci_engine.unified_core import LociCore
from loci_engine.broker import Broker, Job, Blueprint

# ── Setup (once at startup) ───────────────────────────────────────────────────

loci = LociCore()

broker = Broker(
    ollama_host   = "http://127.0.0.1:11434",
    model         = "qwen2.5-coder:14b",
    max_slots     = 4,          # match OLLAMA_NUM_PARALLEL=4
    vram_gb_total = 48.0,
    model_vram_gb = 9.0,        # ~9 GB for 14B at Q4
    kv_cache_gb   = 2.0,        # KV cache per slot at ~32k context
    loci_engine   = loci,       # enables eager memory staging
)

print(broker.stats())
# → {'running': 0, 'vram_used_gb': 9.0, 'vram_free_gb': 39.0, ...}


# ── Build the blueprint ───────────────────────────────────────────────────────

blueprint = Blueprint(steps={
    "schema"   : Blueprint.StepSpec("schema",    "Define all DB tables",         []),
    "auth"     : Blueprint.StepSpec("auth",      "Build JWT auth endpoints",     ["schema"]),
    "posts_api": Blueprint.StepSpec("api_route", "Build posts CRUD API",         ["schema"]),
    "feed"     : Blueprint.StepSpec("api_route", "Build social feed query",      ["schema", "posts_api"]),
    "frontend" : Blueprint.StepSpec("ui",        "Build React screens",          ["auth", "feed"]),
})


# ── Step 1: schema (no deps, starts immediately) ──────────────────────────────

# Memories are staged automatically from LOCI before the prompt runs
schema_jid = broker.submit(Job(
    step_type = "schema",
    prompt    = "Define the SQLite schema for a Facebook-like app. Output SQL only.",
))

# While schema generates, speculatively launch auth and posts_api on spare slots
# (both only depend on schema, which is in-flight but not yet complete)
# We pass a simple lambda that wraps contracts into prompts:

def make_prompt(step_id: str, contract: str) -> str:
    mem = broker.stage_memories(blueprint.steps[step_id].step_type)
    return f"{mem}Task: {contract}"

# Schema isn't done yet, so speculative_dispatch won't launch its dependents.
# Mark schema done only after its result is accepted and tests pass.
schema_result = broker.result(schema_jid)
broker.mark_complete("schema")

# Now speculatively dispatch auth and posts_api on spare slots
speculative_jobs = broker.speculative_dispatch(
    blueprint       = blueprint,
    current_step_id = "auth",   # the one we're about to focus on
    prompt_fn       = make_prompt,
)
print(f"Speculative jobs launched: {speculative_jobs}")
print(broker.stats())


# ── Step 2: auth (focused step — real job) ────────────────────────────────────

auth_jid = broker.submit(Job(
    step_type = "auth",
    prompt    = "Build JWT auth: POST /login returns token, GET /me is protected.",
))

auth_result = broker.result(auth_jid)
# ... run tests ...
# tests pass:
broker.mark_complete("auth")


# ── Step 3: posts_api (may already be done speculatively) ─────────────────────

# Check if the speculative job for posts_api is already done
if speculative_jobs:
    posts_result = broker.result(speculative_jobs[0], timeout=5)
    # If it finished early, use it. If not, it's still generating in the background.


# ── Shutdown ─────────────────────────────────────────────────────────────────

broker.shutdown()
loci.close()
