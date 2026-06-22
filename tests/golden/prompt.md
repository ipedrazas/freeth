# Task: confirm and remediate free-threading candidates

`freeth` statically flagged the locations below as relying on GIL-provided incidental atomicity. These are **candidates**, not confirmed races. Do not mark anything "safe".

## Your job

1. For each candidate, build the dynamic confirmation described by its `confirmation_recipe`: run the invariant under N threads × M iterations in the listed environments (`gil_low_switch`, then `freethreaded` / `python3.14t`). Amplify with a tiny `sys.setswitchinterval` and/or a `time.sleep(0)` inside the compound operation.
2. Record the verdict as `confirmed` (you observed the wrong answer) or `not_reproduced` (within the stated run budget) — never `safe`.
3. For `confirmed` candidates, propose a remediation following the hint, and re-run the invariant to show it now holds.

Audited path: `sample.py`  ·  2 candidate(s).

## Candidates (structured)

```json
{
  "candidates": [
    {
      "id": "47efe138feb3",
      "pattern_id": "RMW001",
      "risk": "high",
      "location": {
        "file": "sample.py",
        "start_line": 12,
        "end_line": 12
      },
      "code_span": "counter += 1",
      "assumption": "Read-modify-write on a shared value relies on the GIL keeping load+op+store from interleaving. Under free-threading this sequence is not atomic, so concurrent updates can be lost.",
      "evidence": {
        "shared_scope": "module_global",
        "reachable_from_thread": true,
        "lock_in_scope": false,
        "written_elsewhere": true
      },
      "confirmation_recipe": {
        "invariant_kind": "lost_update_counter",
        "suggested_thread_count": 8,
        "suggested_iterations": 100000,
        "environments": [
          "gil_low_switch",
          "freethreaded"
        ],
        "notes": "N threads each perform M increments on a shared counter. Assert final value == N*M; a short value proves dropped writes."
      },
      "remediation_hint": "Guard the read-modify-write with a threading.Lock, or use an atomic alternative (e.g. itertools.count(), a queue.Queue, or collections.Counter behind a lock)."
    },
    {
      "id": "c4919032b6d6",
      "pattern_id": "CTA001",
      "risk": "high",
      "location": {
        "file": "sample.py",
        "start_line": 13,
        "end_line": 14
      },
      "code_span": "if \"k\" not in cache:\n    cache[\"k\"] = n",
      "assumption": "Check-then-act on a shared container relies on the GIL not interleaving the membership test and the dependent action. Under free-threading another thread can mutate the container between the check and the act (TOCTOU), so the branch precondition no longer holds.",
      "evidence": {
        "shared_scope": "module_global",
        "reachable_from_thread": true,
        "lock_in_scope": false,
        "written_elsewhere": false
      },
      "confirmation_recipe": {
        "invariant_kind": "double_act",
        "suggested_thread_count": 8,
        "suggested_iterations": 50000,
        "environments": [
          "gil_low_switch",
          "freethreaded"
        ],
        "notes": "Many threads run `if k not in d: d[k] = compute()`. Count how many times the body executes for one key; >1 proves the check-then-act raced (the action happened twice)."
      },
      "remediation_hint": "Hold a single lock across both the check and the act, or use an atomic primitive (dict.setdefault, dict.pop(k, default), or collections.defaultdict)."
    }
  ]
}
```
