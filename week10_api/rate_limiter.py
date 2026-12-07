from collections import deque
from threading import Lock
from cachetools import TTLCache
import time


class RateLimiter:

    def __init__(self, limit=10, window=1.0):
        self.limit = limit
        self.window = window

        self.requests = TTLCache(
            maxsize=100000,
            ttl=60
        )

        self.lock = Lock()

    def allow(self, ip_address):

        with self.lock:
            now = time.monotonic()

            history = self.requests.get(
                ip_address, deque()
            )

            while history and now - history[0] >= self.window:
                history.popleft()

            if len(history) >= self.limit:
                return False

            history.append(now)
            self.requests[ip_address] = history

            return True