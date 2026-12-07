import hashlib
import json
from threading import RLock
from cachetools import TTLCache


class ResponseCache:

    def __init__(self, maxsize=1000, ttl=300):
        self.cache = TTLCache(maxsize=maxsize, ttl=ttl)
        self.lock = RLock()
        self.hits = 0
        self.misses = 0

    def make_key(self, endpoint, payload):
        raw_key = json.dumps(
            {
                "endpoint": endpoint,
                "payload": payload
            },
            sort_keys=True
        )

        return hashlib.sha256(
            raw_key.encode("utf-8")
        ).hexdigest()

    def get(self, key):
        with self.lock:
            if key in self.cache:
                self.hits += 1
                return self.cache[key]

            self.misses += 1
            return None

    def set(self, key, value):
        with self.lock:
            self.cache[key] = value

    def stats(self):
        with self.lock:
            total = self.hits + self.misses

            return {
                "cached_responses": len(self.cache),
                "cache_hits": self.hits,
                "cache_misses": self.misses,
                "hit_rate": (
                    self.hits / total if total else 0.0
                )
            }