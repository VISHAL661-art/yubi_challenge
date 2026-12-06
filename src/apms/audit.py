from __future__ import annotations
import hashlib
import json
from typing import Any, Dict, List


class AuditLog:
    """Append-only, hash-chained event log (tamper-evident)."""
    GENESIS = "0" * 64

    def __init__(self):
        self.entries: List[Dict[str, Any]] = []

    @staticmethod
    def _h(prev: str, kind: str, payload: Dict[str, Any]) -> str:
        body = json.dumps({"k": kind, "p": payload}, sort_keys=True, default=str)
        return hashlib.sha256((prev + body).encode()).hexdigest()

    @property
    def head(self) -> str:
        return self.entries[-1]["hash"] if self.entries else self.GENESIS

    def add(self, kind: str, payload: Dict[str, Any]) -> str:
        h = self._h(self.head, kind, payload)
        self.entries.append({"kind": kind, "payload": payload, "hash": h})
        return h

    def verify(self) -> bool:
        prev = self.GENESIS
        for e in self.entries:
            if self._h(prev, e["kind"], e["payload"]) != e["hash"]:
                return False
            prev = e["hash"]
        return True
