"""Command-line interface for ImportPulse."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from importpulse import __version__
from importpulse.html_report import render_html_report
from importpulse.profiler import ImportPulseAnalyzer, PulseReport

CYAN = "\033[96m"
YELLOW = "\033[93m"
RED = "\033[91m"
GREEN = "\033[92m"
BOLD = "\033[1m"
RESET = "\033[0m"


def _print_terminal(report: PulseReport) -> None:
    print(f"{BOLD}ImportPulse v{__version__}{RESET} — {report.repo_root}")
    if report.entrypoint:
        b_col = GREEN if report.budget_passed else RED
        print(
            f"Entrypoint: {CYAN}{report.entrypoint}{RESET} | Startup Import Time: {b_col}{BOLD}{report.total_startup_ms:.2f} ms{RESET} "
            f"| Est. Lazy Savings: {GREEN}{report.estimated_lazy_savings_ms:.2f} ms{RESET}\n"
        )

    if report.top_imports:
        print(f"{BOLD}Top Startup Imports:{RESET}")
        for n in report.top_imports[:8]:
            tag = "stdlib" if n.is_stdlib else "ext/local"
            print(f"  {n.cumulative_ms:7.2f} ms  (self {n.self_ms:6.2f} ms)  [{tag:9}]  {n.module}")
        print()

    if report.findings:
        print(f"{BOLD}Audit Findings ({len(report.findings)}):{RESET}")
        for idx, f in enumerate(report.findings, start=1):
            col = RED if f.severity == "HIGH" else YELLOW
            loc = f"{f.file_path}:{f.line_number}" if f.line_number else f.file_path
            print(f"{idx}. {col}[{f.severity}] {f.kind}{RESET} at {BOLD}{loc}{RESET}")
            print(f"   {f.message}")
            if f.recommendation:
                print(f"   Fix: {f.recommendation}")
    else:
        print(f"{GREEN}No unused dependencies or heavy top-level imports flagged.{RESET}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="importpulse",
        description="Startup latency flame-profiler and unused/heavy dependency auditor for Python & Node",
    )
    parser.add_argument("-v", "--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_scan = sub.add_parser("scan", help="Profile import latency and audit Python/Node dependencies")
    p_scan.add_argument("path", nargs="?", default=".", help="Repository path (default: .)")
    p_scan.add_argument("--entry", help="Python module or script path to profile with -X importtime")
    p_scan.add_argument("--heavy-ms", type=float, default=15.0, help="Flag top-level imports >= ms (default: 15)")
    p_scan.add_argument("--budget-ms", type=float, help="Fail CI if startup import time exceeds budget in ms")
    p_scan.add_argument("--html", metavar="FILE", help="Write interactive HTML flame report")
    p_scan.add_argument("--json", action="store_true", help="Emit JSON output")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return 0

    analyzer = ImportPulseAnalyzer(Path(args.path))
    report = analyzer.analyze(
        entrypoint=args.entry,
        heavy_ms=args.heavy_ms,
        budget_ms=args.budget_ms,
    )

    if args.html:
        Path(args.html).write_text(render_html_report(report), encoding="utf-8")

    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        _print_terminal(report)

    if not report.budget_passed:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
