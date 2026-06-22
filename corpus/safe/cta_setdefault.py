"""CTA001 (safe counterpart) — atomic dict.setdefault instead of check-then-act.

``setdefault`` performs the membership test and the insert as one operation, so
there is no separate check-then-act window to flag.
"""

import threading

cache = {}


def _worker(keys):
    for k in keys:
        cache.setdefault(k, k * 2)  # atomic; no separate check + act


def reproduce(threads=8, iterations=400):
    global cache
    cache = {}
    keys = list(range(iterations))
    ts = [threading.Thread(target=_worker, args=(keys,)) for _ in range(threads)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    # Every key resolves to one consistent value.
    return any(cache[k] != k * 2 for k in keys)  # always False
