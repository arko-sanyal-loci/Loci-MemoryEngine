"""
loci_engine/vectors.py
======================
Hybrid chunk store for the RAG pipeline (Organisation pillar).

One SQLite file holds three views of every document chunk:

  chunk_meta  — text, JSON metadata, and a heat/last_used pair
  vec_chunks  — dense embedding (sqlite-vec ``vec0`` virtual table)
  fts_chunks  — sparse BM25 index (SQLite FTS5)

``query()`` fuses the dense and sparse rankings with Reciprocal Rank Fusion
(RRF, k=60), then, for each chunk it returns, ages its heat forward with
``heat.decay()`` (tier-aware τ) and reinforces it with ``heat.reinforce()``.
So chunks that keep being retrieved climb toward HOT and chunks that are
never retrieved cool toward the α floor, which is what makes heat usable by
``rag.card.apply_ranking_strategy`` as a ranking signal.

Ported 2026-11-19 from the September engine (loci-memory-engine-1,
``loci-engine/loci_engine/vectors.py``). That version used the old 0–1
exponential heat law (``decay(h, days)`` and ``apply_increment``); this one
uses the canonical hyperbolic law in ``loci_engine.heat``.

Requires the ``sqlite-vec`` package (``pip install sqlite-vec``).
"""
import json
import os
import re
import struct
import time
import math
import hashlib
import stat
from pathlib import Path

from loci_engine.vector_manifest import VectorIndexManifest, IndexManifestMismatch

from loci_engine.db import open_db
from loci_engine.heat import ALPHA_FLOOR, decay, reinforce, tier_tau

EMBEDDING_DIM = 768
RRF_K = 60


def _to_blob(vector: list[float]) -> bytes:
    return struct.pack(f"{len(vector)}f", *vector)


def _to_fts5_query(text: str) -> str | None:
    """Turn arbitrary user text into a safe FTS5 MATCH query.

    Natural-language input (e.g. "What color is the sky?") contains characters
    that are significant to FTS5's own query syntax (?, -, ^, *, (, ), :, etc.)
    and raises `sqlite3.OperationalError: fts5: syntax error` if passed through
    unescaped. Extracting word tokens and quoting each one neutralizes any
    operator meaning; joining with OR keeps the search permissive (a BM25
    relevance signal, not a strict all-terms-must-match filter) since most
    natural questions contain stopwords that won't appear in every match.
    """
    tokens = re.findall(r"\w+", text)
    if not tokens:
        return None
    return " OR ".join(f'"{token}"' for token in tokens)


DEFAULT_CHUNK_HEAT = 0.333  # new chunks start MILD, below θ_HOT


class VectorStore:
    """Dense + sparse chunk store with heat tracking. See module docstring."""

    def __init__(self, path: str, embedding_dim: int = EMBEDDING_DIM, *,
                 expected_index: VectorIndexManifest | None = None):
        if type(embedding_dim) is not int or not 1<=embedding_dim<=8192:
            raise ValueError("bounded positive embedding dimension required")
        if expected_index is not None and type(expected_index) is not VectorIndexManifest:
            raise TypeError("explicit VectorIndexManifest required")
        if expected_index is not None and expected_index.dimensions!=embedding_dim:
            raise IndexManifestMismatch("manifest vector dimension mismatch")
        self.embedding_dim=embedding_dim
        self._expected_manifest=expected_index.canonical() if expected_index is not None else None
        if os.path.isdir(path):
            raise RuntimeError(
                f"{path!r} is a directory (looks like a leftover Chroma store) — "
                "VectorStore needs a file path; point RAG_DB_PATH at a new "
                "file, e.g. ./loci.db"
            )
        if expected_index is not None:
            self._prepare_guarded_path(path)
        self._conn = open_db(path)
        try:
            self._conn.enable_load_extension(True)
            try:
                import sqlite_vec
                sqlite_vec.load(self._conn)
            finally:
                self._conn.enable_load_extension(False)
            # One write lock covers the provenance check, empty-index check,
            # DDL and initial binding. executescript would commit implicitly.
            self._conn.execute("BEGIN IMMEDIATE")
            schema=self._conn.execute("SELECT sql FROM sqlite_master WHERE name='vec_chunks'").fetchone()
            if schema:
                virtual=bool(re.match(r"\s*CREATE\s+VIRTUAL\s+TABLE\b",schema[0],re.IGNORECASE)
                             and re.search(r"\bUSING\s+vec0\s*\(",schema[0],re.IGNORECASE))
                columns=[r[1] for r in self._conn.execute("PRAGMA table_info(vec_chunks)")]
                match=re.search(r"embedding\s+float\s*\[\s*(\d+)\s*\]",schema[0],re.IGNORECASE)
                metric=re.search(r"distance_metric\s*=\s*([\w]+|'[^']*'|\"[^\"]*\")",schema[0],re.IGNORECASE)
                unknown_metric=("distance_metric" in schema[0].lower() and metric is None)
                wrong_metric=metric is not None and metric.group(1).strip("'\"").lower()!="l2"
                if (not virtual or columns!=["rowid","embedding"] or match is None
                        or int(match.group(1))!=embedding_dim or unknown_metric or wrong_metric):
                    raise IndexManifestMismatch("existing vector schema differs from declared dimensions/L2; rebuild explicitly")
            if expected_index is not None:
                meta_sql=self._conn.execute("SELECT sql FROM sqlite_master WHERE name='chunk_meta'").fetchone()
                if meta_sql:
                    info={r[1]:r for r in self._conn.execute("PRAGMA table_info(chunk_meta)")}
                    required={"chunk_id":"TEXT","rowid_map":"INTEGER","text":"TEXT","metadata":"TEXT"}
                    unique=[tuple(r[0] for r in self._conn.execute(
                                "SELECT name FROM pragma_index_info(?) ORDER BY seqno",(idx[1],)))
                            for idx in self._conn.execute("PRAGMA index_list(chunk_meta)") if idx[2]]
                    if (not set(required)<=set(info) or set(info)-set(required)-{"heat","last_used"}
                            or any(info[k][2].upper()!=v for k,v in required.items())
                            or info["chunk_id"][5]!=1 or ("rowid_map",) not in unique):
                        raise IndexManifestMismatch("unrecognized chunk metadata schema; explicit rebuild required")
                sparse_sql=self._conn.execute("SELECT sql FROM sqlite_master WHERE name='fts_chunks'").fetchone()
                if sparse_sql and not (
                        re.match(r"\s*CREATE\s+VIRTUAL\s+TABLE\b",sparse_sql[0],re.IGNORECASE)
                        and re.search(r"\bUSING\s+fts5\s*\(\s*chunk_id\s+UNINDEXED\s*,\s*text\s*\)\s*$",sparse_sql[0],re.IGNORECASE)
                        and [r[1] for r in self._conn.execute("PRAGMA table_info(fts_chunks)")]==["chunk_id","text"]):
                    raise IndexManifestMismatch("unrecognized sparse index schema; explicit rebuild required")
            self._check_index_manifest(initializing=True)
            statements = [
                f"""CREATE TABLE IF NOT EXISTS chunk_meta (
                    chunk_id TEXT PRIMARY KEY, rowid_map INTEGER UNIQUE,
                    text TEXT NOT NULL, metadata TEXT NOT NULL,
                    heat REAL DEFAULT {DEFAULT_CHUNK_HEAT}, last_used REAL
                )""",
                f"CREATE VIRTUAL TABLE IF NOT EXISTS vec_chunks USING vec0(embedding float[{embedding_dim}])",
                "CREATE VIRTUAL TABLE IF NOT EXISTS fts_chunks USING fts5(chunk_id UNINDEXED, text)",
            ]
            for statement in statements:
                self._conn.execute(statement)
            columns={row[1] for row in self._conn.execute("PRAGMA table_info(chunk_meta)")}
            if "heat" not in columns:
                self._conn.execute(f"ALTER TABLE chunk_meta ADD COLUMN heat REAL DEFAULT {DEFAULT_CHUNK_HEAT}")
            if "last_used" not in columns:
                self._conn.execute("ALTER TABLE chunk_meta ADD COLUMN last_used REAL")
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            self._conn.close()
            raise

    @staticmethod
    def _prepare_guarded_path(path):
        """Private file modes and link checks, not a same-UID path sandbox."""
        candidate=Path(path)
        if not candidate.is_absolute() or ".." in candidate.parts:
            raise IndexManifestMismatch("guarded index requires an absolute canonical file path")
        for parent in (candidate.parent,*candidate.parent.parents):
            if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
                raise IndexManifestMismatch("guarded index directory must not contain links")
            if parent.exists():
                info=parent.stat()
                if info.st_uid not in (0,os.getuid()) or (
                        stat.S_IMODE(info.st_mode)&0o022 and not info.st_mode&stat.S_ISVTX):
                    raise IndexManifestMismatch("guarded index ancestors require trusted ownership/write policy")
        candidate.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        parent_info=candidate.parent.stat()
        if parent_info.st_uid!=os.getuid() or stat.S_IMODE(parent_info.st_mode)!=0o700:
            raise IndexManifestMismatch("guarded index requires a service-owned0700 parent directory")
        flags=os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK
        try:
            try:
                fd=os.open(candidate,flags|os.O_CREAT|os.O_EXCL,0o600)
            except FileExistsError:
                fd=os.open(candidate,flags)
            try:
                info=os.fstat(fd)
                if (not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid()
                        or info.st_nlink!=1 or stat.S_IMODE(info.st_mode)!=0o600):
                    raise IndexManifestMismatch("guarded index must be a service-owned single-link0600 file")
            finally:
                os.close(fd)
        except OSError as exc:
            raise IndexManifestMismatch("guarded index file is unsafe or unavailable") from exc

    def _check_index_manifest(self, *, initializing=False):
        """Identity/version guard only; caller still owes current authorization.

        This does not inspect credential validity, source ownership, provenance
        truth or consent. Same-UID/root can bypass the SQLite/file boundary.
        Populated unknown indexes require a reviewed rebuild, not relabelling.
        """
        tables={r[0] for r in self._conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if self._expected_manifest is not None:
            allowed={"chunk_meta","vec_chunks","fts_chunks","vector_index_manifest",
                     "vec_chunks_info","vec_chunks_chunks","vec_chunks_rowids",
                     "vec_chunks_vector_chunks00","fts_chunks_data","fts_chunks_idx",
                     "fts_chunks_content","fts_chunks_docsize","fts_chunks_config"}
            if any(name not in allowed and not name.startswith("sqlite_") for name in tables):
                raise IndexManifestMismatch("unrelated database schema cannot be relabelled as a derived index")
        if "vector_index_manifest" in tables:
            rows=self._conn.execute("SELECT slot,canonical_json FROM vector_index_manifest").fetchall()
            if len(rows)!=1 or rows[0]!=(1,self._expected_manifest):
                raise IndexManifestMismatch("owner or embedding scheme mismatch; explicit migration required")
            return
        if self._expected_manifest is None:
            return  # Explicitly legacy/unbound mode, never private-user admission.
        if not initializing:
            raise IndexManifestMismatch("index binding is missing")
        # All three arms must be empty: orphan dense/sparse data is unknown too.
        for name in ("chunk_meta","vec_chunks","fts_chunks"):
            if name in tables and self._conn.execute(f"SELECT 1 FROM {name} LIMIT 1").fetchone():
                raise IndexManifestMismatch("populated legacy index cannot be auto-bound; rebuild with verified sources")
        self._conn.execute("CREATE TABLE vector_index_manifest (slot INTEGER PRIMARY KEY CHECK(slot=1), canonical_json TEXT NOT NULL)")
        self._conn.execute("INSERT INTO vector_index_manifest VALUES(1,?)",(self._expected_manifest,))
        for operation in ("UPDATE","DELETE","INSERT"):
            condition=" WHEN EXISTS(SELECT 1 FROM vector_index_manifest)" if operation=="INSERT" else ""
            self._conn.execute(f"CREATE TRIGGER vector_manifest_no_{operation.lower()} BEFORE {operation} ON vector_index_manifest{condition} BEGIN SELECT RAISE(ABORT,'index manifest is immutable'); END")

    def _embedding_blob(self, vector):
        if not isinstance(vector,(list,tuple)):
            raise ValueError("embedding sequence required")
        vector=tuple(vector)
        if len(vector)!=self.embedding_dim:
            raise ValueError("embedding dimension mismatch")
        for value in vector:
            if type(value) not in (int,float):
                raise ValueError("finite float32 vector values required")
            try:
                valid=math.isfinite(value) and abs(value)<=3.4028234663852886e38
            except OverflowError:
                valid=False
            if not valid:
                raise ValueError("finite float32 vector values required")
        return _to_blob(vector)

    def add(
        self,
        ids: list[str],
        embeddings: list[list[float]],
        texts: list[str],
        metadatas: list[dict],
    ) -> None:
        """Insert or update chunks. Re-adding an id replaces its text,
        metadata and embedding but keeps its accumulated heat."""
        values=(ids,embeddings,texts,metadatas)
        if any(not isinstance(v,(list,tuple)) for v in values):
            raise ValueError("parallel batch sequences required")
        values=tuple(tuple(v) for v in values)
        if len({len(v) for v in values})!=1:
            raise ValueError("equal batch lengths required; no silent zip truncation")
        prepared=[]
        seen=set()
        for chunk_id,vector,text,metadata in zip(*values):
            if type(chunk_id) is not str or not chunk_id or chunk_id in seen:
                raise ValueError("unique nonempty chunk ids required")
            if type(text) is not str or type(metadata) is not dict:
                raise ValueError("text string and metadata dictionary required")
            blob=self._embedding_blob(vector)
            metadata_json=json.dumps(metadata,allow_nan=False)
            prepared.append((chunk_id,blob,text,metadata_json));seen.add(chunk_id)
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            self._check_index_manifest()
            for chunk_id, blob, text, metadata_json in prepared:
                existing = self._conn.execute(
                    "SELECT rowid_map FROM chunk_meta WHERE chunk_id = ?", (chunk_id,)
                ).fetchone()
                if existing is not None:
                    row_id = existing[0]
                    self._conn.execute(
                        "UPDATE chunk_meta SET text = ?, metadata = ? WHERE chunk_id = ?",
                        (text, metadata_json, chunk_id),
                    )
                    self._conn.execute(
                        "UPDATE vec_chunks SET embedding = ? WHERE rowid = ?",
                        (blob, row_id),
                    )
                    self._conn.execute(
                        "UPDATE fts_chunks SET text = ? WHERE chunk_id = ?", (text, chunk_id)
                    )
                else:
                    cursor = self._conn.execute(
                        "INSERT INTO chunk_meta (chunk_id, text, metadata, last_used) "
                        "VALUES (?, ?, ?, ?)",
                        (chunk_id, text, metadata_json, time.time()),
                    )
                    row_id = cursor.lastrowid
                    self._conn.execute(
                        "UPDATE chunk_meta SET rowid_map = ? WHERE chunk_id = ?",
                        (row_id, chunk_id),
                    )
                    self._conn.execute(
                        "INSERT INTO vec_chunks (rowid, embedding) VALUES (?, ?)",
                        (row_id, blob),
                    )
                    self._conn.execute(
                        "INSERT INTO fts_chunks (chunk_id, text) VALUES (?, ?)", (chunk_id, text)
                    )

    def query(
        self,
        embedding: list[float],
        top_k: int = 5,
        query_text: str | None = None,
    ) -> list[dict]:
        """Return the ``top_k`` chunks by RRF over dense + sparse ranks.

        Each result is ``{id, text, metadata, distance, heat}``. Retrieval is
        itself evidence of relevance, so every returned chunk is decayed to
        now and then reinforced (hop 0) before being returned.
        """
        blob=self._embedding_blob(embedding)
        if type(top_k) is not int or not 1<=top_k<=1000:
            raise ValueError("bounded positive top_k required")
        if query_text is not None and type(query_text) is not str:
            raise ValueError("query text must be a string")
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            self._check_index_manifest()
            fetch_k = max(top_k * 4, top_k)
            dense_rows = self._conn.execute(
                """
                SELECT chunk_meta.chunk_id, vec_chunks.distance
                FROM vec_chunks
                JOIN chunk_meta ON chunk_meta.rowid_map = vec_chunks.rowid
                WHERE embedding MATCH ? AND k = ?
                ORDER BY distance
                """,
                (blob, fetch_k),
            ).fetchall()
            dense_rank = {chunk_id: rank for rank, (chunk_id, _) in enumerate(dense_rows)}
            dense_distance = {chunk_id: distance for chunk_id, distance in dense_rows}

            sparse_rank: dict[str, int] = {}
            fts5_query = _to_fts5_query(query_text) if query_text else None
            if fts5_query:
                sparse_rows = self._conn.execute(
                    """
                    SELECT chunk_id FROM fts_chunks
                    WHERE fts_chunks MATCH ? ORDER BY bm25(fts_chunks) LIMIT ?
                    """,
                    (fts5_query, fetch_k),
                ).fetchall()
                sparse_rank = {chunk_id: rank for rank, (chunk_id,) in enumerate(sparse_rows)}

            all_ids = set(dense_rank) | set(sparse_rank)
            scored = [
                (
                    chunk_id,
                    (1.0 / (RRF_K + dense_rank[chunk_id] + 1) if chunk_id in dense_rank else 0.0)
                    + (1.0 / (RRF_K + sparse_rank[chunk_id] + 1) if chunk_id in sparse_rank else 0.0),
                )
                for chunk_id in all_ids
            ]
            scored.sort(key=lambda pair: (-pair[1], pair[0]))

            now = time.time()
            results = []
            for chunk_id, _ in scored[:top_k]:
                row = self._conn.execute(
                    "SELECT text, metadata, heat, last_used FROM chunk_meta WHERE chunk_id = ?",
                    (chunk_id,),
                ).fetchone()
                text, metadata_json, heat, last_used = row
                days_elapsed = max(0.0, (now - (last_used or now)) / 86400.0)
                current = heat if heat is not None else DEFAULT_CHUNK_HEAT
                decayed = max(ALPHA_FLOOR, decay(current, days_elapsed, tier_tau(current)))
                new_heat = reinforce(decayed, hop=0)
                self._conn.execute(
                    "UPDATE chunk_meta SET heat = ?, last_used = ? WHERE chunk_id = ?",
                    (new_heat, now, chunk_id),
                )
                results.append(
                    {
                        "id": chunk_id,
                        "text": text,
                        "metadata": json.loads(metadata_json),
                        "distance": dense_distance.get(chunk_id),
                        "heat": new_heat,
                    }
                )
            return results

    def neighbors(self, results: list[dict], window: int = 1) -> list[dict]:
        """Read positional neighbors from the same bound index/source/page.

        Hydrate seed metadata by stored ID; caller metadata cannot redirect the
        expansion. Limits bound inputs/returned rows, not SQL scans or text bytes.
        This is positional locality, not semantic relevance or user authorization.
        Like query(), private connection nesting is unsupported.
        """
        if type(window) is not int or not 0 <= window <= 8:
            raise ValueError("window must be an integer within 0..8")
        if type(results) not in (list, tuple) or len(results) > 64:
            raise ValueError("at most64 seed records required")
        ids = []
        for item in results:
            if type(item) is not dict or type(item.get("id")) is not str or not 1 <= len(item["id"]) <= 512:
                raise ValueError("bounded stored seed IDs required")
            ids.append(item["id"])
        ids = tuple(dict.fromkeys(ids))
        with self._conn:
            self._conn.execute("BEGIN")
            self._check_index_manifest()
            if window == 0 or not ids:
                return []
            known, expanded = set(ids), []
            for seed in ids:
                stored = self._conn.execute("SELECT metadata FROM chunk_meta WHERE chunk_id=?", (seed,)).fetchone()
                if stored is None:
                    continue
                metadata = json.loads(stored[0])
                if type(metadata) is not dict:
                    continue
                source, page, start = metadata.get("source"), metadata.get("page", 0), metadata.get("start_index")
                if (type(source) is not str or not source or type(page) is not int or not 0 <= page <= 2**63-1
                        or type(start) is not int or not 0 <= start <= 2**63-1):
                    continue
                common = (
                    "SELECT chunk_id,text,metadata,heat FROM chunk_meta "
                    "WHERE json_type(metadata,'$.source')='text' AND json_extract(metadata,'$.source')=? "
                    "AND (json_type(metadata,'$.page') IS NULL OR json_type(metadata,'$.page')='integer') "
                    "AND typeof(COALESCE(json_extract(metadata,'$.page'),0))='integer' "
                    "AND COALESCE(json_extract(metadata,'$.page'),0)=? "
                    "AND json_type(metadata,'$.start_index')='integer' "
                    "AND typeof(json_extract(metadata,'$.start_index'))='integer' "
                    "AND json_extract(metadata,'$.start_index')>=0 "
                    "AND json_extract(metadata,'$.start_index') {operator} ? "
                    "ORDER BY json_extract(metadata,'$.start_index') {direction},chunk_id {direction} LIMIT ?"
                )
                before = self._conn.execute(common.format(operator="<", direction="DESC"),
                                            (source, page, start, window)).fetchall()
                after = self._conn.execute(common.format(operator=">", direction="ASC"),
                                           (source, page, start, window)).fetchall()
                for chunk_id, text, encoded, heat in [*reversed(before), *after]:
                    if chunk_id in known:
                        continue
                    expanded.append({"id": chunk_id, "text": text, "metadata": json.loads(encoded),
                                     "heat": heat if heat is not None else DEFAULT_CHUNK_HEAT,
                                     "relation": "adjacent_chunk", "relative_to": seed})
                    known.add(chunk_id)
            return expanded

    def count(self) -> int:
        """Number of stored chunks."""
        with self._conn:
            self._conn.execute("BEGIN")
            self._check_index_manifest()
            return self._conn.execute("SELECT COUNT(*) FROM chunk_meta").fetchone()[0]

    def verify_index(self, *, max_rows: int = 100000) -> dict:
        """Read-only bounded snapshot verification, not provenance/consent proof.

        Counts all three index views, checks row/text/vector parity and returns
        a length-delimited content hash for backup/restore comparisons. No heat
        is reinforced. A concurrent later write invalidates cutover assumptions;
        the migration coordinator must freeze writers and verify source receipts.
        """
        if type(max_rows) is not int or not 1<=max_rows<=1000000:
            raise ValueError("bounded positive verification row limit required")
        with self._conn:
            self._conn.execute("BEGIN")
            self._check_index_manifest()
            counts={name:self._conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    for name,table in (("metadata","chunk_meta"),("dense","vec_chunks"),("sparse","fts_chunks"))}
            if max(counts.values())>max_rows:
                return {"valid":False,"complete":False,"bound":self._expected_manifest is not None,
                        "counts":counts,"error":"verification row limit exceeded"}
            checks={
                "duplicate_dense_mapping":"SELECT COUNT(*)-COUNT(DISTINCT rowid_map) FROM chunk_meta",
                "missing_dense":"SELECT COUNT(*) FROM chunk_meta m LEFT JOIN vec_chunks v ON v.rowid=m.rowid_map WHERE v.rowid IS NULL",
                "orphan_dense":"SELECT COUNT(*) FROM vec_chunks v LEFT JOIN chunk_meta m ON m.rowid_map=v.rowid WHERE m.chunk_id IS NULL",
                "missing_sparse":"SELECT COUNT(*) FROM chunk_meta m LEFT JOIN fts_chunks f ON f.chunk_id=m.chunk_id WHERE f.chunk_id IS NULL",
                "orphan_sparse":"SELECT COUNT(*) FROM fts_chunks f LEFT JOIN chunk_meta m ON m.chunk_id=f.chunk_id WHERE m.chunk_id IS NULL",
                "duplicate_sparse":"SELECT COUNT(*)-COUNT(DISTINCT chunk_id) FROM fts_chunks",
                "sparse_text_mismatch":"SELECT COUNT(*) FROM fts_chunks f JOIN chunk_meta m ON m.chunk_id=f.chunk_id WHERE f.text IS NOT m.text",
            }
            errors={name:self._conn.execute(sql).fetchone()[0] for name,sql in checks.items()}
            errors.update(invalid_metadata=0,invalid_vectors=0,invalid_rows=0,
                          count_mismatch=int(len(set(counts.values()))!=1))
            digest=hashlib.sha256()
            def hash_value(value):
                data=value if isinstance(value,bytes) else str(value).encode("utf-8")
                digest.update(len(data).to_bytes(8,"big"));digest.update(data)
            def reject_constant(value):
                raise ValueError("nonfinite metadata constant")
            def parse_finite_float(value):
                number=float(value)
                if not math.isfinite(number):raise ValueError("nonfinite metadata number")
                return number
            for row in self._conn.execute("SELECT chunk_id,rowid_map,text,metadata FROM chunk_meta ORDER BY chunk_id"):
                for value in row:hash_value(value)
                if (type(row[0]) is not str or not row[0] or type(row[1]) is not int
                        or type(row[2]) is not str or type(row[3]) is not str):
                    errors["invalid_rows"]+=1
                try:
                    metadata=json.loads(row[3],parse_constant=reject_constant,parse_float=parse_finite_float)
                    if type(metadata) is not dict:raise ValueError("metadata must be object")
                except (ValueError,TypeError):errors["invalid_metadata"]+=1
            for rowid,blob in self._conn.execute("SELECT rowid,embedding FROM vec_chunks ORDER BY rowid"):
                hash_value(rowid);hash_value(blob)
                if len(blob)!=self.embedding_dim*4:
                    errors["invalid_vectors"]+=1;continue
                if not all(math.isfinite(v) for v in struct.unpack(f"{self.embedding_dim}f",blob)):
                    errors["invalid_vectors"]+=1
            for row in self._conn.execute("SELECT chunk_id,text FROM fts_chunks ORDER BY chunk_id,text"):
                for value in row:hash_value(value)
            if self._expected_manifest is not None:hash_value(self._expected_manifest)
            return {"valid":not any(errors.values()),"complete":True,
                    "bound":self._expected_manifest is not None,"counts":counts,
                    "errors":errors,"content_sha256":digest.hexdigest(),
                    "manifest_sha256":hashlib.sha256(self._expected_manifest.encode()).hexdigest()
                    if self._expected_manifest is not None else None}

    def close(self) -> None:
        self._conn.close()
