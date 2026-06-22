"""RMW001 (racy) — read-modify-write on a shared dict value.

Static shape flagged: ``tallies[key] += 1`` where ``tallies`` is a module
global. shared_scope = module_global.
"""

import threading
import time

tallies = {"hits": 0}
_AMPLIFY = False


def _worker(iterations):
    global tallies
    for _ in range(iterations):
        if _AMPLIFY:
            tmp = tallies["hits"]
            time.sleep(0)
            tallies["hits"] = tmp + 1
        else:
            tallies["hits"] += 1  # RMW001


def reproduce(threads=8, iterations=2000):
    global tallies, _AMPLIFY
    tallies = {"hits": 0}
    _AMPLIFY = True
    try:
        ts = [threading.Thread(target=_worker, args=(iterations,)) for _ in range(threads)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    finally:
        _AMPLIFY = False
    return tallies["hits"] != threads * iterations
