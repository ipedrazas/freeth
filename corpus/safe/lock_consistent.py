"""LOCK001 (safe counterpart) — consistent lock discipline.

Every access to ``self._data`` is taken under ``self._lock``. There is no bare
access, so there is no inconsistency to flag, and the container mutation happens
under the lock (which CACHE001 does not flag).
"""

import threading


class SafeRegistry:
    def __init__(self):
        self._lock = threading.Lock()
        self._data = {}

    def put(self, k, v):
        with self._lock:
            self._data[k] = v

    def size(self):
        with self._lock:
            return len(self._data)


def reproduce(threads=8, iterations=300):
    reg = SafeRegistry()
    chunks = [range(i * iterations, (i + 1) * iterations) for i in range(threads)]

    def run(chunk):
        for k in chunk:
            reg.put(k, k)

    ts = [threading.Thread(target=run, args=(c,)) for c in chunks]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return reg.size() != threads * iterations  # always False
