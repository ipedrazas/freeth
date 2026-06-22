"""LAZY001 (safe counterpart) — eager module-level initialization.

The singleton is built once at import time, so there is no ``is None`` check to
race. Every thread observes the same object.
"""

from concurrent.futures import ThreadPoolExecutor


def _build():
    return object()


INSTANCE = _build()  # initialized eagerly, before any thread starts


def get_instance():
    return INSTANCE


def _probe():
    return id(get_instance())


def reproduce(threads=16, iterations=1):
    with ThreadPoolExecutor(max_workers=threads) as ex:
        futures = [ex.submit(_probe) for _ in range(threads)]
        seen = {f.result() for f in futures}
    return len(seen) != 1  # always False: one shared instance
