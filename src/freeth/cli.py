"""freeth CLI — audit / init / verify."""

from __future__ import annotations

import argparse
import fnmatch
import sys
from pathlib import Path

from . import __version__
from .analyzer import analyze_path
from .config import DEFAULT_CONFIG_NAME, DEFAULT_TOML, Config
from .findings import Finding, finalize
from .reporters import FORMATS, render

_RISK_RANK = {"low": 0, "medium": 1, "high": 2}


def _apply_config(findings: list[Finding], config: Config) -> list[Finding]:
    threshold = _RISK_RANK.get(config.risk_threshold, 0)
    return [f for f in findings if _RISK_RANK.get(f.risk, 0) >= threshold]


def _ignored(relpath: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(relpath, pat) for pat in patterns)


def cmd_audit(args: argparse.Namespace) -> int:
    config = Config.load(args.config)
    enabled = config.enabled or None
    findings = analyze_path(args.path, enabled=enabled)
    if config.ignore:
        findings = [f for f in findings if not _ignored(f.location.file, config.ignore)]
    findings = finalize(_apply_config(findings, config))
    sys.stdout.write(render(args.format, findings, root=str(args.path)))
    sys.stdout.write("\n")
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    target = Path(args.directory) / DEFAULT_CONFIG_NAME
    if target.exists() and not args.force:
        sys.stderr.write(f"{target} already exists (use --force to overwrite)\n")
        return 1
    target.write_text(DEFAULT_TOML, encoding="utf-8")
    sys.stdout.write(f"wrote {target}\n")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    from .verify import verify_finding

    findings = analyze_path(args.path)
    match = next((f for f in findings if f.id == args.finding_id), None)
    if match is None:
        sys.stderr.write(
            f"finding {args.finding_id!r} not found in {args.path}. "
            "Run `freeth audit` first to list current finding IDs.\n"
        )
        return 1
    report = verify_finding(match, runs=args.runs)
    sys.stdout.write(report.to_text())
    sys.stdout.write("\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="freeth",
        description="Static analyzer for GIL-atomicity reliance under free-threaded CPython.",
    )
    parser.add_argument("--version", action="version", version=f"freeth {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="scan a path and emit findings")
    p_audit.add_argument("path", help="file or directory to scan")
    p_audit.add_argument(
        "--format", choices=FORMATS, default="report", help="output format (default: report)"
    )
    p_audit.add_argument("--config", help=f"path to {DEFAULT_CONFIG_NAME}")
    p_audit.set_defaults(func=cmd_audit)

    p_init = sub.add_parser("init", help=f"scaffold {DEFAULT_CONFIG_NAME}")
    p_init.add_argument("directory", nargs="?", default=".", help="where to write the config")
    p_init.add_argument("--force", action="store_true", help="overwrite an existing config")
    p_init.set_defaults(func=cmd_init)

    p_verify = sub.add_parser("verify", help="(Phase 2) dynamically confirm a single candidate")
    p_verify.add_argument("finding_id", help="finding id from `freeth audit`")
    p_verify.add_argument("path", help="path that was audited")
    p_verify.add_argument("--runs", type=int, default=1, help="repeat the invariant N times")
    p_verify.set_defaults(func=cmd_verify)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
