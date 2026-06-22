# freeth — free-threading triage report

Audited: `sample.py`

**2 candidate(s)** found. None are verdicts of safety; each is a location to confirm dynamically.

## Summary

By risk: high: 2, medium: 0, low: 0

| Pattern | Count | Description |
|---------|-------|-------------|
| `CTA001` | 1 | Check-then-act on a shared container relies on the GIL not interleaving the membership test and the dependent action |
| `RMW001` | 1 | Read-modify-write on a shared value relies on the GIL keeping load+op+store from interleaving |

| Shared scope | Count |
|--------------|-------|
| `module_global` | 2 |

## Candidates by module (ranked by blast radius)

### `sample.py`  ·  blast-radius 12

- **`RMW001`** · risk **high** · `47efe138feb3` — line 12:8
  - `counter += 1`
  - scope: `module_global` · reachable_from_thread: true · lock_in_scope: false · written_elsewhere: true
  - Read-modify-write on a shared value relies on the GIL keeping load+op+store from interleaving. Under free-threading this sequence is not atomic, so concurrent updates can be lost.
  - _remediation_: Guard the read-modify-write with a threading.Lock, or use an atomic alternative (e.g. itertools.count(), a queue.Queue, or collections.Counter behind a lock).
- **`CTA001`** · risk **high** · `c4919032b6d6` — line 13:4
  - `if "k" not in cache:
    cache["k"] = n`
  - scope: `module_global` · reachable_from_thread: true · lock_in_scope: false · written_elsewhere: false
  - Check-then-act on a shared container relies on the GIL not interleaving the membership test and the dependent action. Under free-threading another thread can mutate the container between the check and the act (TOCTOU), so the branch precondition no longer holds.
  - _remediation_: Hold a single lock across both the check and the act, or use an atomic primitive (dict.setdefault, dict.pop(k, default), or collections.defaultdict).
