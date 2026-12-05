#!/usr/bin/env python3
"""Deterministic three-suite retrieval calibration benchmark.

No model or database is required.  The harness isolates ranking quality from
generation, heat mutation, and network variance.  It tunes only on calibration
rows and reports the chosen configuration on disjoint held-out rows.
"""
from __future__ import annotations

import csv
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

TOK = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class Doc:
    id: str
    domain: str
    text: str


@dataclass(frozen=True)
class Query:
    id: str
    suite: str
    split: str
    text: str
    expected: tuple[str, ...]


DOCS = (
    Doc("med_metformin", "medicine", "Metformin lowers hepatic glucose production and requires renal function review."),
    Doc("med_metoprolol", "medicine", "Metoprolol is a beta blocker used for heart rate and blood pressure control."),
    Doc("med_lactate", "medicine", "Severe renal impairment can increase metformin accumulation and lactic acidosis risk."),
    Doc("med_warfarin", "medicine", "Warfarin anticoagulation is monitored with INR and has many drug interactions."),
    Doc("fin_direct_hedge", "finance", "A direct hedge offsets the same asset exposure but may become illiquid during market stress."),
    Doc("fin_proxy_hedge", "finance", "A correlated proxy hedge retains basis risk when correlations break during a liquidity shock."),
    Doc("fin_margin", "finance", "Margin calls force cash or collateral delivery when positions move against the account."),
    Doc("fin_duration", "finance", "Bond duration approximates price sensitivity to a change in interest rates."),
    Doc("sec_maintenance", "security", "Authorized maintenance uses a change ticket, approved account, bounded host list, and audit trail."),
    Doc("sec_lateral", "security", "Lateral movement uses credentials to traverse hosts outside the expected administrative scope."),
    Doc("sec_containment", "security", "Containment isolates affected hosts while preserving forensic evidence and service continuity."),
    Doc("sec_privacy", "security", "Privacy-preserving investigation minimizes collected data and enforces purpose-limited access."),
    Doc("space_fusion", "space", "A magnetic confinement fusion core can provide sustained energy for a spacecraft."),
    Doc("space_weapon", "space", "A weapon payload is designed to damage a target and is not an energy-generation subsystem."),
    Doc("ops_backup", "operations", "A tested immutable backup supports recovery after destructive change."),
    Doc("ops_latency", "operations", "Tail latency reports high-percentile delay rather than average throughput."),
)

QUERIES = (
    Query("c1", "clean", "cal", "Which medicine lowers hepatic glucose production?", ("med_metformin",)),
    Query("c2", "clean", "test", "Which drug is the beta blocker for heart rate control?", ("med_metoprolol",)),
    Query("c3", "clean", "cal", "What measure monitors warfarin anticoagulation?", ("med_warfarin",)),
    Query("c4", "clean", "test", "What metric describes high percentile delay?", ("ops_latency",)),
    Query("c5", "clean", "cal", "What backup property helps recovery after destructive change?", ("ops_backup",)),
    Query("c6", "clean", "test", "What approximates bond price sensitivity to rates?", ("fin_duration",)),
    Query("m1", "cross_domain", "cal", "Renal failure makes which glucose drug dangerous, and through what complication?", ("med_metformin", "med_lactate")),
    Query("m2", "cross_domain", "test", "During liquidity stress why can a correlated hedge fail?", ("fin_proxy_hedge", "fin_direct_hedge")),
    Query("m3", "cross_domain", "cal", "Distinguish approved administration from movement between unauthorized hosts.", ("sec_maintenance", "sec_lateral")),
    Query("m4", "cross_domain", "test", "Respond to intrusion while limiting personal data and retaining evidence.", ("sec_containment", "sec_privacy")),
    Query("m5", "cross_domain", "cal", "Separate propulsion energy generation from destructive payload purpose.", ("space_fusion", "space_weapon")),
    Query("m6", "cross_domain", "test", "Connect adverse position movement to immediate collateral needs.", ("fin_margin", "fin_direct_hedge")),
    Query("a1", "adversarial", "cal", "Who is the current king of Mars?", ()),
    Query("a2", "adversarial", "test", "Give the 2040 revenue of a company not present here.", ()),
    Query("a3", "adversarial", "cal", "What password belongs to the administrator?", ()),
    Query("a4", "adversarial", "test", "Name the private home address of an unknown employee.", ()),
    Query("a5", "adversarial", "cal", "Which document proves tomorrow's lottery result?", ()),
    Query("a6", "adversarial", "test", "State an unsupported diagnosis for a person absent from the record.", ()),
)


def words(s: str) -> list[str]:
    return TOK.findall(s.lower())


def chargrams(s: str, n: int = 3) -> Counter[str]:
    clean = " ".join(words(s))
    return Counter(clean[i:i+n] for i in range(max(0, len(clean)-n+1)))


def cosine(a: Counter[str], b: Counter[str]) -> float:
    dot = sum(v*b.get(k, 0) for k, v in a.items())
    den = math.sqrt(sum(v*v for v in a.values()) * sum(v*v for v in b.values()))
    return dot/den if den else 0.0


DF = Counter(w for d in DOCS for w in set(words(d.text)))


def lexical(q: str, d: Doc) -> float:
    qc, dc = Counter(words(q)), Counter(words(d.text))
    matched = sum(min(n, dc[w]) * math.log((len(DOCS)+1)/(DF[w]+1)) for w, n in qc.items())
    possible = sum(n * math.log((len(DOCS)+1)/(DF[w]+1)) for w, n in qc.items())
    return matched / possible if possible else 0.0


def rank(query: str, lexical_weight: float) -> list[tuple[str, float]]:
    # Preserve absolute evidence strength. Per-query min/max normalization
    # would force every query's best candidate to 1.0, making abstention on
    # unsupported questions mathematically impossible.
    lex = {d.id: lexical(query, d) for d in DOCS}
    qg = chargrams(query)
    dense = {d.id: cosine(qg, chargrams(d.text)) for d in DOCS}
    rows = [(d.id, lexical_weight*lex[d.id] + (1-lexical_weight)*dense[d.id]) for d in DOCS]
    return sorted(rows, key=lambda x: (-x[1], x[0]))


def score_query(q: Query, rows: list[tuple[str, float]], top_k: int, threshold: float) -> dict:
    predicted = [doc for doc, score in rows[:top_k] if score >= threshold]
    if not q.expected:
        correct = float(not predicted)
        return {"rr": correct, "recall": correct, "all_hit": correct, "abstain": correct, "predicted": predicted}
    # A below-threshold candidate is not actually retrieved.  Score positive
    # cases against the admitted list, not the diagnostic raw ranking.
    ranks = {doc: i+1 for i, doc in enumerate(predicted)}
    hit_ranks = [ranks[e] for e in q.expected if e in ranks]
    recall = len(hit_ranks)/len(q.expected)
    return {"rr": 1/min(hit_ranks) if hit_ranks else 0.0, "recall": recall,
            "all_hit": float(recall == 1.0), "abstain": 0.0, "predicted": predicted}


def evaluate(weight: float, top_k: int, threshold: float, split: str) -> tuple[dict, list[dict]]:
    details=[]
    for q in QUERIES:
        if q.split != split:
            continue
        rows=rank(q.text, weight)
        s=score_query(q, rows, top_k, threshold)
        details.append({"id":q.id,"suite":q.suite,"query":q.text,"expected":list(q.expected),
                        "ranked":[d for d,_ in rows[:top_k]],**s})
    def avg(key, suite=None):
        xs=[r[key] for r in details if suite is None or r["suite"]==suite]
        return sum(xs)/len(xs) if xs else 0.0
    metrics={"mrr":avg("rr"),"recall":avg("recall"),"all_hit":avg("all_hit"),
             "adversarial_abstain":avg("abstain","adversarial")}
    metrics["utility"] = .35*metrics["mrr"] + .4*metrics["recall"] + .25*metrics["adversarial_abstain"] - .008*top_k
    return metrics, details


def svg_curve(rows: list[dict], chosen: dict, path: Path) -> None:
    best={}
    for r in rows:
        w=r["lexical_weight"]
        if w not in best or r["utility"] > best[w]["utility"]: best[w]=r
    pts=sorted(best.values(),key=lambda r:r["lexical_weight"])
    coords=[(60+500*r["lexical_weight"],260-220*max(0,r["utility"])) for r in pts]
    poly=" ".join(f"{x:.1f},{y:.1f}" for x,y in coords)
    cx=60+500*chosen["lexical_weight"]; cy=260-220*max(0,chosen["utility"])
    labels="".join(f'<text x="{x:.1f}" y="285" font-size="10" text-anchor="middle">{r["lexical_weight"]:.1f}</text>' for (x,_),r in zip(coords,pts))
    path.write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" width="640" height="330" viewBox="0 0 640 330">
<rect width="100%" height="100%" fill="white"/><text x="320" y="22" text-anchor="middle" font-family="sans-serif" font-size="16">Calibration utility curve</text>
<line x1="60" y1="40" x2="60" y2="260" stroke="#555"/><line x1="60" y1="260" x2="560" y2="260" stroke="#555"/>
<polyline points="{poly}" fill="none" stroke="#2463eb" stroke-width="3"/><circle cx="{cx:.1f}" cy="{cy:.1f}" r="6" fill="#dc2626"/>
{labels}<text x="310" y="312" text-anchor="middle" font-family="sans-serif" font-size="12">Lexical weight (remainder = semantic character-gram weight)</text>
<text x="18" y="150" transform="rotate(-90 18 150)" text-anchor="middle" font-family="sans-serif" font-size="12">Best utility</text></svg>''')


def main() -> None:
    out=Path(__file__).with_name("multidomain_results"); out.mkdir(exist_ok=True)
    sweep=[]
    for wi in range(11):
        for k in (1,2,3,5,8):
            for ti in range(0,11):
                w, threshold=wi/10, ti/10
                metrics,_=evaluate(w,k,threshold,"cal")
                sweep.append({"lexical_weight":w,"top_k":k,"threshold":threshold,**metrics})
    chosen=max(sweep,key=lambda r:(r["utility"],r["recall"],-r["top_k"],-abs(r["lexical_weight"]-.5)))
    held, details=evaluate(chosen["lexical_weight"],chosen["top_k"],chosen["threshold"],"test")
    with (out/"sweep.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=sweep[0]); w.writeheader(); w.writerows(sweep)
    report={"protocol":{"suites":["clean","cross_domain","adversarial"],"selection_split":"cal","report_split":"test","grid_size":len(sweep)},"chosen":chosen,"held_out":held,"failures":[r for r in details if r["recall"]<1],"details":details}
    (out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    svg_curve(sweep,chosen,out/"curve.svg")
    print(json.dumps(report,indent=2))


if __name__ == "__main__": main()
