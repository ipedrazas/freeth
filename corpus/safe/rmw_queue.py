"""RMW001 (safe counterpart) — hand off via a thread-safe queue.Queue.

Workers ``put`` results onto a queue instead of mutating shared state; the main
thread drains and sums. ``Queue`` is internally synchronized, so there is no
unguarded read-modify-write to flag.
"""

import queue
import threading

_results: queue.Queue = queue.Queue()


def _worker(iterations):
    local = 0
    for _ in range(iterations):
        local += 1
    _results.put(local)


def reproduce(threads=8, iterations=2000):
    global _results
    _results = queue.Queue()
    ts = [threading.Thread(target=_worker, args=(iterations,)) for _ in range(threads)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    total = 0
    while not _results.empty():
        total += _results.get()
    return total != threads * iterations  # always False
