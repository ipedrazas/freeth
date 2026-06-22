"""LAZY001 (racy) — class singleton via ``cls._instance is None`` without a lock.

Static shape flagged: ``if cls._instance is None: cls._instance = ...`` on a
class attribute. shared_scope = class_attr.
"""

import threading
import time

_AMPLIFY = False


class Service:
    _instance = None
    _constructions = []

    @classmethod
    def get(cls):
        if cls._instance is None:  # LAZY001
            if _AMPLIFY:
                time.sleep(0)
            cls._constructions.append(1)
            cls._instance = object()
        return cls._instance


def reproduce(threads=16, iterations=1):
    global _AMPLIFY
    Service._instance = None
    Service._constructions = []
    _AMPLIFY = True
    try:
        ts = [threading.Thread(target=Service.get) for _ in range(threads)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    finally:
        _AMPLIFY = False
    return len(Service._constructions) > 1
