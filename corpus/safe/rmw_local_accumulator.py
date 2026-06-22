"""RMW001 (safe counterpart) — per-thread local accumulators, no shared state.

Each worker increments a *local* variable and returns it; the totals are summed
after join. No name crosses a thread boundary, so there is nothing to flag.
"""

from concurrent.futures import ThreadPoolExecutor


def _worker(iterations):
    local = 0
    for _ in range(iterations):
        local += 1  # local, not shared
    return local


def reproduce(threads=8, iterations=2000):
    with ThreadPoolExecutor(max_workers=threads) as ex:
        futures = [ex.submit(_worker, iterations) for _ in range(threads)]
        total = sum(f.result() for f in futures)
    return total != threads * iterations  # always False: no race
