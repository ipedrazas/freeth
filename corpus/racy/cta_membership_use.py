"""CTA001 (racy) — check-then-act on a shared dict (precondition_violated).

Static shape flagged: ``if k in cache: ... del cache[k]``. Two threads can both
see ``k in cache`` and both try to consume it; the second ``del`` then fails the
precondition the guard appeared to establish.
"""

import threading
import time

cache = {}
_errors = []
_AMPLIFY = False


def _worker(keys):
    for k in keys:
        if k in cache:  # CTA001
            if _AMPLIFY:
                time.sleep(0)
            try:
                _ = cache[k]
                del cache[k]
            except KeyError:
                _errors.append(1)


def reproduce(threads=8, iterations=400):
    global cache, _errors, _AMPLIFY
    cache = {k: k for k in range(iterations)}
    _errors = []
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
    # A KeyError means the precondition `k in cache` no longer held at use time.
    return len(_errors) > 0
