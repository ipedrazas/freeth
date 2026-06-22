"""CACHE001 (racy) — class-attribute dict used as a shared cache, no lock.

Static shape flagged: ``self.cache[k] = v`` where ``cache`` is a class
attribute shared across all instances. shared_scope = class_attr.
"""

import threading
import time

_AMPLIFY = False


class Registry:
    cache = {}

    def put(self, k, v):
        if _AMPLIFY:
            snap = dict(self.cache)
            time.sleep(0)
            snap[k] = v
            self.cache.clear()
            self.cache.update(snap)
        else:
            self.cache[k] = v  # CACHE001


def reproduce(threads=8, iterations=300):
    global _AMPLIFY
    reg = Registry()
    reg.cache = {}
    chunks = [range(i * iterations, (i + 1) * iterations) for i in range(threads)]

    def run(chunk):
        for k in chunk:
            reg.put(k, k)

    _AMPLIFY = True
    try:
        ts = [threading.Thread(target=run, args=(c,)) for c in chunks]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    finally:
        _AMPLIFY = False
    return len(reg.cache) != threads * iterations
