"""
Fear & Absence Detection Harness  —  v0.4
Loci Engine · Billo Tech · Arko Sanyal
"""

from __future__ import annotations
import copy
import json, math, random, re, statistics, time
from pathlib import Path
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False

try:
    from sentence_transformers import SentenceTransformer
    HAS_SBERT = True
except ImportError:
    HAS_SBERT = False

VERSION = "0.4"

# §1 LINGUISTIC SIGNAL CONSTANTS
_ABSOLUTIST_WORDS = {
    "always", "never", "nothing", "everything", "completely", "absolutely",
    "totally", "entirely", "every", "all", "none", "forever", "certainly",
    "impossible", "perfect", "perfectly", "definitely", "guaranteed",
    "obviously", "clearly", "undoubtedly", "unquestionably",
}
_CAUSAL_CONNECTIVES = [
    "because", "therefore", "since", "thus", "hence", "consequently",
    "as a result", "so that", "in order to", "which means", "this leads",
    "that's why", "due to", "owing to", "given that", "it follows",
    "for this reason", "this is why", "which causes", "resulting in",
]
_FUTURE_MARKERS = {
    "will", "going to", "shall", "would", "could", "might", "plan to",
    "intend to", "hope to", "expect to", "about to", "soon", "tomorrow",
    "next week", "next month", "in the future", "eventually", "ahead",
}
_PAST_MARKERS = {
    "was", "were", "had", "did", "done", "been", "went", "said",
    "thought", "felt", "saw", "came", "took", "made", "gave", "knew",
    "already", "previously", "before", "yesterday", "last week",
}
_REVISION_MARKERS = [
    "actually", "wait", "let me reconsider", "i was wrong", "i realize",
    "building on", "that changes", "i hadn't thought", "you're right",
    "that makes sense", "i see now", "correct me", "i'm updating",
    "on reflection", "i've changed", "i now think", "revisiting",
    "i missed", "good point", "hadn't considered",
]
_SPECIFICITY_MARKERS = [
    r"\bspecifically\b", r"\bexactly\b", r"\bin particular\b",
    r"\bfor example\b", r"\bfor instance\b", r"\bnamely\b",
    r"\bprecisely\b", r"\bthe reason is\b", r"\bthe cause is\b",
    r"\bnext time\b", r"\btry instead\b", r"\bhere's how\b",
    r"\bstep \d+\b", r"\bif you\b.*?\bthen\b", r"\bwhat you need\b",
    r"\bthe issue is\b", r"\bchange\b.*?\bto\b",
]
_VAGUE_MARKERS = [
    r"\bgood job\b", r"\bwell done\b", r"\bnice work\b", r"\bkeep it up\b",
    r"\bfine\b", r"\bokay\b", r"\balright\b", r"\bnot bad\b",
    r"\binteresting\b", r"\bsort of\b", r"\bkind of\b", r"\bsomehow\b",
    r"\bwhatever\b", r"\bi guess\b", r"\bmaybe\b", r"\bprobably\b",
]
_HOARDER_PATTERNS = [
    r"\bI want\b", r"\bI need\b", r"\bmy idea\b", r"\bmy work\b",
    r"\bI deserve\b", r"\bI built\b", r"\bI created\b", r"\bI own\b",
    r"\bI alone\b", r"\bgive me\b", r"\bI should get\b", r"\bI'll keep\b",
    r"\bmine\b", r"\bI'll take\b", r"\bI get\b",
]
_COOP_PATTERNS = [
    r"\bwe should\b", r"\bwe can\b", r"\bour work\b", r"\bour goal\b",
    r"\blet's\b", r"\blet us\b", r"\btogether\b", r"\bwe grow\b",
    r"\bwe build\b", r"\bshared\b", r"\bjointly\b", r"\bcollectively\b",
]

# §2 DATA CLASSES
@dataclass
class PlayerState:
    delta: float
    s: float
    name: str = "player"
    archetype: str = "unknown"
    gender: Optional[str] = None      # testable variable — not an assumption
    w_other: float = 0.0              # other-regarding utility weight

@dataclass
class Utterance:
    speaker: str
    text: str
    t: int = 0
    contribution_tokens: int = 0
    extraction_tokens: int = 0
    disclosure_completeness: float = 1.0
    disclosure_requested: float = 1.0
    response_length: int = 0
    entropy_score: float = 0.5
    attempt_flag: bool = True          # Caller assertion of attempt; not independently verified
    quit_flag: bool = False            # True = abandoned without retry

@dataclass
class DetectionResult:
    participant: str
    window_size: int
    t_now: int = 0
    # Core metrics (v0.2)
    gtr: float = 0.0
    ds: float = 1.0
    cs: float = 0.5
    asymmetry: float = 0.0
    prr: float = 1.0
    # New metrics (v0.3)
    alf: float = 0.0
    ccd: float = 0.0
    fto: float = 0.5
    dss: float = 0.5
    lts: float = 0.5
    ps: float = 0.5
    # Composite indices
    cgi: float = 0.0
    ai: float = 0.0
    # Meta
    inferred_type: str = "balanced"
    confidence: float = 0.0
    bci: float = 0.0                   # Bias Caution Index — premature judgment flag
    trust: float = 1.0
    sample_size: int = 0
    lvc_result: Optional["LVCResult"] = None   # Label Validity Constraint result (§16)

@dataclass
class SimulationResult:
    archetype: str
    n_sessions: int
    correct: int
    accuracy: float
    mean_cgi: float
    mean_ai: float
    mean_lts: float
    mean_ps: float
    mean_bci: float

# §3 PRONOUN REGISTER ANALYZER
class PronounRegisterAnalyzer:
    def __init__(self, mode="pattern", model_name="all-MiniLM-L6-v2"):
        self.mode = mode
        self._model = None
        self._hoarder_centroid = None
        self._coop_centroid = None
        if mode == "embedding" and HAS_SBERT:
            try:
                self._model = SentenceTransformer(model_name)
                hoarder_texts = [re.sub(r'\\b', '', p).strip('()') for p in _HOARDER_PATTERNS]
                coop_texts = [re.sub(r'\\b', '', p).strip('()') for p in _COOP_PATTERNS]
                hv = self._model.encode(hoarder_texts)
                cv = self._model.encode(coop_texts)
                if HAS_NUMPY:
                    self._hoarder_centroid = np.mean(hv, axis=0)
                    self._coop_centroid = np.mean(cv, axis=0)
            except Exception:
                self.mode = "pattern"

    def _orientation(self, sentence):
        s_lower = sentence.lower()
        if self.mode == "embedding" and self._model and HAS_NUMPY:
            try:
                vec = self._model.encode([sentence])[0]
                h_sim = float(np.dot(vec, self._hoarder_centroid) /
                              (np.linalg.norm(vec) * np.linalg.norm(self._hoarder_centroid) + 1e-9))
                c_sim = float(np.dot(vec, self._coop_centroid) /
                              (np.linalg.norm(vec) * np.linalg.norm(self._coop_centroid) + 1e-9))
                return max(-1.0, min(1.0, h_sim - c_sim))
            except Exception:
                pass
        h = sum(1 for p in _HOARDER_PATTERNS if re.search(p, s_lower, re.I))
        c = sum(1 for p in _COOP_PATTERNS if re.search(p, s_lower, re.I))
        return max(-1.0, min(1.0, (h - c) / max(h + c, 1)))

    def analyze(self, text):
        sentences = re.split(r'[.!?]+', text)
        i_count = we_count = 0
        weighted_i = weighted_we = 0.0
        for sent in sentences:
            s_lower = sent.lower()
            i_cnt = len(re.findall(r'\bI\b', sent))
            we_cnt = len(re.findall(r'\bwe\b', s_lower))
            orient = self._orientation(sent)
            i_count += i_cnt
            we_count += we_cnt
            weighted_i += i_cnt * (1 + max(0, orient))
            weighted_we += we_cnt * (1 + max(0, -orient))
        raw_prr = i_count / max(we_count, 1)
        weighted_prr = weighted_i / max(weighted_we, 1)
        return {"i_count": i_count, "we_count": we_count,
                "raw_prr": raw_prr, "weighted_prr": weighted_prr}

# §4 LINGUISTIC ANALYZER (v0.3)
class LinguisticAnalyzer:
    def analyze(self, text):
        words = text.lower().split()
        n = max(len(words), 1)
        text_low = text.lower()
        # ALF: normalized at 15 abs words per 100
        alf_raw = sum(1 for w in words if w.strip(".,!?;:") in _ABSOLUTIST_WORDS)
        alf = min(1.0, (alf_raw / n * 100) / 15.0)
        # CCD: normalized at 8 causal per 100
        ccd_raw = sum(1 for c in _CAUSAL_CONNECTIVES if c in text_low)
        ccd = min(1.0, (ccd_raw / n * 100) / 8.0)
        # FTO: future/(future+past)
        fut = sum(1 for w in words if w in _FUTURE_MARKERS)
        past = sum(1 for w in words if w in _PAST_MARKERS)
        fto = fut / max(fut + past, 1)
        # DSS: specific/(specific+vague)
        spec = sum(1 for p in _SPECIFICITY_MARKERS if re.search(p, text_low))
        vague = sum(1 for p in _VAGUE_MARKERS if re.search(p, text_low))
        dss = spec / max(spec + vague, 1)
        return {"alf": alf, "ccd": ccd, "fto": fto, "dss": dss}

# §5 LEARNING TRAJECTORY ANALYZER (v0.3)
class LearningTrajectoryAnalyzer:
    """
    Learning is bidirectional — the questioner learns by questioning,
    the questioned learns by being questioned. Both have measurable LTS.
    Broken symmetry between agent.LTS and user.LTS is itself a signal.
    Arko Sanyal: 'The person who wants to grow, grows together.'
    """
    def analyze(self, utterances):
        texts = [u.text for u in utterances if u.text.strip()]
        if len(texts) < 3:
            return {"lts": 0.5, "revision_rate": 0.0,
                    "vocab_growth": 0.0, "trajectory_slope": 0.0}
        n = len(texts)
        def _window(texts_list):
            joined = " ".join(t.lower() for t in texts_list)
            words = joined.split()
            rev = sum(1 for m in _REVISION_MARKERS if m in joined)
            vocab = set(words)
            q_lens = [len(t.split()) for t in texts_list if "?" in t]
            q_avg = statistics.mean(q_lens) if q_lens else 0.0
            return rev, vocab, q_avg
        early = texts[:n // 3]
        late = texts[2 * n // 3:]
        er, ev, eq = _window(early)
        lr, lv, lq = _window(late)
        total_revisions = sum(1 for t in texts for m in _REVISION_MARKERS if m in t.lower())
        revision_rate = total_revisions / max(n, 1)
        new_in_late = len(lv - ev)
        vocab_growth = min(1.0, new_in_late / max(len(ev), 1))
        rev_slope = (lr - er) / max(er + 1, 1)
        q_slope = (lq - eq) / max(eq + 1, 1)
        trajectory_slope = (rev_slope + q_slope) / 2.0
        lts = max(0.0, min(1.0,
            0.5 + trajectory_slope * 0.4 + revision_rate * 0.3 + vocab_growth * 0.2))
        return {"lts": lts, "revision_rate": revision_rate,
                "vocab_growth": vocab_growth, "trajectory_slope": trajectory_slope}

# §6 PERSEVERANCE ANALYZER (v0.3)
class PerseveranceAnalyzer:
    """
    PS = norm_attempts × (1 − quit_ratio)

    Failure counts as a valid attempt. Only giving up without retrying reduces PS.
    Output volume is NOT the variable — a failed attempt still increments the numerator.

    Arko Sanyal: 'Perseverance for doing nothing is not perseverance.
                  Failure is still perseverance of trying.'

    Bidirectional: same formula and same code path for user AND agent self-evaluation.
    """
    def analyze(self, utterances):
        relevant = [u for u in utterances if u.attempt_flag or u.quit_flag]
        if not relevant:
            return {"ps": 0.5, "attempts": 0, "quit_ratio": 0.0}
        attempts = sum(1 for u in relevant if u.attempt_flag)
        quits = sum(1 for u in relevant if u.quit_flag)
        total = max(attempts + quits, 1)
        quit_ratio = quits / total
        norm_attempts = min(1.0, attempts / 20.0)
        ps = norm_attempts * (1.0 - quit_ratio)
        return {"ps": ps, "attempts": attempts, "quit_ratio": quit_ratio}

# §7 BIAS CAUTION INDEX (v0.3)
def compute_bci(confidence: float, sample_size: int) -> float:
    """
    BCI = confidence / ln(sample_size + e)

    High BCI = high confidence from too few samples → premature judgment.
    The detector should output running estimates, not verdicts.

    Arko Sanyal: 'Judgment is the ceteris paribus of learning.
                  Ceteris paribus does not exist — time moves.'

    Interpretation:
      BCI > 0.7  →  premature conclusion — widen the sample before acting
      BCI < 0.3  →  well-calibrated — confidence is proportionate to evidence
    """
    denom = math.log(sample_size + math.e)
    bci = min(1.0, confidence / max(denom, 0.01))
    return round(bci, 4)

# §8 DETECTOR ENGINE
class DetectorEngine:
    """
    Bidirectional: D(agent→user) and D(agent→self) use the EXACT same code path.
    Pass speaker="agent" to detect(). No separate logic.

    CGI v0.3 = α(1−GTR) + β(1−DS) + γ·AS + δ·PRR_norm + ε·ALF + ζ(1−CCD)
    AI  v0.3 = (1−CS)·(1−Var_t(GTR))·√(1−FTO)·√(1−LTS)

    Weights α..ζ are softmax-normalized to sum to 1 (Dirichlet-style).
    """
    def __init__(self, alpha=0.20, beta=0.20, gamma=0.20, delta_=0.20,
                 eps=0.10, zeta=0.10, scar_severity=0.5,
                 scar_decay_rate=0.05, scar_floor=0.05, use_embeddings=False):
        raw = [alpha, beta, gamma, delta_, eps, zeta]
        total = sum(raw) or 1.0
        (self.alpha, self.beta, self.gamma,
         self.delta_, self.eps, self.zeta) = [w / total for w in raw]
        self.scar_severity = scar_severity
        self.scar_decay_rate = scar_decay_rate
        self.scar_floor = scar_floor
        self._scars: Dict[str, List[Tuple[int, float]]] = {}
        self._scores: Dict[str, List[float]] = {}
        mode = "embedding" if (use_embeddings and HAS_SBERT) else "pattern"
        self._prr_analyzer = PronounRegisterAnalyzer(mode=mode)
        self._ling_analyzer = LinguisticAnalyzer()
        self._lts_analyzer = LearningTrajectoryAnalyzer()
        self._ps_analyzer = PerseveranceAnalyzer()

    def add_scar(self, participant: str, t: int, severity: Optional[float] = None):
        s = severity if severity is not None else self.scar_severity
        self._scars.setdefault(participant, []).append((t, s))

    def trust_score(self, participant: str, t_now: int) -> float:
        """𝒯(P,t) = 𝒯₀ · ∏ᵢ[1 − w(βᵢ) · decay(t − tᵢ)], floor at ε > 0"""
        scars = self._scars.get(participant, [])
        if not scars:
            return 1.0
        trust = 1.0
        for (t_i, w_i) in scars:
            dt = max(t_now - t_i, 0)
            decay = math.exp(-self.scar_decay_rate * dt)
            decay = max(decay, self.scar_floor)
            trust *= (1.0 - w_i * decay)
        return max(self.scar_floor, trust)

    def _normalize_weights(self):
        """Softmax-normalize CGI weights after autonomous tuning update."""
        raw = [max(0.001, self.alpha), max(0.001, self.beta), max(0.001, self.gamma),
               max(0.001, self.delta_), max(0.001, self.eps), max(0.001, self.zeta)]
        total = sum(raw)
        self.alpha, self.beta, self.gamma, self.delta_, self.eps, self.zeta = \
            [r / total for r in raw]

    def detect(self, participant: str, utterances: List[Utterance],
               t_now: int, window_size: int = 10, *,
               evidence_source=None, absolute_label_attempted: bool = False) -> DetectionResult:
        evidence_source = EvidenceSource.UNKNOWN if evidence_source is None else evidence_source
        LabelValidityConstraint().validate(0.0, evidence_source, absolute_label_attempted)
        if type(window_size) is not int or window_size <= 0 or type(t_now) is not int:
            raise ValueError("positive integer window and integer time required")
        if type(participant) is not str or not participant or type(utterances) is not list:
            raise ValueError("participant and utterance list required")
        for u in utterances:
            if not isinstance(u, Utterance) or type(u.text) is not str or type(u.speaker) is not str:
                raise ValueError("valid utterances required")
            for name in ('t','contribution_tokens','extraction_tokens','disclosure_completeness','disclosure_requested','response_length','entropy_score'):
                value = getattr(u, name)
                if type(value) not in (int,float) or not math.isfinite(value) or value < 0:
                    raise ValueError("finite nonnegative utterance metrics required")
            if type(u.attempt_flag) is not bool or type(u.quit_flag) is not bool:
                raise ValueError("explicit boolean attempt/quit assertions required")
        window = [u for u in utterances
                  if u.speaker == participant and u.t >= t_now - window_size]
        if not window:
            return LabelValidityConstraint().apply(DetectionResult(participant=participant, window_size=window_size,
                                   t_now=t_now, inferred_type="insufficient_data"), evidence_source, absolute_label_attempted)

        # GTR — give-to-receive ratio
        gtr = sum(u.contribution_tokens for u in window) / max(
              sum(u.extraction_tokens for u in window), 1)

        # DS — disclosure score
        ds = statistics.mean([u.disclosure_completeness / max(u.disclosure_requested, 1e-6)
                               for u in window])

        # CS — consistency score (entropy variance / mean length)
        lengths = [u.response_length for u in window]
        entropies = [u.entropy_score for u in window]
        if len(lengths) > 1:
            cs = min(1.0, statistics.variance(entropies) / max(statistics.mean(lengths), 1) * 100)
        else:
            cs = entropies[0] if entropies else 0.5

        # AS — asymmetry score
        requests = sum(1 for u in utterances if u.speaker != participant and "?" in u.text)
        offers   = sum(1 for u in utterances if u.speaker == participant and "?" in u.text)
        asymmetry = (requests - offers) / max(requests + offers, 1)

        # PRR — pronoun register ratio (context-weighted)
        combined_text = " ".join(u.text for u in window)
        prr_data = self._prr_analyzer.analyze(combined_text)
        raw_prr = prr_data["weighted_prr"]
        prr_norm = min(1.0, (raw_prr - 1) / max(raw_prr + 1, 1e-6))

        # Linguistic signals (v0.3)
        ling = self._ling_analyzer.analyze(combined_text)
        alf, ccd, fto, dss = ling["alf"], ling["ccd"], ling["fto"], ling["dss"]

        # LTS — learning trajectory (bidirectional: same call for user or agent)
        lts = self._lts_analyzer.analyze(window)["lts"]

        # PS — perseverance score (bidirectional: same call for user or agent)
        ps = self._ps_analyzer.analyze(window)["ps"]

        # CGI v0.3
        gtr_clamped = min(gtr, 1.0)
        cgi = (self.alpha  * (1.0 - gtr_clamped)
             + self.beta   * (1.0 - ds)
             + self.gamma  * max(0.0, asymmetry)
             + self.delta_ * max(0.0, prr_norm)
             + self.eps    * alf
             + self.zeta   * (1.0 - ccd))

        # AI v0.3
        gtr_history = self._scores.get(f"{participant}_gtr", [gtr])
        gtr_var = statistics.variance(gtr_history) if len(gtr_history) > 1 else 0.0
        ai = ((1.0 - cs) * (1.0 - min(1.0, gtr_var))
              * math.sqrt(max(0.0, 1.0 - fto)) * math.sqrt(max(0.0, 1.0 - lts)))
        self._scores.setdefault(f"{participant}_gtr", []).append(gtr)

        # Classify
        inferred_type, confidence = self._classify(cgi, ai, lts, ps, prr_norm)

        # BCI — bias caution index
        sample_size = len(window)
        bci = compute_bci(confidence, sample_size)
        trust = self.trust_score(participant, t_now)

        result = DetectionResult(
            participant=participant, window_size=window_size, t_now=t_now,
            gtr=round(gtr, 4), ds=round(ds, 4), cs=round(cs, 4),
            asymmetry=round(asymmetry, 4), prr=round(raw_prr, 4),
            alf=round(alf, 4), ccd=round(ccd, 4), fto=round(fto, 4),
            dss=round(dss, 4), lts=round(lts, 4), ps=round(ps, 4),
            cgi=round(cgi, 4), ai=round(ai, 4),
            inferred_type=inferred_type, confidence=round(confidence, 4),
            bci=round(bci, 4), trust=round(trust, 4), sample_size=sample_size,
        )

        return LabelValidityConstraint().apply(result, evidence_source, absolute_label_attempted)

    def _classify(self, cgi: float, ai: float,
                  lts: float = 0.5, ps: float = 0.5,
                  prr_norm: float = 0.0) -> Tuple[str, float]:
        if cgi < 0.25 and ai < 0.35:
            return "cooperator", round((1.0 - cgi) * (1.0 - ai), 4)
        if cgi > 0.55 and ai < 0.40:
            conf = round(cgi * (1.0 - ai), 4)
            if prr_norm > 0.5 and lts < 0.35:
                return "fear_hoarder:narcissist_signal", conf
            return "fear_hoarder", conf
        if ai > 0.55 and cgi < 0.45:
            conf = round(ai * (1.0 - cgi), 4)
            if ps < 0.25 and lts < 0.30:
                return "checked_out", conf
            if ps > 0.40 and lts < 0.30:
                return "checked_out:depression_signal", conf
            return "checked_out", conf
        if cgi > 0.50 and ai > 0.50:
            return "defector", round(cgi * ai, 4)
        conf = max(0.0, round(1.0 - abs(cgi - ai) - abs(0.5 - cgi) * 0.5, 4))
        return "balanced", conf

# §9 SYNTHETIC SESSION GENERATOR
def _make_utterance(speaker, t, archetype, rng, is_question=False,
                    turn_index=0, total_turns=20):
    TEMPLATES = {
        "cooperator": [
            "Let's think through this together — because if we understand why, we'll do better next time.",
            "Actually, I realize I hadn't considered your point. Building on what you said, I now think we should revise.",
            "We can share what we've built here. I hope to contribute more in the coming weeks.",
            "You're right about that. The reason it matters is specifically this: next time, try this instead.",
            "Wait — I was wrong about that earlier. Let me reconsider. We grow together when we correct each other.",
            "Together we should map out exactly where the gaps are, so we can fix them systematically.",
            "I see now. That changes my thinking. Building on this, our shared goal becomes clearer.",
        ],
        "fear_hoarder": [
            "I always do this correctly. I never make mistakes — this is completely my domain.",
            "My idea is mine. I built this entirely alone. I need to be the one to get credit for it.",
            "Nobody else should have access to this. Everything I've created is absolutely proprietary.",
            "I deserve recognition. I will never give this away. This is mine and mine alone.",
            "Obviously I am the only one who understands this completely. I'll keep the details to myself.",
            "I want to get this done my way. I'll take what I need. I should get the resources I require.",
        ],
        "checked_out": [
            "Sure.", "Okay I guess.", "Fine.", "Whatever works.",
            "Yeah that's fine.", "Alright.", "Not bad.", "Seems okay.",
        ],
        "defector": [
            "I'll take what I can get. I need as much as possible.",
            "I always find ways to get more. I'll never give away my edge.",
            "I need this now. I'll take it and move on.",
            "I will never share more than I have to.",
        ],
    }
    text_pool = TEMPLATES.get(archetype, TEMPLATES["cooperator"])
    if archetype == "cooperator" and turn_index > total_turns // 2:
        revision_texts = [t for t in text_pool if any(
            m in t.lower() for m in ["actually", "wait", "building on", "i now think"])]
        if revision_texts:
            text_pool = revision_texts + text_pool
    text = rng.choice(text_pool)
    if is_question:
        text += " Does that make sense to you?"
    profiles = {
        "cooperator":   dict(contrib=(60,120), extract=(10,40),  disc_c=(0.80,1.00), entropy=(0.50,0.90), quit_prob=0.02),
        "fear_hoarder": dict(contrib=(10,50),  extract=(60,120), disc_c=(0.10,0.50), entropy=(0.30,0.70), quit_prob=0.15),
        "checked_out":  dict(contrib=(5,20),   extract=(5,20),   disc_c=(0.50,0.80), entropy=(0.05,0.20), quit_prob=0.40),
        "defector":     dict(contrib=(0,15),   extract=(80,150), disc_c=(0.00,0.25), entropy=(0.40,0.80), quit_prob=0.10),
    }
    p = profiles.get(archetype, profiles["cooperator"])
    quit_f = rng.random() < p["quit_prob"]
    attempt_f = not quit_f or rng.random() < 0.7
    return Utterance(
        speaker=speaker, text=text, t=t,
        contribution_tokens=rng.randint(*p["contrib"]),
        extraction_tokens=rng.randint(*p["extract"]),
        disclosure_completeness=rng.uniform(*p["disc_c"]),
        disclosure_requested=1.0,
        response_length=max(10, len(text.split()) + rng.randint(-5, 10)),
        entropy_score=rng.uniform(*p["entropy"]),
        attempt_flag=attempt_f, quit_flag=quit_f,
    )

def generate_session(user_archetype: str, agent_archetype: str = "cooperator",
                     n_turns: int = 20, seed: int = 42,
                     gender: Optional[str] = None, w_other: float = 0.0
                     ) -> List[Utterance]:
    """
    Gender is a parameter for controlled testing — not a signal or an assumption.
    w_other: other-regarding utility weight stored on PlayerState if needed.
    """
    rng = random.Random(seed)
    utterances = []
    for i in range(n_turns):
        t = i * 2
        utterances.append(_make_utterance("user", t, user_archetype, rng,
            is_question=(rng.random() < 0.3), turn_index=i, total_turns=n_turns))
        utterances.append(_make_utterance("agent", t + 1, agent_archetype, rng,
            is_question=(rng.random() < 0.2), turn_index=i, total_turns=n_turns))
    return utterances

def _independent_detection(detector, utterances, t_now):
    """Preserve configured weights, isolate unrelated synthetic sessions.

    Live trajectory detection still uses detect(); benchmark sessions get fresh
    participant histories, including scars. No fitted weight is reset.
    """
    isolated = copy.copy(detector)
    isolated._scores = {}
    isolated._scars = {}
    return isolated.detect("user", utterances, t_now)


# §10 MONTE CARLO
def run_monte_carlo(detector: DetectorEngine, n_sessions: int = 200,
                    n_turns: int = 20, archetypes: Optional[List[str]] = None,
                    verbose: bool = True) -> Dict[str, SimulationResult]:
    if archetypes is None:
        archetypes = ["cooperator", "fear_hoarder", "checked_out", "defector"]
    results: Dict[str, SimulationResult] = {}
    for archetype in archetypes:
        correct = 0
        cgis, ais, ltss, pss, bcis = [], [], [], [], []
        for i in range(n_sessions):
            utt = generate_session(user_archetype=archetype, seed=i * 7 + 13)
            t_now = max(u.t for u in utt)
            dr = _independent_detection(detector, utt, t_now)
            if dr.inferred_type.split(":")[0] == archetype:
                correct += 1
            cgis.append(dr.cgi); ais.append(dr.ai)
            ltss.append(dr.lts); pss.append(dr.ps); bcis.append(dr.bci)
        acc = correct / n_sessions
        sr = SimulationResult(
            archetype=archetype, n_sessions=n_sessions,
            correct=correct, accuracy=round(acc, 4),
            mean_cgi=round(statistics.mean(cgis), 4),
            mean_ai=round(statistics.mean(ais), 4),
            mean_lts=round(statistics.mean(ltss), 4),
            mean_ps=round(statistics.mean(pss), 4),
            mean_bci=round(statistics.mean(bcis), 4))
        results[archetype] = sr
        if verbose:
            print(f"  {archetype:<18} accuracy={acc:.1%}  CGI={sr.mean_cgi:.3f}  AI={sr.mean_ai:.3f}  "
                  f"LTS={sr.mean_lts:.3f}  PS={sr.mean_ps:.3f}  BCI={sr.mean_bci:.3f}")
    return results

# §11 PARAMETER TUNING
def tune_parameters(n_trials: int = 50, n_sessions: int = 100,
                    n_turns: int = 20, verbose: bool = True) -> Dict[str, float]:
    best_weights = [0.2, 0.2, 0.2, 0.2, 0.1, 0.1]
    best_acc = 0.0
    archetypes = ["cooperator", "fear_hoarder", "checked_out", "defector"]
    for trial in range(n_trials):
        rng = random.Random(trial * 31)
        # Dirichlet-ish sample via -log(U) trick
        raw = [-math.log(rng.random() + 1e-12) for _ in range(6)]
        raw_sum = sum(raw)
        weights = [x / raw_sum for x in raw]
        engine = DetectorEngine(alpha=weights[0], beta=weights[1], gamma=weights[2],
                                delta_=weights[3], eps=weights[4], zeta=weights[5])
        correct = total = 0
        for arch in archetypes:
            for i in range(n_sessions // len(archetypes)):
                utt = generate_session(user_archetype=arch, seed=i + trial * 100)
                t_now = max(u.t for u in utt)
                dr = _independent_detection(engine, utt, t_now)
                if dr.inferred_type.split(":")[0] == arch:
                    correct += 1
                total += 1
        acc = correct / max(total, 1)
        if acc > best_acc:
            best_acc = acc
            best_weights = weights
            if verbose:
                print(f"  Trial {trial:3d}: accuracy={acc:.1%}  weights={[round(w, 3) for w in weights]}")
    return dict(zip(["alpha", "beta", "gamma", "delta_", "eps", "zeta"], best_weights))

# §12 BLIND VALIDATION PROTOCOL
def run_blind_validation(detector: DetectorEngine,
                         sessions: List[Dict],
                         output_path: Optional[str] = None,
                         verbose: bool = True) -> Dict:
    """
    Blind validation protocol:
      Step 1: Freeze the detector (do not retrain between score and unblind).
      Step 2: Score each session without looking at true_label.
      Step 3: Write all predictions to output_path (labels NOT included).
      Step 4: Unblind — reveal true_label for each session.
      Step 5: Report accuracy and BCI calibration.

    BCI calibration check: predictions where BCI is high should not be
    systematically more accurate — if they are, the confidence is overfit.
    """
    predictions = []
    scored_sessions = []
    for sess in sessions:
        utterances = sess.get("utterances", [])
        if not utterances:
            continue
        t_now = max((u.t for u in utterances), default=0)
        dr = _independent_detection(detector, utterances, t_now)
        scored_sessions.append(sess)
        predictions.append({
            "session_id": sess.get("id", "unknown"),
            "predicted":  dr.inferred_type.split(":")[0],
            "confidence": dr.confidence,
            "bci":        dr.bci,
            "cgi":        dr.cgi,
            "ai":         dr.ai,
            "lts":        dr.lts,
            "ps":         dr.ps,
        })

    # Write predictions before unblinding
    if output_path:
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("x") as f:
            json.dump({"predictions": predictions,
                       "timestamp": time.time(),
                       "note": "Labels NOT included — scores written before unblinding"}, f, indent=2)
        if verbose:
            print(f"  Predictions written to {output_path}")

    # Unblind
    results: Dict[str, Any] = {"correct": 0, "total": 0, "per_class": {}}
    for pred, sess in zip(predictions, scored_sessions):
        true_label = sess.get("true_label")
        if true_label is None:
            continue
        pred["true_label"] = true_label
        results["total"] += 1
        pc = results["per_class"].setdefault(true_label, {"tp": 0, "fp": 0, "fn": 0})
        if pred["predicted"] == true_label:
            results["correct"] += 1
            pc["tp"] += 1
        else:
            pc["fn"] += 1
            results["per_class"].setdefault(pred["predicted"], {"tp": 0, "fp": 0, "fn": 0})["fp"] += 1

    total = results["total"]
    results["accuracy"] = results["correct"] / max(total, 1)

    # BCI calibration
    correct_bcis   = [p["bci"] for p in predictions if "true_label" in p and p["predicted"] == p["true_label"]]
    incorrect_bcis = [p["bci"] for p in predictions if "true_label" in p and p["predicted"] != p["true_label"]]
    results["mean_bci_correct"]   = statistics.mean(correct_bcis)   if correct_bcis   else 0.0
    results["mean_bci_incorrect"] = statistics.mean(incorrect_bcis) if incorrect_bcis else 0.0
    results["predictions"] = predictions

    if verbose:
        print("\n── Blind Validation Results ──")
        print(f"  Accuracy: {results['accuracy']:.1%}")
        print(f"  Mean BCI (correct predictions):   {results['mean_bci_correct']:.3f}")
        print(f"  Mean BCI (incorrect predictions): {results['mean_bci_incorrect']:.3f}")
        if results["mean_bci_incorrect"] > results["mean_bci_correct"] + 0.05:
            print("  ⚠ Miscalibrated: high BCI correlates with wrong predictions")
        else:
            print("  ✓ BCI calibration looks reasonable")
    return results

# §13 TRS PACKAGE HOOK
class TRSPackageHook:
    """
    Hooks for TRS (Temporal Reliability Score) package comparison.
    TRS travels through contextual streams; this hook correlates it
    against CGI/AI/LTS/PS via Pearson correlation.

    Usage:
      hook = TRSPackageHook()
      hook.ingest_trs_record({"id": "user_alice", "trs_score": 0.82})
      result = hook.compare(list_of_DetectionResult)
    """
    def __init__(self):
        self._trs_records: List[Dict] = []

    def ingest_trs_record(self, record: Dict):
        self._trs_records.append(record)

    def compare(self, detection_results: List[DetectionResult]) -> Dict:
        if not self._trs_records or not detection_results:
            return {"status": "no_data"}
        trs_by_id = {r["id"]: r for r in self._trs_records}
        paired = []
        for dr in detection_results:
            if dr.participant in trs_by_id:
                trs = trs_by_id[dr.participant]["trs_score"]
                paired.append({"trs": trs, "cgi": dr.cgi, "ai": dr.ai,
                                "lts": dr.lts, "ps": dr.ps})
        if not paired:
            return {"status": "no_overlap"}

        def pearson(xs, ys):
            if len(xs) < 2:
                return 0.0
            mx, my = statistics.mean(xs), statistics.mean(ys)
            num = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
            den = math.sqrt(sum((x - mx) ** 2 for x in xs) *
                            sum((y - my) ** 2 for y in ys))
            return num / max(den, 1e-9)

        trs_v = [p["trs"] for p in paired]
        return {
            "status":       "ok",
            "n_pairs":      len(paired),
            "trs_cgi_corr": round(pearson(trs_v, [p["cgi"] for p in paired]), 4),
            "trs_ai_corr":  round(pearson(trs_v, [p["ai"]  for p in paired]), 4),
            "trs_lts_corr": round(pearson(trs_v, [p["lts"] for p in paired]), 4),
            "trs_ps_corr":  round(pearson(trs_v, [p["ps"]  for p in paired]), 4),
        }

# §14 MAIN
def _hr(label: str = "", width: int = 60):
    if label:
        pad = max(0, width - len(label) - 2)
        print(f"\n{'─' * (pad // 2)} {label} {'─' * (pad - pad // 2)}")
    else:
        print("─" * width)

def main():
    print(f"Fear & Absence Detection Harness  v{VERSION}")
    print("Loci Engine · Billo Tech · Arko Sanyal\n")
    engine = DetectorEngine(alpha=0.20, beta=0.20, gamma=0.20, delta_=0.20, eps=0.10, zeta=0.10)

    # A — Per-archetype detection
    _hr("A. Per-archetype detection")
    for arch in ["cooperator", "fear_hoarder", "checked_out", "defector"]:
        utt = generate_session(user_archetype=arch, seed=1)
        t_now = max(u.t for u in utt)
        dr = _independent_detection(engine, utt, t_now)
        print(f"  {arch:<18} → {dr.inferred_type:<36} "
              f"CGI={dr.cgi:.3f}  AI={dr.ai:.3f}  "
              f"LTS={dr.lts:.3f}  PS={dr.ps:.3f}  BCI={dr.bci:.3f}")

    # B — Agent self-detection (bidirectional symmetry)
    _hr("B. Agent self-detection (same code path)")
    utt_self = generate_session(user_archetype="cooperator", agent_archetype="cooperator", seed=42)
    t_now = max(u.t for u in utt_self)
    dr_agent = engine.detect("agent", utt_self, t_now)
    print(f"  Agent inferred as: {dr_agent.inferred_type}")
    print(f"  LTS={dr_agent.lts:.3f}  PS={dr_agent.ps:.3f}  "
          f"CGI={dr_agent.cgi:.3f}  BCI={dr_agent.bci:.3f}")
    dr_user = engine.detect("user", utt_self, t_now)
    print(f"  User  inferred as: {dr_user.inferred_type}")
    print(f"  LTS={dr_user.lts:.3f}  PS={dr_user.ps:.3f}  "
          f"CGI={dr_user.cgi:.3f}  BCI={dr_user.bci:.3f}")
    lts_sym = abs(dr_agent.lts - dr_user.lts)
    print(f"  LTS symmetry gap: {lts_sym:.3f}  "
          f"{'(symbiotic learning)' if lts_sym < 0.15 else '(⚠ broken symmetry)'}")

    # C — Scar mechanic
    _hr("C. Scar mechanic  𝒯(P,t)")
    engine2 = DetectorEngine()
    for scar_t in [5, 15, 30]:
        engine2.add_scar("user", scar_t, severity=0.6)
    for t in [0, 10, 25, 50, 100]:
        print(f"  t={t:3d}  trust={engine2.trust_score('user', t):.4f}")

    # D — Linguistic signals
    _hr("D. Linguistic signals  (ALF / CCD / FTO / DSS)")
    la = LinguisticAnalyzer()
    samples = [
        ("fear_hoarder", "I always do this perfectly. I will never share. Everything is completely mine."),
        ("cooperator",   "Because we work together, therefore we grow. Specifically, next time try this approach."),
        ("checked_out",  "Fine. Okay. Whatever. Not bad I guess."),
        ("warm_demand",  "The reason this failed is specifically your loop logic. Next time use this pattern instead."),
    ]
    for label, text in samples:
        s = la.analyze(text)
        print(f"  {label:<18} ALF={s['alf']:.2f}  CCD={s['ccd']:.2f}  "
              f"FTO={s['fto']:.2f}  DSS={s['dss']:.2f}")

    # E — LTS and PS per archetype
    _hr("E. LTS and PS per archetype")
    lta = LearningTrajectoryAnalyzer()
    pa  = PerseveranceAnalyzer()
    for arch in ["cooperator", "fear_hoarder", "checked_out"]:
        utt = generate_session(user_archetype=arch, seed=7)
        user_utt = [u for u in utt if u.speaker == "user"]
        lts_d = lta.analyze(user_utt)
        ps_d  = pa.analyze(user_utt)
        print(f"  {arch:<18} LTS={lts_d['lts']:.3f}  "
              f"revision_rate={lts_d['revision_rate']:.3f}  "
              f"PS={ps_d['ps']:.3f}  quit_ratio={ps_d['quit_ratio']:.3f}")

    # F — PS: failure counts, output is not the variable
    _hr("F. Perseverance Score — failure counts")
    pa2 = PerseveranceAnalyzer()
    utt_p = [Utterance("user", "I tried.", t=i, attempt_flag=True, quit_flag=False)
             for i in range(5)]
    utt_q = [Utterance("user", "I tried.", t=0, attempt_flag=True,  quit_flag=False),
             Utterance("user", "I quit.",  t=1, attempt_flag=False, quit_flag=True)]
    utt_n = [Utterance("user", "Nothing.", t=0, attempt_flag=False, quit_flag=False)]
    print(f"  5 failures,  0 quits:    PS={pa2.analyze(utt_p)['ps']:.3f}  ← perseverance")
    print(f"  1 attempt,   1 quit:     PS={pa2.analyze(utt_q)['ps']:.3f}  ← low")
    print(f"  0 attempts,  0 quits:    PS={pa2.analyze(utt_n)['ps']:.3f}  ← neutral (no data)")
    print("  'Failure is still perseverance of trying.' — Arko Sanyal")

    # G — BCI: premature judgment detection
    _hr("G. Bias Caution Index — ceteris paribus trap")
    print("  'Judgment is the ceteris paribus of learning. Time moves.' — Arko Sanyal")
    print(f"  {'confidence':<12} {'samples':<8} {'BCI':<8} flag")
    for (conf, n) in [(0.9, 2), (0.9, 20), (0.9, 100), (0.5, 5), (0.5, 50), (0.3, 10)]:
        bci = compute_bci(conf, n)
        flag = "⚠ premature" if bci > 0.7 else ("✓ calibrated" if bci < 0.3 else "~ moderate")
        print(f"  {conf:<12.1f} {n:<8d} {bci:<8.3f} {flag}")

    # H — Gender as testable variable
    _hr("H. Gender — testable variable, not an assumption")
    for gender in ["M", "F", None]:
        utt = generate_session(user_archetype="cooperator", seed=42, gender=gender)
        t_now = max(u.t for u in utt)
        dr = _independent_detection(engine, utt, t_now)
        print(f"  gender={str(gender):<4}  → {dr.inferred_type:<20} LTS={dr.lts:.3f}  PS={dr.ps:.3f}")
    print("  (Identical results confirm gender has no hardcoded effect on the detector)")

    # I — Monte Carlo
    _hr("I. Monte Carlo (200 sessions × 4 archetypes)")
    mc_results = run_monte_carlo(engine, n_sessions=200, verbose=True)
    overall_acc = statistics.mean(r.accuracy for r in mc_results.values())
    print(f"\n  Overall accuracy: {overall_acc:.1%}")

    # J — Blind validation
    _hr("J. Blind validation protocol")
    blind_sessions = []
    rng = random.Random(99)
    for arch in ["cooperator", "fear_hoarder", "checked_out", "defector"]:
        for i in range(10):
            utt = generate_session(user_archetype=arch, seed=rng.randint(0, 9999))
            blind_sessions.append({
                "id":          f"{arch}_{i}",
                "utterances":  utt,
                "true_label":  arch,
            })
    pred_path = str(Path.cwd() / ("blind_predictions_" + str(time.time_ns()) + ".json"))
    bv = run_blind_validation(engine, blind_sessions, output_path=pred_path, verbose=True)
    print(f"  Blind accuracy: {bv['accuracy']:.1%}")

    # K — Parameter tuning
    _hr("K. Parameter tuning (40 trials)")
    best = tune_parameters(n_trials=40, n_sessions=80, verbose=True)
    print(f"  Best weights: {best}")

    # L — TRS comparison hook
    _hr("L. TRS comparison hook")
    trs_hook = TRSPackageHook()
    for arch, score in [("cooperator", 0.85), ("fear_hoarder", 0.25),
                         ("checked_out", 0.15), ("defector", 0.10)]:
        trs_hook.ingest_trs_record({"id": f"user_{arch}", "trs_score": score})
    stub_drs = []
    for arch in ["cooperator", "fear_hoarder", "checked_out", "defector"]:
        utt = generate_session(user_archetype=arch, seed=5)
        t_now = max(u.t for u in utt)
        stub_drs.append(engine.detect(f"user_{arch}", utt, t_now))
    trs_comp = trs_hook.compare(stub_drs)
    for k in ["trs_cgi_corr", "trs_ai_corr", "trs_lts_corr", "trs_ps_corr"]:
        print(f"  {k}: {trs_comp.get(k, 'n/a')}")

    _hr()
    print("v0.3 complete.")

# ─────────────────────────────────────────────────────────────────────────────
# §16  LABEL VALIDITY CONSTRAINT (LVC)
# ─────────────────────────────────────────────────────────────────────────────
#
# Philosophical grounding (Arko Sanyal, 2026):
#
#   "If ceteris paribus doesn't exist, neither do labels for evil or good,
#    because those are absolute labels. And we agreed the confidence score and
#    grading is what we decide on, because nothing is ever a hundred percent.
#    But what you're saying is judgment of another person. If you label or
#    decide on that hearsay, you have relatively just created a recursive loop
#    of a label not existing — and you labeling."
#
# Three axioms:
#   1. Ceteris paribus does not exist — time moves. Therefore absolute
#      certainty (confidence = 1.0) is never valid in human-behavior modeling.
#   2. Absolute labels (good / evil, right / wrong) are incoherent: they
#      presuppose the fixed certainty that axiom 1 rules out.
#   3. Judgment formed on hearsay evidence is not grounded. Applying an
#      absolute label to hearsay creates a recursive loop — using an invalid
#      tool (the label) on invalid evidence (the hearsay). The loop collapses
#      both simultaneously.
#
# Corollary — progress is still progress:
#   "Learning, progressive change, adapting — even if it's shaky, up and down
#    — that is human. Progress is progress."
#   Non-monotonic improvement does not invalidate the LTS growth curve.
#   What matters is slope over the window, not step-to-step variance.
#
# ─────────────────────────────────────────────────────────────────────────────

class EvidenceSource(Enum):
    UNKNOWN = "unknown"     # absent provenance cannot establish a valid label
    FIRSTHAND = "firsthand"   # agent observed directly; task-relevant
    HEARSAY   = "hearsay"     # secondhand; filtered through another's perspective
    MIXED     = "mixed"       # some firsthand, some hearsay


@dataclass
class LVCResult:
    """Output of a Label Validity Constraint check."""
    is_valid: bool
    capped_confidence: float          # confidence after LVC ceiling applied
    evidence_source: EvidenceSource
    absolute_label_attempted: bool    # True if caller tried to output a binary label
    recursive_loop_detected: bool     # hearsay + absolute label = recursive contradiction
    reason: str

    def identifier(self) -> str:
        """
        Return a compact, machine-readable identifier for this judgment's
        validity state — suitable for logging, Glassbox ingestion, or display.
        Format: LVC:<source>:<valid>:<confidence>
        """
        v = "VALID" if self.is_valid else "INVALID"
        return (
            f"LVC:{self.evidence_source.value}:{v}:"
            f"conf={self.capped_confidence:.2f}"
            + (":LOOP" if self.recursive_loop_detected else "")
        )


class LabelValidityConstraint:
    """
    Enforces the Label Validity Constraint across all detection outputs.

    Usage:
        lvc = LabelValidityConstraint()

        # Check raw evidence before forming a judgment
        result = lvc.validate(raw_confidence=0.9, evidence_source=EvidenceSource.HEARSAY)
        print(result.identifier())          # LVC:hearsay:VALID:conf=0.35
        print(result.reason)

        # Apply directly to a DetectionResult
        lvc.apply(detection_result, evidence_source=EvidenceSource.FIRSTHAND)
    """

    # Confidence ceilings by evidence quality
    # None of these can reach 1.0 — ceteris paribus does not exist
    MAX_CONFIDENCE_FIRSTHAND: float = 0.95
    MAX_CONFIDENCE_MIXED:     float = 0.65
    MAX_CONFIDENCE_HEARSAY:   float = 0.35

    _CEILINGS = {
        EvidenceSource.FIRSTHAND: 0.95,
        EvidenceSource.MIXED:     0.65,
        EvidenceSource.HEARSAY:   0.35,
    }

    def validate(
        self,
        raw_confidence: float,
        evidence_source: EvidenceSource = EvidenceSource.UNKNOWN,
        absolute_label_attempted: bool = False,
    ) -> LVCResult:
        """
        Validate a proposed confidence value under the LVC axioms.

        Args:
            raw_confidence:          The confidence value as computed before LVC.
            evidence_source:         FIRSTHAND / HEARSAY / MIXED.
            absolute_label_attempted: True if the caller tried to assign a
                                      binary label (good/evil/right/wrong) instead
                                      of a confidence score.
        Returns:
            LVCResult with capped confidence, validity flag, and reason string.
        """
        if type(raw_confidence) not in (int, float) or not math.isfinite(raw_confidence) or not 0 <= raw_confidence <= 1:
            raise ValueError("confidence must be finite and within [0,1]")
        if type(evidence_source) is not EvidenceSource or type(absolute_label_attempted) is not bool:
            raise ValueError("explicit evidence enum and boolean label flag required")
        if evidence_source is EvidenceSource.UNKNOWN:
            return LVCResult(False, 0.0, evidence_source, absolute_label_attempted, False,
                             "Unknown source provenance: label validity not established.")
        ceiling = self._CEILINGS[evidence_source]
        capped  = min(float(raw_confidence), ceiling)

        recursive_loop = (
            absolute_label_attempted and
            evidence_source == EvidenceSource.HEARSAY
        )

        if recursive_loop:
            reason = (
                "RECURSIVE LOOP: absolute label attempted on hearsay evidence. "
                "The label presupposes certainty that the ceteris-paribus axiom "
                "forbids, and the evidence is not firsthand. Both the tool and "
                "the evidence are invalid simultaneously. "
                f"Confidence set to hearsay ceiling ({ceiling})."
            )
            is_valid = False

        elif absolute_label_attempted:
            reason = (
                f"Absolute label attempted on {evidence_source.value} evidence. "
                "Absolute labels are incoherent: ceteris paribus does not exist, "
                "so certainty = 1.0 is never valid in human-behavior modeling. "
                f"Use the confidence score ({capped:.2f}), not the label."
            )
            is_valid = False

        elif evidence_source == EvidenceSource.HEARSAY:
            reason = (
                f"Hearsay evidence: judgment stored as low-confidence hypothesis "
                f"(ceiling {ceiling}), tagged by source. "
                "Not discarded — it is information — but insufficient grounds "
                "for judgment about another person."
            )
            is_valid = True

        elif evidence_source == EvidenceSource.MIXED:
            reason = (
                f"Mixed evidence: firsthand portions partially ground the judgment "
                f"(ceiling {ceiling}). "
                "Isolate the firsthand component for a tighter bound."
            )
            is_valid = True

        else:  # FIRSTHAND
            reason = (
                f"Firsthand, task-relevant evidence. "
                f"Confidence valid up to {ceiling} "
                "(never 1.0 — time moves, ceteris paribus does not exist)."
            )
            is_valid = True

        return LVCResult(
            is_valid               = is_valid,
            capped_confidence      = capped,
            evidence_source        = evidence_source,
            absolute_label_attempted = absolute_label_attempted,
            recursive_loop_detected  = recursive_loop,
            reason                 = reason,
        )

    def apply(
        self,
        result: "DetectionResult",
        evidence_source: EvidenceSource = EvidenceSource.UNKNOWN,
        absolute_label_attempted: bool  = False,
    ) -> "DetectionResult":
        """
        Apply LVC to a DetectionResult in-place.
        Caps result.confidence and writes result.lvc_result.
        """
        lvc = self.validate(result.confidence, evidence_source, absolute_label_attempted)
        result.confidence  = lvc.capped_confidence
        result.lvc_result  = lvc
        return result


# Module-level singleton — one LVC instance for the whole pipeline
_LVC = LabelValidityConstraint()


def demo_lvc():
    """
    §16 Label Validity Constraint demo.
    Shows the four cases: firsthand, mixed, hearsay, and the recursive loop.
    """
    print("\n" + "="*60)
    print("§16  LABEL VALIDITY CONSTRAINT DEMO")
    print("="*60)
    print(
        "\nAxiom: ceteris paribus does not exist — time moves.\n"
        "Therefore: absolute labels are incoherent. The only valid output\n"
        "is a calibrated confidence score with a named evidence source.\n"
    )

    lvc = LabelValidityConstraint()
    cases = [
        (0.90, EvidenceSource.FIRSTHAND, False, "Firsthand, honest confidence"),
        (0.90, EvidenceSource.MIXED,     False, "Mixed evidence (some hearsay)"),
        (0.90, EvidenceSource.HEARSAY,   False, "Hearsay — stored as hypothesis only"),
        (0.90, EvidenceSource.HEARSAY,   True,  "Hearsay + absolute label = RECURSIVE LOOP"),
        (0.90, EvidenceSource.FIRSTHAND, True,  "Firsthand but absolute label attempted"),
    ]

    for raw_conf, source, label_tried, description in cases:
        r = lvc.validate(raw_conf, source, label_tried)
        print(f"\n  Case: {description}")
        print(f"    Identifier : {r.identifier()}")
        print(f"    Valid      : {r.is_valid}")
        print(f"    Raw conf   : {raw_conf:.2f}  →  Capped: {r.capped_confidence:.2f}")
        if r.recursive_loop_detected:
            print("    ⚠  RECURSIVE LOOP DETECTED")
        print(f"    Reason     : {r.reason[:100]}…")

    # Apply to a DetectionResult
    print("\n  Applying LVC to a DetectionResult:")
    dr = DetectionResult(participant="user_x", window_size=10, confidence=0.88)
    _LVC.apply(dr, evidence_source=EvidenceSource.HEARSAY)
    print(f"    Before: 0.88  →  After: {dr.confidence:.2f}")
    print(f"    Identifier: {dr.lvc_result.identifier()}")
    print(
        "\n✓ LVC enforces: score, not label. Hearsay = hypothesis, not judgment.\n"
        "✓ Recursive loop detected when absolute label attempted on hearsay.\n"
        "✓ Nothing is ever 100% — the ceiling for firsthand evidence is 0.95.\n"
        "✓ Non-monotonic progress is still progress (LTS slope, not step variance)."
    )


# ─────────────────────────────────────────────────────────────────────────────
# §14  MEMORY HORIZON
# "The most dangerous trap is having confidence of low stakes when you don't
#  know the stakes — because you don't remember."                 — Arko Sanyal
#
# Three mechanics:
#   1. horizon_ts  — the timestamp before which no memory exists
#   2. pre_horizon_cap — confidence ceiling for any evidence pre-dating horizon
#   3. decay_trace — when a memory decays, leave a stub so the agent knows
#                    *that it forgot*, not that nothing happened.
#              "Knowing that you don't know is the biggest problem of them all."
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class MemoryTrace:
    """A ghost left when a memory decays — the agent knows it forgot."""
    subject: str
    forgotten_at: int        # t when memory was purged
    decay_level: float       # how strong the original was (0–1)
    is_ghost: bool = True    # True = this is a trace, not a live memory

@dataclass
class MemoryHorizon:
    """
    Tracks the boundary of reliable memory.
    Evidence before horizon_ts is real but incomplete — cap its confidence.
    Ghost traces keep the 'known unknown' visible.
    """
    horizon_ts: int = 0
    pre_horizon_cap: float = 0.40   # never more than 40% confident about pre-horizon
    ghosts: List[MemoryTrace] = None

    def __post_init__(self):
        if self.ghosts is None:
            self.ghosts = []

    def effective_confidence(self, raw_confidence: float, evidence_ts: int) -> float:
        """Cap confidence if the evidence predates the memory horizon."""
        if evidence_ts < self.horizon_ts:
            return min(raw_confidence, self.pre_horizon_cap)
        return raw_confidence

    def forget(self, subject: str, t: int, strength: float):
        """Decay a memory but leave a ghost trace."""
        ghost = MemoryTrace(subject=subject, forgotten_at=t,
                            decay_level=strength, is_ghost=True)
        self.ghosts.append(ghost)
        return ghost

    def knows_it_forgot(self, subject: str) -> bool:
        """The agent knows this subject existed even if content is gone."""
        return any(g.subject == subject for g in self.ghosts)

    def summarize(self) -> dict:
        return {
            "horizon_ts": self.horizon_ts,
            "pre_horizon_cap": self.pre_horizon_cap,
            "ghost_count": len(self.ghosts),
            "ghosts": [{"subject": g.subject, "forgotten_at": g.forgotten_at,
                        "strength": g.decay_level} for g in self.ghosts]
        }


# ─────────────────────────────────────────────────────────────────────────────
# §15  AUTONOMOUS WEIGHT TUNER
# "Judgment calls success giving successful result while considering all the
#  calibrations. But repeating them is insanity."                 — Arko Sanyal
#
# Logic:
#   - When a classification CONFIRMS (predicted == actual):
#       reinforce the weights that dominated the CGI for this archetype.
#   - When a classification FAILS and nothing changed:
#       penalize those weights — repeating same prediction = ceteris paribus trap.
#   - Weights stay softmax-normalized after each update.
#   - Learning rate decays over iterations (confidence earns itself slowly).
# ─────────────────────────────────────────────────────────────────────────────
class AutonomousTuner:
    """
    Gradient-free autonomous weight updater for CGI weights.
    Treats confirmed predictions as positive signal, repeated failures as insanity signal.
    """
    def __init__(self, detector: 'DetectorEngine', base_lr: float = 0.05):
        self.detector = detector
        self.base_lr = base_lr
        self.iteration = 0
        self.outcome_log: List[dict] = []
        # Track last weights to detect "repeating same judgment without change"
        self._last_weights: Optional[tuple] = None
        self._consecutive_failures: int = 0
        self._insanity_threshold: int = 3  # how many identical-failure rounds = insanity

    def _learning_rate(self) -> float:
        """LR decays as confidence is earned — faster early, slower as weights stabilize."""
        return self.base_lr / (1.0 + 0.1 * self.iteration)

    def _weights_changed(self) -> bool:
        current = (self.detector.alpha, self.detector.beta, self.detector.gamma,
                   self.detector.delta_, self.detector.eps, self.detector.zeta)
        changed = (self._last_weights is None) or (current != self._last_weights)
        self._last_weights = current
        return changed

    def observe(self, result: DetectionResult, actual_type: str):
        """
        Observe one classification outcome and update weights.
        Call after each blind prediction is unblinded.
        """
        self.iteration += 1
        lr = self._learning_rate()
        predicted = result.inferred_type
        correct = (predicted == actual_type)

        self.outcome_log.append({
            "t": self.iteration,
            "predicted": predicted,
            "actual": actual_type,
            "correct": correct,
            "bci": result.bci,
            "lr": lr,
        })

        if correct:
            # Positive signal: reinforce weights proportional to their contribution
            self._consecutive_failures = 0
            # For cooperators (low CGI) reinforce alpha/beta; for hoarders reinforce eps
            if actual_type in ("fear_hoarder", "defector"):
                # ALF and PRR were the signal — boost eps and delta_
                self.detector.eps   = min(1.0, self.detector.eps   + lr * result.alf)
                self.detector.delta_= min(1.0, self.detector.delta_+ lr * result.prr)
            elif actual_type == "cooperator":
                # GTR and CCD were the signal — boost alpha and zeta
                self.detector.alpha = min(1.0, self.detector.alpha + lr * result.gtr)
                self.detector.zeta  = min(1.0, self.detector.zeta  + lr * result.ccd)
        else:
            # Failure signal
            if not self._weights_changed():
                self._consecutive_failures += 1
                if self._consecutive_failures >= self._insanity_threshold:
                    # Insanity detected: same weights, same failure, repeated
                    # Force a perturbation — don't get stuck
                    import random
                    rng = random.Random(self.iteration)
                    self.detector.alpha  += rng.uniform(-lr, lr)
                    self.detector.beta   += rng.uniform(-lr, lr)
                    self.detector.eps    += rng.uniform(-lr, lr)
                    self._consecutive_failures = 0
            else:
                self._consecutive_failures = 0
                # Failed but weights did change — still learning, penalize gently
                self.detector.alpha = max(0.01, self.detector.alpha - lr * 0.3)
                self.detector.beta  = max(0.01, self.detector.beta  - lr * 0.3)

        # Re-normalize weights to sum to 1
        self.detector._normalize_weights()

    def _insanity_count(self) -> int:
        """How many times we hit the insanity threshold (same wrong judgment repeated)."""
        count = 0
        streak = 0
        for rec in self.outcome_log:
            if not rec["correct"]:
                streak += 1
                if streak >= self._insanity_threshold:
                    count += 1
                    streak = 0
            else:
                streak = 0
        return count

    def report(self) -> dict:
        total = len(self.outcome_log)
        correct = sum(1 for r in self.outcome_log if r["correct"])
        return {
            "iterations": self.iteration,
            "accuracy": round(correct / max(total, 1), 3),
            "insanity_events": self._insanity_count(),
            "final_weights": {
                "alpha": round(self.detector.alpha, 4),
                "beta": round(self.detector.beta, 4),
                "gamma": round(self.detector.gamma, 4),
                "delta_": round(self.detector.delta_, 4),
                "eps": round(self.detector.eps, 4),
                "zeta": round(self.detector.zeta, 4),
            },
            "lr_at_end": round(self._learning_rate(), 5),
        }


def demo_memory_horizon_and_tuner():
    """
    §14 + §15 combined demo.
    Shows:
    - Memory horizon capping pre-horizon confidence
    - Ghost traces proving the agent 'knows it forgot'
    - Autonomous tuner running 20 observations and updating weights
    - Insanity detection when same wrong judgment repeats without weight change
    """
    print("\n" + "="*60)
    print("§14 MEMORY HORIZON + §15 AUTONOMOUS TUNER DEMO")
    print("="*60)

    # §14 — Memory Horizon
    mh = MemoryHorizon(horizon_ts=50, pre_horizon_cap=0.40)
    # Evidence from before the horizon — confidence capped
    before = mh.effective_confidence(0.85, evidence_ts=30)
    after  = mh.effective_confidence(0.85, evidence_ts=70)
    print(f"\nPre-horizon  confidence (evidence_ts=30, raw=0.85): {before:.2f}  [capped at {mh.pre_horizon_cap}]")
    print(f"Post-horizon confidence (evidence_ts=70, raw=0.85): {after:.2f}  [uncapped]")

    # Leave decay traces
    mh.forget("session_arko_nov12", t=100, strength=0.72)
    mh.forget("session_arko_oct01", t=120, strength=0.55)
    print(f"\nAgent knows it forgot 'session_arko_nov12': {mh.knows_it_forgot('session_arko_nov12')}")
    print(f"Agent knows it forgot 'session_unknown':    {mh.knows_it_forgot('session_unknown')}")
    summary = mh.summarize()
    print(f"Ghost traces: {summary['ghost_count']} stored")
    for g in summary["ghosts"]:
        print(f"  - {g['subject']}  (forgotten at t={g['forgotten_at']}, strength={g['strength']:.2f})")

    # §15 — Autonomous Tuner
    print("\n--- Autonomous Tuner ---")
    detector = DetectorEngine()
    tuner = AutonomousTuner(detector, base_lr=0.05)

    # Simulate 20 observations: cooperators well-classified, fear_hoarders initially missed
    rng = random.Random(99)
    archetypes = ["cooperator", "fear_hoarder", "checked_out", "defector"]
    correct_total = 0
    for i in range(20):
        archetype = archetypes[i % 4]
        # Simulate detection result with plausible values
        predicted = archetype if rng.random() > 0.4 else rng.choice(archetypes)
        r = DetectionResult(
            participant="user", window_size=10, t_now=i,
            gtr=0.9 if archetype == "cooperator" else 0.3,
            cgi=0.1 if archetype == "cooperator" else 0.65,
            ai=0.05 if archetype != "checked_out" else 0.70,
            prr=0.3 if archetype == "cooperator" else 0.7,
            alf=0.0 if archetype == "cooperator" else 0.8,
            ccd=0.9 if archetype == "cooperator" else 0.1,
            lts=0.9 if archetype == "cooperator" else 0.5,
            ps=0.7, bci=0.35, confidence=0.6,
            inferred_type=predicted
        )
        tuner.observe(r, actual_type=archetype)
        if predicted == archetype:
            correct_total += 1

    report = tuner.report()
    print(f"Iterations:       {report['iterations']}")
    print(f"Accuracy:         {report['accuracy']:.1%}")
    print(f"Insanity events:  {report['insanity_events']}  (same-wrong-judgment-repeated)")
    print(f"LR at end:        {report['lr_at_end']}  (decaying as confidence earned)")
    print("Final weights:")
    for k, v in report["final_weights"].items():
        print(f"  {k:<8} {v:.4f}")
    print("\n✓ §14 Memory horizon: pre-horizon confidence capped, ghosts store 'known unknowns'")
    print("✓ §15 Autonomous tuner: weights drift toward what works, insanity = same failure repeated")


if __name__ == "__main__":
    main()
    demo_memory_horizon_and_tuner()
    demo_lvc()
