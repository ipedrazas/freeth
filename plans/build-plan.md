# freeth — Build Plan

> **Working name:** `freeth` (free-threading guard). Rename before publishing.
> **Audience:** This is a build spec for an agent executor (Claude Code). Work milestone by milestone. Each milestone has acceptance criteria — do not advance until they pass. The ordering is deliberate; in particular, **build the corpus before the detectors** (M1 before M2).

---

## 1. What this tool is (and is not)

`freeth` is a **deterministic static analyzer** for Python source. It scans a codebase and emits structured **findings**: locations that rely on GIL-provided incidental atomicity and may therefore misbehave under the free-threaded build of CPython (`python3.14t`, PEP 703 / PEP 779, officially supported and optional as of Python 3.14).

The product is the **structured finding**, not the terminal UX. Findings are designed to be consumed by a coding agent (Claude Code, Codex) or by CI, and secondarily rendered for a human doing a "what state is this inherited project in?" assessment.

### Core principles (non-negotiable — encode these as invariants, not preferences)

1. **Epistemic honesty.** The static pass produces **candidates**, never verdicts of safety. The tool must never label any location "safe" or "clean." Allowed statuses: `candidate` (static), and later `confirmed` / `not_reproduced` (dynamic). Absence of an observed failure is not evidence of safety.
2. **Determinism.** Same input bytes → byte-identical output. Stable finding IDs, stable ordering. This is a tested property (see M0 acceptance).
3. **The finding schema is the contract.** It is versioned. Reporters are projections of it. Get it right once.
4. **Heuristic, not sound.** We accept false positives and aim for low false negatives on common idioms. We do not attempt whole-program soundness — it is intractable in dynamic Python and not the goal.
5. **No autofix.** The tool raises awareness and emits enough context for an agent to plan and fix. It does not rewrite code.

### Non-goals

- Autofixing or rewriting source.
- Pronouncing code safe / race-free.
- `multiprocessing` (separate memory model — no shared mutable state by default).
- `asyncio` race conditions (cooperative, single-threaded; different failure model). Out of scope for v0.1; may be revisited.
- Races inside C extensions or behind dynamic dispatch / `getattr` / monkeypatching. Document as known blind spots.

---

## 2. Architecture overview

Recipe-based: each detectable pattern is a self-contained bundle of `{ detector, rationale, shared-state requirements, confirmation recipe, remediation hint }`. Adding a pattern = adding one recipe module; nothing else changes.

```
freeth audit <path>  ──>  [ analyzer ]  ──>  Finding[]  ──>  [ reporters ]  ──> sarif | json | report | prompt
                              │
                              ├─ thread_graph   (where do threads start, what's reachable from them)
                              ├─ shared_state   (what crosses a thread boundary / is module-global)
                              └─ patterns/*     (one recipe per pattern; emits candidate findings)
```

The **analyzer** parses with **libcst** (position-preserving CST — we need exact source spans for findings even though we don't autofix). It runs three stages:

1. **`thread_graph`** — identify thread entry points and, best-effort, the functions reachable from them.
2. **`shared_state`** — identify state that is module-global or that escapes into a thread.
3. **`patterns/*`** — each pattern detector matches its syntactic shape *and* consults stages 1–2 to decide whether the accessed state is plausibly shared and whether a lock is in scope.

A finding is emitted only when the syntactic pattern matches **and** the shared-state heuristic says the target plausibly crosses threads. This is what keeps false positives tolerable.

---

## 3. The finding schema (the contract)

```jsonc
{
  "schema_version": "1.0",
  "id": "string — stable hash, see below",
  "pattern_id": "RMW001",                      // see pattern catalog
  "category": "gil-atomicity-reliance",
  "status": "candidate",                        // candidate | confirmed | not_reproduced
  "risk": "high | medium | low",                // derived, see prioritization
  "location": {
    "file": "relative/path.py",
    "start_line": 42, "start_col": 4,
    "end_line": 42, "end_col": 18
  },
  "code_span": "self.counter += 1",
  "assumption": "Read-modify-write on a shared value relies on the GIL keeping load+add+store from interleaving. Under free-threading this is not atomic.",
  "evidence": {
    "shared_scope": "class_attr | module_global | thread_arg | closure_capture",
    "reachable_from_thread": true,
    "lock_in_scope": false,
    "written_elsewhere": true
  },
  "confirmation_recipe": {
    "invariant_kind": "lost_update_counter",    // see recipe catalog
    "suggested_thread_count": 8,
    "suggested_iterations": 100000,
    "environments": ["gil_low_switch", "freethreaded"],
    "notes": "Assert final value == threads * iterations; a short value proves dropped writes."
  },
  "remediation_hint": "Guard the read-modify-write with a threading.Lock, or use itertools/atomic alternative."
}
```

### Stable IDs

`id = short_hash( normalized_relpath + pattern_id + normalized_code_span + occurrence_index )`.
Must be stable across runs and insensitive to unrelated edits elsewhere in the file (do **not** hash absolute line numbers alone — a comment added at the top must not renumber every finding). Include an occurrence index to disambiguate identical spans. This is what lets an agent say "we already triaged `a3f9c1`."

---

## 4. Pattern catalog (v0.1)

Each is one recipe module under `analyzer/patterns/`. Keep the set small and high-signal.

| ID | Pattern | Shape | Confirmation invariant |
|----|---------|-------|------------------------|
| `RMW001` | Read-modify-write on shared state | `x += 1`, `x = x + 1`, `d[k] += 1` where target is module-global or escapes to a thread | `lost_update_counter` |
| `CTA001` | Check-then-act / TOCTOU on shared container | `if k in d: <use d[k]>`, `if k not in d: d[k] = ...` on shared dict/set | `double_act` / `precondition_violated` |
| `LAZY001` | Lazy init / singleton without lock | `if _inst is None: _inst = ...` on shared name, no lock in scope | `double_init` |
| `CACHE001` | Mutable container used as shared cache | shared `dict`/`set`/`list` mutated outside any lock | `lost_update_membership` |
| `LOCK001` | Inconsistent lock discipline | an attribute guarded by `self._lock` in some methods, accessed bare in others | (flag only; invariant is case-specific) |

For each pattern, the recipe module declares: the libcst matcher, the `assumption` text, the `shared_scope` it cares about, the `confirmation_recipe` template, and the `remediation_hint`.

---

## 5. Shared-state & thread-reachability heuristics (the hard part)

This is where most of the engineering judgment lives. Be best-effort and explicit about confidence.

**Thread entry points to detect:**
- `threading.Thread(target=fn, args=...)` and `Thread` subclasses overriding `run`.
- `concurrent.futures.ThreadPoolExecutor().submit(...)` / `.map(...)`.
- `threading.Timer(...)`.

**Reachability:** build a best-effort call graph from each entry point's target callable, following direct calls one or two hops within the module. A function reachable from a thread entry point is `reachable_from_thread = true`. Cross-module resolution can be shallow in v0.1 — record confidence rather than chasing soundness.

**Shared-state candidates (in rough confidence order):**
1. Module-level globals mutated via a `global` statement — high confidence shared.
2. Objects passed as `args`/`kwargs` to a thread target, or captured in a thread-target closure — shared.
3. Class attributes (defined on the class body, not per-instance) — shared if the class/instance is shared; medium confidence.
4. Instance attributes set in `__init__` — only shared if the instance itself escapes to a thread; lower confidence, flag accordingly.

**Lock-in-scope detection:** is the flagged access lexically inside a `with <lock>:` block, or inside a method that acquires `self._lock` around the access? If yes, set `lock_in_scope = true` and **lower the risk** (do not suppress entirely — the lock could be the wrong lock or inconsistently applied; that's exactly `LOCK001`).

---

## 6. Output / reporters

All reporters are pure projections of `Finding[]`.

- **`json`** — raw findings array. The canonical machine contract.
- **`sarif`** — SARIF 2.1.0. The interchange format CI and agents consume natively. Map `risk` to SARIF level, `assumption` to the message, recipe into `properties`.
- **`report`** — human-readable Markdown triage report for the "what's the state of this project?" use case. This is an **inventory and map**, not a flat warning list:
  - Total candidate count, broken down by pattern and by `shared_scope`.
  - **Clustering** by module/area with **blast-radius** sense (shared-cache code > worker callables > single-threaded init paths).
  - **Prioritization** of candidates by risk = f(shared-scope confidence, reachable_from_thread, lock_in_scope, written_elsewhere). Rank candidates by risk; never split into "safe vs unsafe."
- **`prompt`** — generated agent task: wraps the findings + confirmation recipes into a paste-ready instruction for Claude Code / Codex to (a) confirm candidates dynamically and (b) propose a remediation plan for confirmed ones. This is a **thin convenience layer over the findings** — it must carry the structured data, not replace it with prose.

---

## 7. CLI

Mirror a familiar `audit / init / verify` shape.

- `freeth audit <path> [--format json|sarif|report|prompt] [--config freeth.toml]`
  Scan and emit. Default format `report`.
- `freeth init`
  Scaffold `freeth.toml`: enabled patterns, extra thread-entry hints, ignore globs, risk thresholds.
- `freeth verify <finding-id> [--runs N]` **(Phase 2)**
  Dynamic confirmation of a single candidate (see §9). Optional because the agent can orchestrate this from the emitted recipe; build only if there's appetite after the static core lands.

---

## 8. Repository layout

```
freeth/
  pyproject.toml
  src/freeth/
    cli.py
    findings.py            # schema, dataclasses, stable-id hashing, JSON (de)serialization
    analyzer/
      __init__.py
      thread_graph.py
      shared_state.py
      patterns/
        __init__.py        # recipe registry
        rmw.py             # RMW001
        cta.py             # CTA001
        lazy.py            # LAZY001
        cache.py           # CACHE001
        lock_consistency.py# LOCK001
    recipes/
      confirmation.py      # invariant templates referenced by findings
    reporters/
      json_reporter.py
      sarif.py
      report_md.py
      prompt.py
  corpus/
    manifest.toml          # label + pattern + invariant + thread/iter + expected env outcome per case
    racy/
    safe/
    context_dependent/
  tests/
```

---

## 9. Phase 2 — dynamic confirmation (optional, design now / build later)

Confirmation answers "is this candidate a real race?" with **asymmetric** evidence: observing a wrong answer **confirms** the bug; observing nothing does **not** prove safety. Verdicts are `confirmed` or `not_reproduced` (with the run budget shown) — **never** `safe`.

Two mechanisms per case:
- **Invariant** — a checkable wrong-answer detector (e.g. `lost_update_counter`: N threads × M increments on a shared counter, assert final == N×M; a short value is dropped writes).
- **Amplification** — make a rare interleaving near-certain: drive `sys.setswitchinterval` very low, and/or inject a yield (`time.sleep(0)`) inside the compound operation to widen the race window.

Run each case in **two environments** and report which triggered:
1. `gil_low_switch` — normal interpreter, tiny switch interval. Fast first-pass; catches the multi-bytecode (RMW, CTA) cases.
2. `freethreaded` — actual `python3.14t`, where incidental atomicity is genuinely gone. Authoritative environment.

Detect the environment with `sys._is_gil_enabled()`; warn if a C extension silently re-enabled the GIL.

---

## 10. Milestones & acceptance criteria

**M0 — Scaffolding & contract.**
`pyproject.toml`, CLI skeleton, `findings.py` with the schema, stable-id hashing, and JSON serialization. `audit` runs and emits valid (possibly empty) JSON.
*Accept:* schema documented; `audit` on a trivial file returns schema-valid JSON; **running twice on the same input produces byte-identical output** (determinism test).

**M1 — Corpus first.**
15–25 labeled minimal reproducers across the five patterns, each with a safe counterpart, plus a few `context_dependent` cases. `manifest.toml` records label, pattern, invariant, thread/iter counts, and expected outcome per environment.
*Accept:* manifest validates against a schema; every racy case is independently runnable and actually tears under amplification (hand-verified once); every safe case does not.

**M2 — First detectors: RMW001 + CTA001.**
Implement `thread_graph`, `shared_state`, and these two detectors end-to-end.
*Accept:* measured against the corpus — recall ≥ 0.9 on `racy` cases for these two patterns; false-positive rate on `safe` cases reported and reviewed. Findings carry full evidence + recipe.

**M3 — Remaining detectors.** LAZY001, CACHE001, LOCK001.
*Accept:* corpus precision/recall reported per pattern; no regression on M2 numbers.

**M4 — Reporters.** SARIF 2.1.0, the clustering/prioritization Markdown triage report, and prompt generation.
*Accept:* golden-file tests for each reporter; SARIF validates against the 2.1.0 schema; `report` output groups by blast radius and ranks by risk without ever using the word "safe."

**M5 — Dynamic `verify` (optional / Phase 2).** Amplification + invariant runner across both environments, asymmetric verdicts.
*Accept:* every `racy` corpus case reports `confirmed` under `freethreaded`; verdicts are only ever `confirmed` / `not_reproduced`.

---

## 11. Testing strategy

- The **corpus is the detection test suite** — precision/recall is measured against it, and it's the regression gate for every detector change.
- **Unit tests** for `thread_graph` and `shared_state` heuristics in isolation (they're the subtle parts).
- **Golden-file tests** for each reporter's output.
- **Determinism test** (byte-identical re-run) in CI.

---

## 12. Guardrails for the implementing agent

- Never emit "safe" / "clean" / "no issues" for a location. Only `candidate` (static) or `confirmed` / `not_reproduced` (dynamic).
- Keep dynamic confirmation strictly out of the static path; the static analyzer must not execute analyzed code.
- The finding schema is versioned; bump `schema_version` on any breaking change and keep reporters in sync.
- Prefer adding a pattern as a self-contained recipe module over threading special cases through the analyzer.
- Record confidence rather than overclaiming when cross-module resolution is shallow.
