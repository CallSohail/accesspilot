"""In-memory job store for completed reports.

The MVP keeps finished reports in memory so the user can download them as
JSON or HTML immediately after analyzing, without a database. Reports are
evicted by both age (TTL) and count (LRU cap). This is intentionally
stateless-friendly: restarting the server clears completed jobs.
"""

from __future__ import annotations

import time
from collections import OrderedDict
from typing import Any

from .models import Report

_MAX_JOBS = 200
# Reports older than this are dropped on access/insert.
_DEFAULT_TTL_SECONDS = 3600


class JobStore:
    def __init__(
        self,
        max_jobs: int = _MAX_JOBS,
        ttl_seconds: float = _DEFAULT_TTL_SECONDS,
    ) -> None:
        self._data: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._max = max_jobs
        self._ttl = ttl_seconds

    def add(self, report: Report) -> None:
        self._data[report.report_id] = {
            "report": report,
            "created_at": time.time(),
        }
        self._data.move_to_end(report.report_id)
        self._evict()

    def get(self, report_id: str) -> Report | None:
        item = self._data.get(report_id)
        if item is None:
            return None
        if time.time() - item["created_at"] > self._ttl:
            del self._data[report_id]
            return None
        self._data.move_to_end(report_id)
        return item["report"]

    def _evict(self) -> None:
        # Drop anything past the TTL first (oldest first).
        now = time.time()
        while self._data:
            oldest_id, oldest = next(iter(self._data.items()))
            if now - oldest["created_at"] <= self._ttl:
                break
            self._data.pop(oldest_id)
        # Then enforce the hard count cap.
        while len(self._data) > self._max:
            self._data.popitem(last=False)
