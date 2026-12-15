"""Small in-process containers for state that must not live forever.

Several modules kept a plain ``dict`` plus ad-hoc ``time.monotonic()``
bookkeeping for caches, cooldowns and per-chat state. A plain dict only ever
grows in a long-running process, and the expiry check was re-written by hand
each time. These two classes replace that:

* ``TTLCache`` — entries expire after a time-to-live and the cache is capped.
* ``BoundedDict`` — a dict capped at ``max_entries`` (oldest write evicted),
  for state that has no natural expiry (last picks, per-chat state).
* ``Cooldown`` — a per-key rate limit ("not again for N seconds"), the
  check the roll buttons and the web spin each used to write out by hand.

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


class Cooldown[K: Hashable]:
    """Per-key "not again for ``seconds``" limiter.

    ``acquire(key)`` is the whole interface: it returns ``0.0`` and starts a
    new window when ``key`` is free, or the seconds still left when it is
    not. A refused call never restarts the window, so a burst of taps during
    the cooldown can't keep extending it. A key never seen before is free
    (no dependence on how large the clock's value happens to be).

    The clock is looked up on every call rather than bound at import, so
    ``monkeypatch.setattr(time, "monotonic", ...)`` moves it in tests.
    Memory is capped like a BoundedDict: with more than ``max_entries``
    distinct keys the longest-idle ones are forgotten, which only ever
    makes them free sooner.
    """

    def __init__(
        self,
        seconds: float,
        max_entries: int = DEFAULT_MAX_ENTRIES,
        *,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._seconds = seconds
        self._clock = clock
        self._started: BoundedDict[K, float] = BoundedDict(max_entries)

    def acquire(self, key: K) -> float:
        now = self._clock() if self._clock else time.monotonic()
        started = self._started.get(key)
        if started is not None:
            elapsed = now - started
            if elapsed < self._seconds:
                return self._seconds - elapsed
        self._started[key] = now
        return 0.0

    def clear(self) -> None:
        self._started.clear()

    def __len__(self) -> int:
        return len(self._started)
