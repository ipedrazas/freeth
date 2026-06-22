"""CTA001 (racy) — check-then-act on a shared set (double_act).

Static shape flagged: ``if k not in claimed: ... claimed.add(k)``. Two threads
can both pass the ``not in`` check for the same key and both run the body, so a
key gets claimed twice.
"""

import threading
import time

claimed = set()
results = []
_AMPLIFY = False


def _worker(keys):
    for k in keys:
        if k not in claimed:  # CTA001
            if _AMPLIFY:
                time.sleep(0)
            claimed.add(k)
            results.append(k)


def reproduce(threads=8, iterations=400):
    global claimed, results, _AMPLIFY
    claimed = set()
    results = []
    keys = list(range(iterations))
    _AMPLIFY = True
    try:
        ts = [threading.Thread(target=_worker, args=(keys,)) for _ in range(threads)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    finally:
        _AMPLIFY = False
    # A key claimed more than once proves the check-then-act raced.
    return len(results) != len(set(results))
