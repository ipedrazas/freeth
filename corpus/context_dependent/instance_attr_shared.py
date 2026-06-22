"""Context-dependent — RMW on an instance attribute of a shared instance.

shared_scope = instance_attr (lower confidence: an instance attribute is only
shared if the instance itself escapes to a thread). Here it does, so the race is
real and tears under amplification — illustrating why instance_attr candidates
must not be dismissed despite the lower confidence.
"""

import threading
import time

_AMPLIFY = False


class Worker:
    def __init__(self):
        self.count = 0

    def bump(self, iterations):
        for _ in range(iterations):
            if _AMPLIFY:
                tmp = self.count
                time.sleep(0)
                self.count = tmp + 1
            else:
                self.count += 1  # RMW001 (instance_attr)


def reproduce(threads=8, iterations=2000):
    global _AMPLIFY
    shared = Worker()  # one instance shared across all threads
    _AMPLIFY = True
    try:
        ts = [threading.Thread(target=shared.bump, args=(iterations,)) for _ in range(threads)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    finally:
        _AMPLIFY = False
    return shared.count != threads * iterations
