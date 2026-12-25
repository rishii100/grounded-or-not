"""Command line: check an answer file against a reference file,
or run the three bundled example cases."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .checker import Report, check

EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"


def _print_report(report: Report) -> None:
    for result in report.results:
        print(f"[{result.verdict.upper()}] {result.claim}")
        if result.evidence:
            print(f'  evidence: "{result.evidence}"')
        print(f"  reason: {result.reason}")
    print(report.summary_line())


def run_examples(examples_dir: Path = EXAMPLES_DIR) -> int:
    failures = 0
    for path in sorted(examples_dir.glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        report = check(case["reference"], case["answer"])
        actual = [r.verdict for r in report.results]
        status = "PASS" if actual == case["expected"] else "FAIL"
        if status == "FAIL":
            failures += 1
        print(f"\n== {case['name']} [{status}] ==")
        print(f"Reference: {case['reference']}")
        print(f"Answer: {case['answer']}")
        _print_report(report)
        if status == "FAIL":
            print(f"  expected verdicts: {case['expected']}")
    print(f"\nExamples: {'all passed' if failures == 0 else f'{failures} failed'}")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="grounded",
        description="Verdict each claim in an AI answer against a reference "
                    "document: supported, contradicted, or unsupported.",
    )
    parser.add_argument("--reference", help="path to the reference document (text)")
    parser.add_argument("--answer", help="path to the AI answer (text)")
    parser.add_argument("--examples", action="store_true",
                        help="run the three bundled example cases")
    parser.add_argument("--json", action="store_true", help="emit JSON")
    args = parser.parse_args(argv)

    if args.examples or not (args.reference and args.answer):
        if not args.examples and (args.reference or args.answer):
            parser.error("--reference and --answer must be given together")
        return run_examples()

    reference = Path(args.reference).read_text(encoding="utf-8")
    answer = Path(args.answer).read_text(encoding="utf-8")
    report = check(reference, answer)
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        _print_report(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
