# freeth

> **Working name:** `freeth` (free-threading guard). Rename before publishing.

`freeth` is a **deterministic static analyzer** for Python source. It scans a
codebase and emits structured **findings**: locations that rely on GIL-provided
incidental atomicity and may therefore misbehave under the free-threaded build
of CPython (`python3.14t`, PEP 703 / PEP 779).

The product is the **structured finding**, not the terminal UX. Findings are
designed to be consumed by a coding agent or by CI, and secondarily rendered for
a human doing a "what state is this inherited project in?" assessment.

## Core principles

1. **Epistemic honesty.** The static pass produces *candidates*, never verdicts
   of safety. The tool never labels a location "safe" or "clean".
2. **Determinism.** Same input bytes → byte-identical output.
3. **The finding schema is the contract.** It is versioned.
4. **Heuristic, not sound.** We accept false positives and aim for low false
   negatives on common idioms.
5. **No autofix.** The tool raises awareness; it does not rewrite code.

## Install

```bash
uv sync
```

## Usage

```bash
freeth audit <path> [--format json|sarif|report|prompt] [--config freeth.toml]
freeth init
freeth verify <finding-id> [--runs N]   # Phase 2, dynamic confirmation
```

Default format is `report` (human-readable Markdown triage). `json` is the
canonical machine contract.

## Development

```bash
task install   # sync dev environment
task lint      # ruff
task test      # pytest
task build     # wheel
```

## Pattern catalog (v0.1)

| ID        | Pattern                               |
|-----------|---------------------------------------|
| `RMW001`  | Read-modify-write on shared state     |
| `CTA001`  | Check-then-act / TOCTOU on container  |
| `LAZY001` | Lazy init / singleton without lock    |
| `CACHE001`| Mutable container used as shared cache|
| `LOCK001` | Inconsistent lock discipline          |

## Status

Static core (M0–M4) implemented. Dynamic `verify` (M5) is available as an
optional Phase-2 confirmation runner.
