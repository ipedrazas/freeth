"""Fixture for reporter golden tests. Stable input → stable output."""

import threading

counter = 0
cache = {}


def worker(n):
    global counter
    for _ in range(n):
        counter += 1
    if "k" not in cache:
        cache["k"] = n


def start():
    t = threading.Thread(target=worker, args=(10,))
    t.start()
    t.join()
