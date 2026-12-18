"""Rate-limit counters: in memory for one process, or Redis when several API processes share the limits."""
import logging
import time
from collections import defaultdict, deque

logger = logging.getLogger("applyease.throttle")


class MemoryThrottle:
    def __init__(self) -> None:
        self._events: dict[str, deque] = defaultdict(deque)

    def _recent(self, key: str, window: int) -> deque:
        queue = self._events[key]
        now = time.time()
        while queue and now - queue[0] > window:
            queue.popleft()
        return queue

    def count(self, key: str, window: int) -> int:
        return len(self._recent(key, window))

    def hit(self, key: str, window: int) -> int:
        queue = self._recent(key, window)
        queue.append(time.time())
        return len(queue)

    def reset(self, key: str) -> None:
        self._events.pop(key, None)

    def clear(self) -> None:
        self._events.clear()

    def ping(self) -> bool:
        return True


class RedisThrottle:
    """Fixed-window counters in Redis. If Redis is unreachable the call falls back to this process's own memory,
    so a Redis outage weakens limits instead of taking sign-in down."""

    PREFIX = "applyease:throttle:"

    def __init__(self, url: str | None = None, client=None) -> None:
        if client is None:
            import redis  # optional dependency, only needed when REDIS_URL is set

            client = redis.Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5, decode_responses=True)
        self._r = client
        self._fallback = MemoryThrottle()
        self._warned = False

    def _warn(self, exc: Exception) -> None:
        if not self._warned:
            logger.warning("Redis throttle unavailable (%s); using in-memory limits", type(exc).__name__)
            self._warned = True

    def count(self, key: str, window: int) -> int:
        try:
            return int(self._r.get(self.PREFIX + key) or 0)
        except Exception as exc:
            self._warn(exc)
            return self._fallback.count(key, window)

    def hit(self, key: str, window: int) -> int:
        try:
            full = self.PREFIX + key
            n = int(self._r.incr(full))
            if n == 1:
                self._r.expire(full, window)
            return n
        except Exception as exc:
            self._warn(exc)
            return self._fallback.hit(key, window)

    def reset(self, key: str) -> None:
        try:
            self._r.delete(self.PREFIX + key)
        except Exception as exc:
            self._warn(exc)
        self._fallback.reset(key)

    def clear(self) -> None:
        try:
            for key in list(self._r.scan_iter(match=self.PREFIX + "*")):
                self._r.delete(key)
        except Exception as exc:
            self._warn(exc)
        self._fallback.clear()

    def ping(self) -> bool:
        try:
            return bool(self._r.ping())
        except Exception:
            return False


def build_throttle(redis_url: str | None):
    if redis_url:
        try:
            return RedisThrottle(redis_url)
        except ImportError:
            logger.warning("REDIS_URL is set but the redis package is not installed; using in-memory limits")
    return MemoryThrottle()
