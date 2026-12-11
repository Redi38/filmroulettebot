"""Small in-process containers for state that must not live forever.

Several modules kept a plain ``dict`` plus ad-hoc ``time.monotonic()``
bookkeeping for caches, cooldowns and per-chat state. A plain dict only ever
grows in a long-running process, and the expiry check was re-written by hand
each time. These two classes replace that:

* ``TTLCache`` — entries expire after a time-to-live and the cache is capped.
* ``BoundedDict`` — a dict capped at ``max_entries`` (oldest write evicted),
  for state that has no natural expiry (cooldown timestamps, last picks).

Both are single-process and not thread-safe, which matches how they are used
(one asyncio event loop).
"""
from __future__ import annotations

import time
from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import overload

DEFAULT_MAX_ENTRIES = 5000


class BoundedDict[K: Hashable, V](OrderedDict[K, V]):
    """OrderedDict that evicts the oldest entry once it exceeds max_entries.

    Writing a key (new or existing) makes it the newest, so entries that are
    still being updated are the last to go.
    """

    def __init__(self, max_entries: int = DEFAULT_MAX_ENTRIES) -> None:
        super().__init__()
        self._max_entries = max_entries

    def __setitem__(self, key: K, value: V) -> None:
        super().__setitem__(key, value)
        self.move_to_end(key)
        while len(self) > self._max_entries:
            self.popitem(last=False)


class TTLCache[K: Hashable, V]:
    """Mapping whose entries expire ``ttl`` seconds after they were stored.

    ``None`` is a perfectly valid cached value (e.g. "we looked and found
    nothing"), so ``get`` takes a ``default`` to tell a miss from a stored
    ``None``::

        _MISS = object()
        hit = cache.get(key, _MISS)
        if hit is not _MISS:
            return hit

    ``set`` accepts a per-entry ``ttl`` for callers that keep misses for a
    shorter time than hits. Expired entries are dropped when they are read,
    and the cache never holds more than ``max_entries`` (oldest write out).
    ``clock`` exists so tests can move time without sleeping.
    """

    def __init__(
        self,
        ttl: float,
        max_entries: int = DEFAULT_MAX_ENTRIES,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl
        self._max_entries = max_entries
        self._clock = clock
        self._data: OrderedDict[K, tuple[V, float]] = OrderedDict()

    @overload
    def get(self, key: K) -> V | None: ...
    @overload
    def get[D](self, key: K, default: D) -> V | D: ...
    def get(self, key: K, default: object = None) -> object:
        entry = self._data.get(key)
        if entry is None:
            return default
        value, expires_at = entry
        if self._clock() >= expires_at:
            del self._data[key]
            return default
        return value

    def set(self, key: K, value: V, ttl: float | None = None) -> None:
        expires_at = self._clock() + (self._ttl if ttl is None else ttl)
        self._data[key] = (value, expires_at)
        self._data.move_to_end(key)
        while len(self._data) > self._max_entries:
            self._data.popitem(last=False)

    def pop(self, key: K) -> None:
        self._data.pop(key, None)

    def clear(self) -> None:
        self._data.clear()

    def __len__(self) -> int:
        return len(self._data)
