"""CACHE001 (racy) — shared module-global list mutated without a lock.

Static shape flagged: ``log.append(x)`` on a shared list. The amplified path
does a read-copy-republish to lose updates reliably on a GIL build.
"""

import threading
import time

log = []
_AMPLIFY = False


def _worker(items):
    for x in items:
        if _AMPLIFY:
            snapshot = list(log)
            time.sleep(0)
            snapshot.append(x)
            log[:] = snapshot
        else:
            log.append(x)  # CACHE001


def reproduce(threads=8, iterations=300):
    global log, _AMPLIFY
    log = []
    # Disjoint ranges per thread so the expected length is exact.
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
    return len(log) != threads * iterations
