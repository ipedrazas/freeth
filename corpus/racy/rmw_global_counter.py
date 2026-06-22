"""RMW001 (racy) — read-modify-write on a module-global counter.

Static shape flagged: ``counter += 1`` inside a thread target, where ``counter``
is a module global. The amplified path widens the load→store window so the race
reproduces on a GIL build too.
"""

import threading
import time

counter = 0
_AMPLIFY = False


def _worker(iterations):
    global counter
    for _ in range(iterations):
        if _AMPLIFY:
            tmp = counter
            time.sleep(0)
            counter = tmp + 1
        else:
            counter += 1  # RMW001


def reproduce(threads=8, iterations=2000):
    """Returns True if a dropped write was observed (race reproduced)."""
    global counter, _AMPLIFY
    counter = 0
    _AMPLIFY = True
    try:
        ts = [threading.Thread(target=_worker, args=(iterations,)) for _ in range(threads)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    finally:
        _AMPLIFY = False
    return counter != threads * iterations
