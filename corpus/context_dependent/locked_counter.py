"""Context-dependent — a counter consistently guarded by a lock.

freeth still emits an RMW001 candidate here (``lock_in_scope = true``) at
*lowered* risk, because per the guardrails a lock is never grounds to suppress:
it could be the wrong lock or inconsistently applied elsewhere. Dynamically the
lock holds, so the invariant does not tear.
"""

import threading


class LockedCounter:
    def __init__(self):
        self._lock = threading.Lock()
        self.count = 0

    def incr(self):
        with self._lock:
            self.count += 1  # RMW001 (but lock_in_scope -> low risk)


def reproduce(threads=8, iterations=2000):
    counter = LockedCounter()

    def run():
        for _ in range(iterations):
            counter.incr()

    ts = [threading.Thread(target=run) for _ in range(threads)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return counter.count != threads * iterations  # always False: the lock holds
