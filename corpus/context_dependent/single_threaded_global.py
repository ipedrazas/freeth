"""Context-dependent — the RMW shape on a global, but no threads in the module.

freeth does *not* flag this: the shared-state heuristic only fires when the
module actually touches threads (the join that keeps false positives tolerable).
Cross-module sharing — where a global defined here is mutated by threads started
elsewhere — is a documented v0.1 blind spot.
"""

g = 0


def bump(iterations):
    global g
    for _ in range(iterations):
        g += 1  # RMW shape, but nothing starts a thread here


def reproduce(threads=1, iterations=2000):
    global g
    g = 0
    bump(iterations)  # single-threaded: cannot race
    return g != iterations
