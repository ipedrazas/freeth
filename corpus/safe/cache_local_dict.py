"""CACHE001 (safe counterpart) — per-thread local dicts merged after join.

Each worker builds its own dict and returns it; nothing shared is mutated.
"""

from concurrent.futures import ThreadPoolExecutor


def _worker(keys):
    local = {}
    for k in keys:
        local[k] = k * 2  # local dict, not shared
    return local


def reproduce(threads=8, iterations=300):
    chunks = [range(i * iterations, (i + 1) * iterations) for i in range(threads)]
    merged = {}
    with ThreadPoolExecutor(max_workers=threads) as ex:
        for part in ex.map(_worker, chunks):
            merged.update(part)
    return len(merged) != threads * iterations  # always False
