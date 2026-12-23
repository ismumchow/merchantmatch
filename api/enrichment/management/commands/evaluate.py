import json
from pathlib import Path

from django.core.management.base import BaseCommand

from enrichment.matcher import match
from enrichment.normalizer import normalize

CORPUS = Path(__file__).resolve().parents[2] / "fixtures" / "eval_descriptors.json"


def evaluate(cases: list[dict]) -> dict:
    """Run labelled descriptors through normalize + match (no log rows) and score them.

    precision = correct / matched      (of the matches we claimed, how many were right)
    recall    = correct / has_expected (of the merchants we should have found, how many we did)
    """
    matched = correct = has_expected = 0
    failures = []
    for case in cases:
        expected = case["expected"]
        normalized = normalize(case["descriptor"])
        alternates = (f"{normalized.text} {normalized.city}",) if normalized.city else ()
        result = match(normalized.text, alternates=alternates)
        got = result.merchant.slug if result.merchant else None
        if expected is not None:
            has_expected += 1
        if got is not None:
            matched += 1
        if got is not None and got == expected:
            correct += 1
        if got != expected:
            failures.append(
                {
                    "descriptor": case["descriptor"],
                    "normalized": normalized.text,
                    "expected": expected,
                    "got": got,
                    "method": result.method,
                    "confidence": result.confidence,
                    "matched_alias": result.matched_alias,
                }
            )
    return {
        "total": len(cases),
        "null_cases": len(cases) - has_expected,
        "matched": matched,
        "correct": correct,
        "precision": round(correct / matched, 4) if matched else 0.0,
        "recall": round(correct / has_expected, 4) if has_expected else 0.0,
        "false_positives": sum(1 for f in failures if f["got"] is not None),
        "misses": sum(1 for f in failures if f["got"] is None and f["expected"] is not None),
        "failures": failures,
    }


class Command(BaseCommand):
    help = "Score the matcher against the labelled eval corpus."

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true", help="Print a JSON report")

    def handle(self, *args, **options):
        with open(CORPUS, encoding="utf-8") as fh:
            cases = json.load(fh)
        report = evaluate(cases)
        if options["json"]:
            self.stdout.write(json.dumps(report))
            return
        self.stdout.write(
            f"{report['total']} cases ({report['null_cases']} expect no match)\n"
            f"precision {report['precision']:.3f}  recall {report['recall']:.3f}  "
            f"correct {report['correct']}  false positives {report['false_positives']}  "
            f"misses {report['misses']}"
        )
        for f in report["failures"]:
            kind = "FP  " if f["got"] else "MISS"
            self.stdout.write(
                f"  {kind} {f['descriptor']!r} -> {f['normalized']!r}: "
                f"expected {f['expected']}, got {f['got']} "
                f"({f['method']} {f['confidence']:.2f} via {f['matched_alias']})"
            )
