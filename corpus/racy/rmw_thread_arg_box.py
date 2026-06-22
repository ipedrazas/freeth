"""RMW001 (racy) — read-modify-write on a mutable box passed to threads.

Static shape flagged: ``box[0] += 1`` where ``box`` escapes into the thread via
``args=``. shared_scope = thread_arg.
"""

import threading
import time

_AMPLIFY = False


def _worker(box, iterations):
    for _ in range(iterations):
        if _AMPLIFY:
            tmp = box[0]
            time.sleep(0)
            box[0] = tmp + 1
        else:
            box[0] += 1  # RMW001


def reproduce(threads=8, iterations=2000):
    global _AMPLIFY
    box = [0]
    _AMPLIFY = True
    try:
        ts = [
            threading.Thread(target=_worker, args=(box, iterations))
            for _ in range(threads)
        ]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    finally:
        _AMPLIFY = False
    return box[0] != threads * iterations
