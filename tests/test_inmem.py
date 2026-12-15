from app.inmem import BoundedDict, Cooldown, TTLCache


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_ttl_cache_returns_value_until_it_expires():
    clock = FakeClock()
    cache: TTLCache[str, int] = TTLCache(ttl=10, clock=clock)
    cache.set("a", 1)

    clock.now += 9.9
    assert cache.get("a") == 1
    clock.now += 0.1  # exactly at the TTL: expired
    assert cache.get("a") is None
    assert len(cache) == 0  # the expired entry was dropped on read


def test_ttl_cache_distinguishes_cached_none_from_a_miss():
    cache: TTLCache[str, str | None] = TTLCache(ttl=10, clock=FakeClock())
    sentinel = object()
    cache.set("nothing-found", None)

    assert cache.get("nothing-found", sentinel) is None
    assert cache.get("never-stored", sentinel) is sentinel


def test_ttl_cache_per_entry_ttl_overrides_default():
    clock = FakeClock()
    cache: TTLCache[str, str | None] = TTLCache(ttl=100, clock=clock)
    cache.set("hit", "url")
    cache.set("miss", None, ttl=5)

    clock.now += 6
    assert cache.get("hit") == "url"
    assert cache.get("miss", "gone") == "gone"


def test_ttl_cache_overwrite_restarts_the_clock():
    clock = FakeClock()
    cache: TTLCache[str, int] = TTLCache(ttl=10, clock=clock)
    cache.set("a", 1)
    clock.now += 8
    cache.set("a", 2)
    clock.now += 8
    assert cache.get("a") == 2


def test_ttl_cache_evicts_oldest_write_beyond_max_entries():
    cache: TTLCache[str, int] = TTLCache(ttl=10, max_entries=2, clock=FakeClock())
    cache.set("a", 1)
    cache.set("b", 2)
    cache.set("a", 11)  # rewriting makes "a" the newest
    cache.set("c", 3)

    assert cache.get("b") is None
    assert cache.get("a") == 11
    assert cache.get("c") == 3
    assert len(cache) == 2


def test_ttl_cache_pop_and_clear():
    cache: TTLCache[str, int] = TTLCache(ttl=10, clock=FakeClock())
    cache.set("a", 1)
    cache.set("b", 2)
    cache.pop("a")
    cache.pop("missing")  # no error
    assert cache.get("a") is None
    cache.clear()
    assert len(cache) == 0


def test_bounded_dict_evicts_oldest_entry_beyond_capacity():
    d: BoundedDict = BoundedDict(max_entries=3)
    d["a"] = 1
    d["b"] = 2
    d["c"] = 3
    d["d"] = 4  # over capacity -> "a" (oldest) is evicted
    assert list(d.keys()) == ["b", "c", "d"]
    assert "a" not in d


def test_bounded_dict_re_setting_a_key_moves_it_to_the_end():
    d: BoundedDict = BoundedDict(max_entries=3)
    d["a"] = 1
    d["b"] = 2
    d["c"] = 3
    d["a"] = 10  # touching "a" again should protect it from eviction
    d["d"] = 4  # "b" is now the oldest, gets evicted instead of "a"
    assert list(d.keys()) == ["c", "a", "d"]
    assert d["a"] == 10


def test_bounded_dict_never_exceeds_max_entries_under_many_inserts():
    d: BoundedDict = BoundedDict(max_entries=10)
    for i in range(1000):
        d[f"key-{i}"] = i
    assert len(d) == 10
    # only the most recent 10 keys should have survived
    assert list(d.keys()) == [f"key-{i}" for i in range(990, 1000)]




def test_bounded_dict_behaves_like_a_dict():
    d: BoundedDict[int, float] = BoundedDict()
    assert d.get(1, 0.0) == 0.0
    d[1] = 2.5
    assert d.get(1, 0.0) == 2.5
    d.pop(1, None)
    d.clear()
    assert len(d) == 0


class TestCooldown:
    def make(self, seconds=10, **kwargs):
        clock = FakeClock()
        return Cooldown(seconds, clock=clock, **kwargs), clock

    def test_an_unseen_key_is_free_even_at_clock_zero(self):
        cooldown, clock = self.make()
        clock.now = 0.0
        assert cooldown.acquire("a") == 0.0

    def test_a_second_acquire_returns_the_time_left(self):
        cooldown, clock = self.make(10)
        cooldown.acquire("a")
        clock.now += 4
        assert cooldown.acquire("a") == 6

    def test_free_again_exactly_when_the_window_ends(self):
        cooldown, clock = self.make(10)
        cooldown.acquire("a")
        clock.now += 10
        assert cooldown.acquire("a") == 0.0

    def test_a_refused_call_does_not_restart_the_window(self):
        cooldown, clock = self.make(10)
        cooldown.acquire("a")
        clock.now += 9
        assert cooldown.acquire("a") == 1  # refused
        clock.now += 1
        assert cooldown.acquire("a") == 0.0  # 10s after the *first* acquire

    def test_a_granted_call_starts_a_fresh_window(self):
        cooldown, clock = self.make(10)
        cooldown.acquire("a")
        clock.now += 10
        cooldown.acquire("a")
        assert cooldown.acquire("a") == 10

    def test_keys_are_independent(self):
        cooldown, _ = self.make()
        cooldown.acquire("a")
        assert cooldown.acquire("b") == 0.0

    def test_memory_is_capped(self):
        cooldown, clock = self.make(10, max_entries=3)
        for i in range(10):
            clock.now += 1
            cooldown.acquire(i)
        assert len(cooldown) == 3

    def test_a_forgotten_key_is_simply_free(self):
        cooldown, clock = self.make(100, max_entries=1)
        cooldown.acquire("old")
        cooldown.acquire("new")  # evicts "old"
        assert cooldown.acquire("old") == 0.0

    def test_clear_forgets_everything(self):
        cooldown, _ = self.make()
        cooldown.acquire("a")
        cooldown.clear()
        assert len(cooldown) == 0
        assert cooldown.acquire("a") == 0.0

    def test_default_clock_is_looked_up_at_call_time(self, monkeypatch):
        import time

        now = [500.0]
        monkeypatch.setattr(time, "monotonic", lambda: now[0])
        cooldown = Cooldown(10)
        cooldown.acquire("a")
        now[0] += 3
        assert cooldown.acquire("a") == 7
