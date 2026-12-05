#!/usr/bin/env python3
"""
Entropy Engine + LOCI/TRS Infinite Memory Paper-Trading Simulator
Integrates:
- TRS v3.2 Thermal Schema (heat_schema.py): ALPHA_FLOOR=0.0500, MAX_CEILING=0.9999,
  16-bit uint quantization, HOT/MILD/COLD tiers.
- Multi-Hop Deductive Stream Tie-Breaker (tiebreaker_experiment.py):
  S_stream = r_root + sum(0.50 * r_1 * w_1) + sum(0.25 * r_2 * w_2).
- Loci-MemoryEngine CARD Router (card_router.py):
  Category-Adaptive Recall Depth (K=3, 5, 7, 10) with sigma=0.32 spatial conduction.
- Garena Stream Granularity (garena.py):
  Load-aware stream pacing (normal / throttled / paused).
- Strict Governance:
  Read-only SQLite recall (mode=ro, PRAGMA query_only=ON), WAL + busy_timeout=5000,
  chained SHA-256 ledger, and execution_mode='paper_only'.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
import os
import random
import sqlite3
import statistics
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

# --- 1. TRS Thermal Schema Constants ---
ALPHA_FLOOR = 0.0500
MAX_CEILING = 0.9999
UINT16_MAX = 65535
EXECUTION_MODE = "paper_only"  # Strict observation/simulation boundary


def quantize_heat(heat_float: float) -> int:
    clamped = max(ALPHA_FLOOR, min(MAX_CEILING, heat_float))
    normalized = (clamped - ALPHA_FLOOR) / (MAX_CEILING - ALPHA_FLOOR)
    return int(round(normalized * UINT16_MAX))


def dequantize_heat(raw_uint16: int) -> float:
    raw_uint16 = max(0, min(UINT16_MAX, raw_uint16))
    normalized = raw_uint16 / UINT16_MAX
    return round(ALPHA_FLOOR + normalized * (MAX_CEILING - ALPHA_FLOOR), 4)


def classify_tier(heat: float) -> Tuple[str, float]:
    if heat >= 0.8000:
        return "HOT", 1.25
    elif heat >= 0.3500:
        return "MILD", 1.75
    return "COLD", 2.25


# --- 2. Garena Stream Granularity Pacer ---
@dataclass(frozen=True)
class StreamPace:
    state: str
    reason: str
    granularity_window: int
    interval_s: float


def garena_pace(cpu: float, memory: float, io: float, clock_error_s: float = 0.01) -> StreamPace:
    if clock_error_s > 0.500:
        return StreamPace("paused", "clock_skew", 0, 2.0)
    pressure = max(cpu, memory, io)
    if pressure >= 0.85:
        return StreamPace("paused", "compute_saturated", 0, 2.0)
    if pressure >= 0.60 or clock_error_s > 0.100:
        # Coarser granularity under pressure
        return StreamPace("throttled", "compute_pressure", 5, 0.5)
    # Fine-grained tick/bar stream when capacity is available
    return StreamPace("normal", "capacity_available", 1, 0.1)


# --- 3. Economic ANOVA & Rolling Correlation Stability ---
def pearson_r(xs: List[float], ys: List[float]) -> float:
    n = len(xs)
    if n < 3:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    den_x = math.sqrt(sum((x - mx) ** 2 for x in xs))
    den_y = math.sqrt(sum((y - my) ** 2 for y in ys))
    if den_x * den_y < 1e-12:
        return 0.0
    return max(-1.0, min(1.0, num / (den_x * den_y)))


def one_way_anova(groups: List[List[float]]) -> Tuple[float, float]:
    """Returns (F_statistic, eta_squared) using standard library only."""
    valid = [g for g in groups if len(g) >= 2]
    k = len(valid)
    n_total = sum(len(g) for g in valid)
    if k < 2 or n_total <= k:
        return 0.0, 0.0
    grand_mean = sum(v for g in valid for v in g) / n_total
    ss_between = sum(len(g) * ((sum(g) / len(g)) - grand_mean) ** 2 for g in valid)
    ss_within = sum(sum((v - (sum(g) / len(g))) ** 2 for v in g) for g in valid)
    ss_total = ss_between + ss_within
    if ss_total < 1e-12 or ss_within < 1e-12:
        return 0.0, 0.0
    ms_between = ss_between / (k - 1)
    ms_within = ss_within / (n_total - k)
    f_stat = ms_between / ms_within
    eta_sq = ss_between / ss_total
    return round(f_stat, 4), round(eta_sq, 4)


def score_factor_combination(
    factor_series: List[float],
    returns: List[float],
    window: int = 15,
) -> Dict[str, Any]:
    """Computes ANOVA F/eta^2 across return terciles + rolling correlation std dev."""
    paired = sorted(zip(factor_series, returns), key=lambda p: p[0])
    n = len(paired)
    t1, t2 = n // 3, (2 * n) // 3
    buckets = [
        [r for _, r in paired[:t1]],
        [r for _, r in paired[t1:t2]],
        [r for _, r in paired[t2:]],
    ]
    f_stat, eta_sq = one_way_anova(buckets)

    rolling_rs = []
    for i in range(0, len(factor_series) - window + 1, max(1, window // 3)):
        rolling_rs.append(pearson_r(factor_series[i : i + window], returns[i : i + window]))
    mean_r = sum(rolling_rs) / len(rolling_rs) if rolling_rs else 0.0
    std_r = statistics.pstdev(rolling_rs) if len(rolling_rs) > 1 else 0.5

    # Composite thermal score in [ALPHA_FLOOR, MAX_CEILING]
    stability = abs(mean_r) / (std_r + 0.15)
    raw_heat = ALPHA_FLOOR + min(0.94, (eta_sq * 1.4) + (0.25 * min(1.5, stability)))
    heat = dequantize_heat(quantize_heat(raw_heat))
    tier, tau = classify_tier(heat)
    return {
        "f_stat": f_stat,
        "eta_sq": eta_sq,
        "mean_r": round(mean_r, 4),
        "std_r": round(std_r, 4),
        "heat": heat,
        "tier": tier,
        "tau": tau,
    }


# --- 4. Infinite Memory Store (SQLite + SHA-256 Ledger) ---
class LociTradingMemory:
    def __init__(self, db_path: str, ledger_path: str):
        self.db_path = db_path
        self.ledger_path = ledger_path
        self._init_db()

    def _init_db(self) -> None:
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=5)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=5000")
            conn.execute(
                """CREATE TABLE IF NOT EXISTS sim_memories (
                    id TEXT PRIMARY KEY,
                    ticker TEXT NOT NULL,
                    archetype TEXT NOT NULL,
                    combo TEXT NOT NULL,
                    canonical_text TEXT NOT NULL,
                    heat REAL NOT NULL,
                    tier TEXT NOT NULL,
                    relevance REAL NOT NULL,
                    eta_sq REAL NOT NULL,
                    std_r REAL NOT NULL,
                    ts REAL NOT NULL
                )"""
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS sim_edges (
                    src_id TEXT NOT NULL,
                    dst_id TEXT NOT NULL,
                    hop INTEGER NOT NULL,
                    weight REAL NOT NULL,
                    PRIMARY KEY (src_id, dst_id, hop)
                )"""
            )
            conn.commit()
        finally:
            conn.close()

    def _append_ledger(self, payload: Dict[str, Any]) -> None:
        prev_hash = "0" * 64
        if os.path.exists(self.ledger_path):
            with open(self.ledger_path, "r", encoding="utf-8") as f:
                lines = [ln.strip() for ln in f if ln.strip()]
                if lines:
                    prev_hash = json.loads(lines[-1])["entry_hash"]
        ts = time.time()
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
        entry_hash = hashlib.sha256(f"{ts}|{digest}|{prev_hash}".encode("utf-8")).hexdigest()
        record = {"ts": ts, "sha256": digest, "prev_hash": prev_hash, "entry_hash": entry_hash, "payload": payload}
        with open(self.ledger_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")

    def write_simulation_node(self, node: Dict[str, Any], edges: List[Tuple[str, int, float]]) -> None:
        conn = sqlite3.connect(self.db_path, timeout=5)
        try:
            conn.execute("PRAGMA busy_timeout=5000")
            conn.execute(
                """INSERT OR REPLACE INTO sim_memories
                   (id, ticker, archetype, combo, canonical_text, heat, tier, relevance, eta_sq, std_r, ts)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    node["id"],
                    node["ticker"],
                    node["archetype"],
                    node["combo"],
                    node["canonical_text"],
                    node["heat"],
                    node["tier"],
                    node["relevance"],
                    node["eta_sq"],
                    node["std_r"],
                    node["ts"],
                ),
            )
            for dst_id, hop, weight in edges:
                conn.execute(
                    "INSERT OR REPLACE INTO sim_edges (src_id, dst_id, hop, weight) VALUES (?, ?, ?, ?)",
                    (node["id"], dst_id, hop, weight),
                )
            conn.commit()
        finally:
            conn.close()
        self._append_ledger({"mode": EXECUTION_MODE, "node_id": node["id"], "tier": node["tier"], "heat": node["heat"]})

    def read_only_recall(self, ticker: str, query: str, sigma: float = 0.32) -> Dict[str, Any]:
        """Enforces mode=ro + PRAGMA query_only=ON + CARD depth + Multi-Hop Tiebreaker."""
        uri = f"file:{self.db_path}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA query_only=ON")
            conn.execute("PRAGMA busy_timeout=5000")
            rows = [dict(r) for r in conn.execute("SELECT * FROM sim_memories WHERE ticker=?", (ticker,)).fetchall()]
            edges = [dict(e) for e in conn.execute("SELECT * FROM sim_edges").fetchall()]
        finally:
            conn.close()

        # CARD archetype selection (matching Loci-MemoryEngine card_router.py)
        q = query.lower()
        if any(w in q for w in ("latest", "current", "update")):
            archetype, depth_k = "knowledge_update", 3
        elif any(w in q for w in ("trend", "timeline", "history", "when")):
            archetype, depth_k = "temporal_reasoning", 7
        elif any(w in q for w in ("why", "connect", "across", "dependency")):
            archetype, depth_k = "multi_session_reasoning", 10
        else:
            archetype, depth_k = "information_extraction", 5

        node_map = {r["id"]: r for r in rows}
        for r in rows:
            dist = max(0.0, 1.0 - r["relevance"])
            conduction = math.exp(-0.5 * (dist / sigma) ** 2)
            r["effective_heat"] = min(1.0, round(r["heat"] + conduction * 0.85, 4))
            # Multi-hop S_stream tiebreaker (Hop1=0.50, Hop2=0.25)
            s_stream = r["relevance"]
            for e in edges:
                if e["src_id"] == r["id"] and e["dst_id"] in node_map:
                    coef = 0.50 if e["hop"] == 1 else 0.25
                    s_stream += coef * node_map[e["dst_id"]]["relevance"] * e["weight"]
            r["s_stream"] = round(s_stream, 5)

        ranked = sorted(rows, key=lambda x: (x["s_stream"], x["effective_heat"], x["ts"]), reverse=True)[:depth_k]
        if archetype == "temporal_reasoning":
            ranked.sort(key=lambda x: x["ts"])
        return {"ticker": ticker, "archetype": archetype, "depth_k": depth_k, "selected": ranked}


def run_demo() -> None:
    rng = random.Random(42)
    n_bars = 90
    factors = {
        "momentum_5d": [math.sin(i / 6.0) + rng.gauss(0, 0.15) for i in range(n_bars)],
        "order_imbalance": [math.cos(i / 8.0) + rng.gauss(0, 0.20) for i in range(n_bars)],
        "vol_ratio": [rng.gauss(0, 1.0) for _ in range(n_bars)],
        "yield_spread": [0.5 * math.sin(i / 6.0) + rng.gauss(0, 0.10) for i in range(n_bars)],
    }
    returns = [0.65 * factors["momentum_5d"][i] + 0.35 * factors["yield_spread"][i] + rng.gauss(0, 0.15) for i in range(n_bars)]

    base_dir = os.path.dirname(os.path.abspath(__file__))
    mem = LociTradingMemory(
        db_path=os.path.join(base_dir, "loci_trading_sim.db"),
        ledger_path=os.path.join(base_dir, "loci_trading_ledger.jsonl"),
    )

    pace = garena_pace(cpu=0.35, memory=0.42, io=0.20)
    print(f"Execution Mode: {EXECUTION_MODE} | Garena Pace: {pace.state} (granularity={pace.granularity_window})")

    # Enumerate bounded combinations k=1,2 and score with Economic ANOVA + rolling std_r
    combos = list(itertools.combinations(factors.keys(), 1)) + list(itertools.combinations(factors.keys(), 2))
    scored_nodes = []
    for idx, combo in enumerate(combos):
        combined = [sum(factors[k][i] for k in combo) / len(combo) for i in range(n_bars)]
        res = score_factor_combination(combined, returns)
        node = {
            "id": f"AAPL_combo_{idx}",
            "ticker": "AAPL",
            "archetype": "temporal_reasoning",
            "combo": "+".join(combo),
            "canonical_text": f"AAPL {'+'.join(combo)}: F={res['f_stat']}, eta2={res['eta_sq']}, std_r={res['std_r']}",
            "heat": res["heat"],
            "tier": res["tier"],
            "relevance": round(0.9500 - idx * 0.0005, 4),  # Simulate near-tie in isolated relevance
            "eta_sq": res["eta_sq"],
            "std_r": res["std_r"],
            "ts": 1796500000.0 + idx * 60,
        }
        scored_nodes.append(node)

    # Link top structural nodes with 1-hop/2-hop dependency edges for S_stream tiebreaking
    hot_ids = [n["id"] for n in scored_nodes if n["tier"] == "HOT"]
    for n in scored_nodes:
        edges = [(hid, 1, 0.90) for hid in hot_ids if hid != n["id"]][:2]
        mem.write_simulation_node(n, edges)

    recall = mem.read_only_recall("AAPL", "Show trending pattern history for AAPL")
    print(f"CARD Recall -> archetype={recall['archetype']} (K={recall['depth_k']}) | returned={len(recall['selected'])}")
    for item in recall["selected"][:5]:
        print(f"  [{item['tier']:<4}] H={item['heat']:.4f} | S_stream={item['s_stream']:.5f} | {item['canonical_text']}")


if __name__ == "__main__":
    run_demo()