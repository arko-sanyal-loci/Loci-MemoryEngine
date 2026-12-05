"""Consent-gated bridge from live turn lifecycle events to the LOCI RAG journal.

The adapter never accepts or stores prompt, completion, transcript, audio, or
video payloads. A trusted local feature extractor supplies categorical values
only when a turn completes; the journal performs final token validation.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
import re
from typing import Any, Protocol


class Journal(Protocol):
    def consent_status(self) -> dict[str, dict[str, Any]]: ...
    def append_features(
        self, scope: str, features: dict[str, str | int | float | bool], *,
        source: str, occurred_at: float | None = None,
        expected_consent_version: int | None = None,
    ) -> dict[str, Any]: ...


@dataclass
class _Turn:
    delta_count: int = 0
    consent_version: int | None = None


class ConversationStreamAdapter:
    """Bounded, serialized (non-reentrant) lifecycle; never retain raw payloads.

    Instantiate separately per trusted owner/context. Scope labels and consent
    versions are not authentication. The journal must recheck current consent at
    append admission. Dedupe/uncertain outcomes are process-local bounded caches,
    not durable exactly-once receipts. Never automatically replay after restart,
    eviction or discard_all; reconcile against authoritative storage first.
    """

    def __init__(self, journal: Journal, *, scope: str = "user", dedupe_limit: int = 4096,
                 max_active_turns: int = 1024):
        if scope not in {"user", "environment"}:
            raise ValueError("scope must be user or environment")
        if type(dedupe_limit) is not int or not 1 <= dedupe_limit <= 65536:
            raise ValueError("dedupe_limit must be an integer within 1..65536")
        if type(max_active_turns) is not int or not 1 <= max_active_turns <= 16384:
            raise ValueError("max_active_turns must be an integer within 1..16384")
        self._journal = journal
        self._scope = scope
        self._active: dict[tuple[str, str], _Turn] = {}
        self._recent_order: deque[tuple[str, str, str]] = deque()
        self._recent: set[tuple[str, str, str]] = set()
        self._dedupe_limit = dedupe_limit
        self._max_active_turns = max_active_turns
        self._uncertain: set[tuple[str, str, str]] = set()

    @staticmethod
    def _identity(event: dict[str, Any]) -> tuple[str, str] | None:
        conversation_id, turn_id = event.get("conversation_id"), event.get("turn_id")
        if not isinstance(conversation_id, str) or not conversation_id or len(conversation_id) > 128:
            return None
        if not isinstance(turn_id, str) or not turn_id or len(turn_id) > 128:
            return None
        return conversation_id, turn_id

    def _remember(self, key: tuple[str, str], event_id: str) -> bool:
        dedupe_key = (key[0], key[1], event_id)
        if dedupe_key in self._recent:
            return False
        self._recent.add(dedupe_key)
        self._recent_order.append(dedupe_key)
        if len(self._recent_order) > self._dedupe_limit:
            expired = self._recent_order.popleft()
            self._recent.discard(expired)
            self._uncertain.discard(expired)
        return True

    def _consent_version(self) -> int | None:
        status = self._journal.consent_status().get(self._scope, {})
        version = status.get("consent_version")
        if status.get("granted") is True and type(version) is int and version > 0:
            return version
        return None

    def accept(self, event: dict[str, Any]) -> dict[str, Any]:
        """Process a lifecycle event. Only completed-turn categories reach LOCI.

        Delta bodies are ignored, even when supplied by the caller. This lets a
        provider adapter forward raw deltas without accidentally journaling them.
        """
        if not isinstance(event, dict):
            return {"status": "ignored"}
        kind = event.get("type")
        key = self._identity(event)
        if key is None or kind not in {"turn_started", "turn_delta", "turn_completed", "turn_cancelled"}:
            return {"status": "ignored"}
        if kind == "turn_started":
            if key in self._active:
                return {"status": "started", "resumed": True}
            if len(self._active) >= self._max_active_turns:
                return {"status": "capacity_exceeded", "journaled": False}
            self._active[key] = _Turn(consent_version=self._consent_version())
            return {"status": "started"}
        if kind == "turn_completed":
            replay_id = event.get("event_id")
            if (isinstance(replay_id, str) and 0 < len(replay_id) <= 128
                    and (key[0], key[1], replay_id) in self._uncertain):
                self._active.pop(key, None)
                return {"status": "write_outcome_unknown", "journaled": None,
                        "requires_reconciliation": True}
        turn = self._active.get(key)
        if turn is None:
            return {"status": "ignored"}
        if kind == "turn_delta":
            turn.delta_count = min(2**31 - 1, turn.delta_count + 1)
            return {"status": "streaming", "delta_count": turn.delta_count}
        self._active.pop(key, None)
        if kind == "turn_cancelled":
            return {"status": "cancelled", "journaled": False}

        event_id = event.get("event_id")
        if not isinstance(event_id, str) or not event_id or len(event_id) > 128:
            return {"status": "ignored", "journaled": False}
        dedupe_key = (key[0], key[1], event_id)
        if not self._remember(key, event_id):
            if dedupe_key in self._uncertain:
                return {"status": "write_outcome_unknown", "journaled": None,
                        "requires_reconciliation": True}
            return {"status": "duplicate", "journaled": False}
        version = self._consent_version()
        if version is None:
            return {"status": "consent_required", "journaled": False}
        if version != turn.consent_version:
            return {"status": "consent_changed", "journaled": False}
        features = event.get("derived_features")
        if not isinstance(features, dict) or not features:
            return {"status": "no_features", "journaled": False}
        occurred_at = event.get("occurred_at")
        if occurred_at is not None:
            try:
                valid_time = type(occurred_at) in (int, float) and math.isfinite(occurred_at)
            except OverflowError:
                valid_time = False
            if not valid_time:
                return {"status": "ignored", "journaled": False}
        try:
            record = self._journal.append_features(
                self._scope, dict(features), source="conversation_stream", occurred_at=occurred_at,
                expected_consent_version=turn.consent_version,
            )
            event_hash = record.get("event_hash") if type(record) is dict else None
            if type(event_hash) is not str or not re.fullmatch(r"[0-9a-f]{64}", event_hash):
                raise ValueError("journal acknowledgment unavailable")
        except Exception:
            # The protocol has no durable transaction ID: a backend can commit
            # then lose its reply. Do not silently retry or claim no write occurred.
            self._uncertain.add(dedupe_key)
            return {"status": "write_outcome_unknown", "journaled": None,
                    "requires_reconciliation": True}
        return {"status": "journaled", "event_hash": event_hash}

    def discard_all(self) -> None:
        """Forget in-flight turn counters and in-process dedupe state."""
        self._active.clear()
        self._recent.clear()
        self._recent_order.clear()
        self._uncertain.clear()
