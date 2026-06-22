"""LOCK001 (racy) — inconsistent lock discipline on a shared attribute.

``self.total`` is mutated under ``self._lock`` in ``add_locked`` but accessed
bare in ``add_bare``. The bare path races with the guarded one, defeating the
lock. Flagged on the bare accesses; the right invariant is case-specific.
"""

import threading
import time

_AMPLIFY = False


class Tally:
    def __init__(self):
        self._lock = threading.Lock()
        self.total = 0

    def add_locked(self, n):
        with self._lock:
            tmp = self.total
            if _AMPLIFY:
                time.sleep(0)
            self.total = tmp + n

    def add_bare(self, n):
        tmp = self.total  # LOCK001 (bare read of a lock-guarded attribute)
        if _AMPLIFY:
            time.sleep(0)
        self.total = tmp + n  # LOCK001 (bare write)


def reproduce(threads=8, iterations=2000):
    global _AMPLIFY
    tally = Tally()
    _AMPLIFY = True

    def locked():
        for _ in range(iterations):
            tally.add_locked(1)

    def bare():
        for _ in range(iterations):
            tally.add_bare(1)

    try:
        ts = []
        for i in range(threads):
            ts.append(threading.Thread(target=locked if i % 2 else bare))
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    finally:
        _AMPLIFY = False
    return tally.total != threads * iterations
