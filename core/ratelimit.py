"""Small, process-local sliding-window rate limiter."""
from __future__ import annotations

import math
import threading
import time
from collections import deque

_lock = threading.Lock()
_hits: dict[str, deque[float]] = {}
_windows: dict[str, int] = {}
_MAX_TRACKED_KEYS = 10_000


def _prune(now: float) -> None:
    expired = []
    for key, timestamps in _hits.items():
        cutoff = now - _windows[key]
        while timestamps and timestamps[0] <= cutoff:
            timestamps.popleft()
        if not timestamps:
            expired.append(key)
    for key in expired:
        del _hits[key]
        del _windows[key]


def allow(key: str, limit: int, window_sec: int) -> bool:
    """Return whether this request fits the sliding window for the key."""
    if limit <= 0 or window_sec <= 0:
        return False
    now = time.monotonic()
    with _lock:
        _prune(now)
        timestamps = _hits.get(key)
        if timestamps is None:
            # Bound memory even if an attacker sends unlimited distinct keys.
            if len(_hits) >= _MAX_TRACKED_KEYS:
                return False
            timestamps = deque()
            _hits[key] = timestamps
            _windows[key] = window_sec
        if len(timestamps) >= limit:
            return False
        timestamps.append(now)
        return True


def retry_after(key: str, window_sec: int) -> int:
    """Seconds until the oldest hit for the key leaves the sliding window."""
    now = time.monotonic()
    with _lock:
        _prune(now)
        timestamps = _hits.get(key)
        if not timestamps:
            return 1
        return max(1, math.ceil(timestamps[0] + window_sec - now))


def reset() -> None:
    """Clear process-local state, primarily for application restart and tests."""
    with _lock:
        _hits.clear()
        _windows.clear()
