import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.throttle import MemoryThrottle, RedisThrottle, build_throttle  # noqa: E402


class FakeRedis:
    """Just enough of the Redis client for RedisThrottle."""

    def __init__(self):
        self.data, self.ttl, self.down = {}, {}, False

    def _check(self):
        if self.down:
            raise ConnectionError("redis is down")

    def get(self, key):
        self._check()
        return self.data.get(key)

    def incr(self, key):
        self._check()
        self.data[key] = int(self.data.get(key, 0)) + 1
        return self.data[key]

    def expire(self, key, seconds):
        self._check()
        self.ttl[key] = seconds

    def delete(self, key):
        self._check()
        self.data.pop(key, None)

    def scan_iter(self, match=None):
        self._check()
        prefix = (match or "*").rstrip("*")
        return iter([k for k in list(self.data) if k.startswith(prefix)])

    def ping(self):
        self._check()
        return True


def test_memory_throttle_counts_resets_and_clears():
    t = MemoryThrottle()
    assert t.hit("login:a", 60) == 1 and t.hit("login:a", 60) == 2
    assert t.count("login:a", 60) == 2 and t.count("login:b", 60) == 0
    t.reset("login:a")
    assert t.count("login:a", 60) == 0
    t.hit("x", 60)
    t.clear()
    assert t.count("x", 60) == 0


def test_memory_throttle_forgets_old_events():
    t = MemoryThrottle()
    t._events["k"].extend([0.0, 0.0])  # two events from long ago
    assert t.count("k", 60) == 0


def test_redis_throttle_sets_expiry_once_and_namespaces_keys():
    fake = FakeRedis()
    t = RedisThrottle(client=fake)
    assert t.hit("login:a", 600) == 1 and t.hit("login:a", 600) == 2
    assert fake.ttl == {"applyease:throttle:login:a": 600}
    assert t.count("login:a", 600) == 2
    t.reset("login:a")
    assert t.count("login:a", 600) == 0
    t.hit("ai:1", 60)
    t.clear()
    assert fake.data == {}


def test_redis_outage_falls_back_to_memory_instead_of_failing():
    fake = FakeRedis()
    t = RedisThrottle(client=fake)
    fake.down = True
    assert t.hit("login:a", 600) == 1 and t.hit("login:a", 600) == 2
    assert t.count("login:a", 600) == 2
    assert t.ping() is False


def test_build_throttle_defaults_to_memory():
    assert isinstance(build_throttle(None), MemoryThrottle)
