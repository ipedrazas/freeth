"""CACHE001 (racy) — shared module-global set mutated without a lock.

Static shape flagged: ``seen.add(x)`` on a shared set.
"""

import threading
import time

seen = set()
_AMPLIFY = False


def _worker(items):
    for x in items:
        if _AMPLIFY:
            snap = set(seen)
            time.sleep(0)
            snap.add(x)
            seen.clear()
            seen.update(snap)
        else:
            seen.add(x)  # CACHE001


def reproduce(threads=8, iterations=300):
    global seen, _AMPLIFY
    seen = set()
    chunks = [range(i * iterations, (i + 1) * iterations) for i in range(threads)]
    _AMPLIFY = True
    try:
        ts = [threading.Thread(target=_worker, args=(c,)) for c in chunks]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    finally:
        _AMPLIFY = False
    return len(seen) != threads * iterations
