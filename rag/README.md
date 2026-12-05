# rag/ — Ollama Document RAG Pipeline

A local, offline document retrieval-augmented generation pipeline built on Ollama.
Uses CARD (Category-Adaptive Recall Depth) for query classification, sqlite-vec + FTS5
for hybrid search, and Reciprocal Rank Fusion for result ranking.

Ported from `arko-sanyal-loci/loci-memory-engine-1` [legacy] (consolidated Nov 2026).

## Dependencies

Requires [Ollama](https://ollama.com) running locally:
```bash
ollama pull nomic-embed-text:v1.5   # embeddings
ollama pull loci-coder:7b             # generation (compact lane)
ollama serve
```

Install:
```bash
pip install -e '.[rag]'
```

## Usage

```bash
# Ingest .pdf / .txt / .md files
python -m rag ingest --data-dir ./data

# Query (CARD auto-selects recall depth)
python -m rag query "What does paper 04 say about recall depth?"
python -m rag query "What changed recently?" --top-k 3
```

For `multi_session_reasoning` and `temporal_reasoning` queries, the pipeline
also follows one adjacent chunk in either direction within the same source and
page. This is bounded document-order traversal; it preserves source/page
provenance and can include cold-tier rows because cold is archival placement,
not deletion. It does not yet search Gmail, Google Drive, or Dropbox at query
time. Those sources must be explicitly authorized and ingested (or connected
through a future source adapter) before local agents can retrieve them.

Shared CARD classification does not unify the ranking implementations: legacy
RAG knowledge-update ranking is heat-first, while the engine CardRouter preserves
newer relevance/version safeguards. Neighbors are positional locality, not semantic
graph hops. Separate retrieval and expansion calls are not an atomic content
snapshot. Private-user admission and Nomic/prefix migration remain prerequisites;
see [the integration review](../docs/reviews/journal-integration-20261204.md).

## Configuration

All settings are environment-overridable via `rag/config.py`:

| Variable | Default | Meaning |
|---|---|---|
| `RAG_OLLAMA_HOST` | `http://127.0.0.1:11434` | Ollama server URL |
| `RAG_EMBEDDING_MODEL` | `nomic-embed-text:v1.5` | Embedding model |
| `RAG_LLM_MODEL` | `loci-coder:7b` | Compact-lane generation model |
| `RAG_EXPAND_HOST` / `RAG_EXPAND_MODEL` | unset | Expand-lane (high-param) model |
| `RAG_DB_PATH` | `./loci_rag.db` | SQLite file containing chunks, vectors and FTS indexes |
| `RAG_CHROMA_DB_PATH` | unset | Deprecated fallback used only when `RAG_DB_PATH` is empty or unset; must name a SQLite file, not a legacy directory |
| `RAG_DATA_DIR` | `./data` | Document ingestion directory |
| `RAG_CHUNK_SIZE` / `RAG_CHUNK_OVERLAP` | `500` / `50` | Chunking parameters |

## Modules

| Module | Purpose |
|---|---|
| `card.py` | CARD query classification → recall depth + ranking strategy |
| `chunker.py` | LangChain recursive text splitter |
| `embeddings.py` | Ollama embedding client |
| `llm.py` | Ollama generation client (compact/expand lanes) |
| `loader.py` | PDF / TXT / MD document loader |
| `pipeline.py` | End-to-end ingest + query pipeline |
| `cli.py` | `rag ingest` / `rag query` CLI |
| `config.py` | Environment-based configuration |
