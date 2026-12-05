# Proxy staging and compatibility — 5 December 2026

This patch is not a deployment instruction. The proxy has no tenant memory-store
adapter or Google issuer/sub authorization. Its shared API key authorizes inference
only; it does not grant access to any user's memories, vectors or consent records.
Do not attach a shared private-memory database or expose it for multi-user use.

An unset/empty API key returns 503 on inference and model-list endpoints. A missing
Bearer token returns 401 and a wrong token 403. Set a private strong LOCI_API_KEY
environment value; it takes precedence over the example configuration, including
an explicitly empty value that closes access. Do not commit keys. The direct Python
entry point binds to 127.0.0.1; manually launching uvicorn can override that choice.
Health remains unauthenticated and reports backend connectivity, not readiness or
authorization. No public tunnel or service was created by this change.

Embedding requests support a string or 1–64 nonempty strings, at most 64 KiB of
UTF-8 text. All inputs are sent in order to Ollama /api/embed with truncate=false.
Returned vector count, finite numeric values and consistent dimensions are checked;
incomplete/invalid/backend-error results produce 502 rather than partial success.
This post-parse limit is not a transport/body-size or global concurrency limit.
Token-array inputs and empty texts are deliberately rejected (422). Caller-side
model/dimension/version checks remain necessary for any existing index.

Default embedding model is nomic-embed-text:v1.5. Callers must apply the correct
search_query:/search_document: prefixes and use the same model/version/dimensions
for ingest and query. The proxy does not infer task prefixes, owner identity or
consent. Scope and current permission filtering belong before retrieval/embedding.
Do not mix the existing unprefixed legacy index with prefixed vectors silently.

The existing setup guide's IPEX port8001 and model/speed recommendations are
examples, not verified workstation deployment. The last verified workstation uses
two Ollama lanes on11434/11435; no IPEX installation or throughput advantage was
established. This patch does not map an Ollama11435 server to the IPEX route, pool
VRAM, download alternate models or certify GPU scheduling. Separately reconcile
backend inventory/protocols before installation. Unknown-model fallback, streamed
errors/finish reasons, legacy completion streaming and resource admission remain
outside this patch; do not treat it as full OpenAI compatibility or production
readiness. No cloud fallback is configured here.

Run isolated regressions with:

    python -m unittest discover -s loci_proxy -p 'test_proxy_security.py'

Install test/runtime dependencies into an isolated virtual environment using
loci_proxy/requirements.txt. All test backend calls are mocked: no GPU, inference,
model downloads, real credential files or live databases are used. These checks
do not replace the existing scoped engine/Arc CI or end-to-end consent validation.
