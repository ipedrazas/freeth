"""LAZY001 (racy) — lazy module-global singleton without a lock.

Static shape flagged: ``if _instance is None: _instance = ...``. Two threads can
both observe ``None`` and both construct, producing duplicate initialization.
"""

import threading
import time

_instance = None
_constructions = []
_AMPLIFY = False


def get_instance():
    global _instance
    if _instance is None:  # LAZY001
        if _AMPLIFY:
            time.sleep(0)
        _constructions.append(1)
        _instance = object()
    return _instance


def reproduce(threads=16, iterations=1):
    global _instance, _constructions, _AMPLIFY
    _instance = None
    _constructions = []
    _AMPLIFY = True
    try:
        ts = [threading.Thread(target=get_instance) for _ in range(threads)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    finally:
        _AMPLIFY = False
    # More than one construction means the init raced.
    return len(_constructions) > 1
