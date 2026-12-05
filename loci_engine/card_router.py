#!/usr/bin/env python3
"""
Loci Memory Engine - Category-Adaptive Recall Depth (CARD) Engine
Implements the 4 core archetypes from LongMemEval-500:
1. Information Extraction (K=5, query relevance before staging heat)
2. Knowledge Update (K=3, current revision resolution before ranking)
3. Multi-Session Reasoning (K=10, continuous neighborhood gradient)
4. Temporal Reasoning (K=7, timestamp chronological ordering)
"""

import math
import json
from datetime import datetime, timezone

from loci_engine.semantic_relevance import cosine_similarity, lexical_overlap
from typing import Dict, List, Any, Optional, Callable

from loci_engine.card_categories import classify_query_category

class CardRouter:
    ARCHETYPE_CONFIGS = {
        "information_extraction": {
            "depth_k": 5,
            "strategy": "relevance_first",
            "max_tokens": 180,
        },
        "knowledge_update": {
            "depth_k": 3,
            "strategy": "recency_tiebreak",
            "max_tokens": 120,
        },
        "multi_session_reasoning": {
            "depth_k": 10,
            "strategy": "gradient_conduction",
            "max_tokens": 450,
        },
        "temporal_reasoning": {
            "depth_k": 7,
            "strategy": "temporal_ordered",
            "max_tokens": 280,
        }
    }

    @classmethod
    def classify_archetype(cls, query: str) -> str:
        return classify_query_category(query)

    @classmethod
    def execute_card_retrieval(
        cls,
        query: str,
        candidates: List[Dict[str, Any]],
        active_embedding: Optional[List[float]] = None,
        sigma: float = 0.32,
        *, count_tokens: Optional[Callable[[str], int]] = None
    ) -> Dict[str, Any]:
        # This is a ranker, not an authorization boundary. Candidates must
        # already be eligible for the verified requester and current consent.
        if type(query) is not str or type(candidates) is not list:
            raise ValueError("query string and candidate list required")
        if type(sigma) not in (int, float) or not math.isfinite(sigma) or sigma <= 0:
            raise ValueError("positive finite sigma required")
        if count_tokens is not None and not callable(count_tokens):
            raise TypeError("count_tokens must count the returned context_text")
        def text(item):
            for key in ("canonical_text", "content", "text"):
                if key in item:
                    if type(item[key]) is not str:raise ValueError("text must be a string")
                    return item[key]
            return str(item.get("entity_id", ""))
        def timestamp(item):
            value=item.get("timestamp",item.get("valid_from",item.get("created_at",0)))
            if type(value) in (int,float):
                if not math.isfinite(value):raise ValueError("finite timestamp required")
                return float(value)
            if type(value) is str:
                parsed=datetime.fromisoformat(value.replace("Z","+00:00"))
                if parsed.tzinfo is None:raise ValueError("timestamp timezone required")
                return parsed.astimezone(timezone.utc).timestamp()
            raise ValueError("numeric or timezone-aware timestamp required")
        if active_embedding is not None:cosine_similarity(active_embedding,active_embedding)
        archetype = cls.classify_archetype(query)
        cfg = cls.ARCHETYPE_CONFIGS[archetype]
        depth_k = cfg["depth_k"]

        # 1. Calculate continuous thermal gradient if semantic vector is present
        processed_pool = []
        for cand in candidates:
            if type(cand) is not dict:raise ValueError("candidate dictionaries required")
            item = dict(cand)
            base_temp = item.get("heat", 0.0)
            if type(base_temp) not in (int,float) or not math.isfinite(base_temp) or not 0<=base_temp<=1:
                raise ValueError("finite heat in [0,1] required")
            item["_time"] = timestamp(item)
            lexical = lexical_overlap(query,text(item)+" "+str(item.get("entity_id", "")))
            item["query_relevance"] = lexical
            item["relevance_method"] = "lexical_overlap"
            radiated_heat = 0.0

            cand_vec = item.get("embedding", [])
            if active_embedding is not None and not cand_vec:
                raise ValueError("semantic mode requires every candidate embedding; do not mix index schemes")
            if active_embedding is not None and cand_vec:
                if len(cand_vec)!=len(active_embedding):raise ValueError("embedding dimension mismatch")
                cosine = cosine_similarity(active_embedding,cand_vec)
                cosine_dist = max(0.0, 1.0 - cosine)
                item["query_relevance"] = cosine
                item["relevance_method"] = "cosine"

                # Continuous spatial dispersion
                spread = cosine_dist / sigma
                conduction = math.exp(-0.5 * spread * spread) if spread < 40 else 0.0
                rel_weight = item.get("rel_weight", 1.0)
                if type(rel_weight) not in (int,float) or not math.isfinite(rel_weight) or not 0<=rel_weight<=1:
                    raise ValueError("finite conduction weight in [0,1] required")
                radiated_heat = conduction * rel_weight * 0.85

            item["effective_heat"] = min(1.0, round(base_temp + radiated_heat, 6))
            processed_pool.append(item)

        # Resolve current versions BEFORE relevance/heat. Do not revive an
        # obsolete version merely because the new one is cold or over budget.
        if cfg["strategy"] == "recency_tiebreak":
            versions={};anonymous=[]
            for item in processed_pool:
                entity=item.get("entity_id")
                if entity is None or (type(entity) is str and not entity.strip()):
                    anonymous.append(item);continue
                if type(entity) is not str:raise ValueError("entity identifier must be string")
                key=tuple(item.get(k) for k in ("principal","owner","workspace","scope","namespace"))+(entity,)
                if any(type(v) is not str and v is not None for v in key):raise ValueError("scalar scope labels required")
                old=versions.get(key)
                if old is None or (item["_time"],str(item.get("id",""))) > (old["_time"],str(old.get("id",""))):
                    versions[key]=item
            processed_pool=anonymous+list(versions.values())

        # Confidence is deliberately NOT a heat cutoff. Query relevance must
        # precede staging heat. Positive cosine is a ranking signal, not a
        # calibrated relevance probability or sufficient factual evidence.
        matching=[x for x in processed_pool if x["query_relevance"]>0]
        ranked=sorted(matching,key=lambda x:(x["query_relevance"],x["_time"],x["effective_heat"],str(x.get("id",""))),reverse=True)

        def render(items):
            return json.dumps([{"id":x.get("id"),"text":text(x),"timestamp":x.get("timestamp",x.get("valid_from",x.get("created_at",0)))} for x in items],ensure_ascii=False,separators=(",",":"))
        def measure(value):
            result=count_tokens(value) if count_tokens else len(value.encode("utf-8"))
            if type(result) is not int or result<0:raise ValueError("nonnegative integer context count required")
            return result
        # Byte fallback is an explicit guard, not a tokenizer claim. Callers
        # need the exact model counter for actual token-budget admission.
        context_budget=cfg["max_tokens"] if count_tokens else 4*cfg["max_tokens"]
        selected=[];omitted=[]
        for item in ranked:
            proposed=selected+[item]
            if cfg["strategy"] == "temporal_ordered":proposed.sort(key=lambda x:x["_time"])
            if measure(render(proposed))<=context_budget:selected=proposed
            else:omitted.append(item.get("id"))
            if len(selected)>=depth_k:break
        for item in processed_pool:item.pop("_time",None)
        context=render(selected)
        return {
            "query": query,
            "archetype": archetype,
            "depth_k": depth_k,
            "token_budget": cfg["max_tokens"],
            "budget_unit": "tokens" if count_tokens else "utf8_bytes",
            "context_budget": context_budget,
            "token_budget_enforced": count_tokens is not None,
            "context_used": measure(context),
            "context_text": context,
            "budget_omitted_ids": omitted,
            "selected_items": selected,
        }
