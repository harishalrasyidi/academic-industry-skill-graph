"""Held-out evaluation harness for the intent classifier.

Loads `tests/intent_eval.yaml` (utterances NOT copied from catalog paraphrases)
and reports top-1 / top-3 accuracy, out-of-scope rejection, and a confusion
matrix. Used by `tests/test_intent_eval.py` (CI gate) and
`scripts/intent_eval_report.py` (human-readable report).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from app.services.catalog_loader import CQCatalog, load_catalog
from app.services.entity_extractor import EntityExtractor
from app.services.intent_classifier import RuleBasedClassifier

EVAL_PATH = Path(__file__).resolve().parent.parent.parent / "tests" / "intent_eval.yaml"


@dataclass
class EvalResult:
    total: int
    top1_correct: int
    top3_correct: int
    oos_total: int
    oos_rejected: int
    confusion: Counter = field(default_factory=Counter)
    misses: list[tuple[str, str, str]] = field(default_factory=list)  # (text, expected, top1)

    @property
    def top1_accuracy(self) -> float:
        return self.top1_correct / self.total if self.total else 0.0

    @property
    def top3_accuracy(self) -> float:
        return self.top3_correct / self.total if self.total else 0.0

    @property
    def oos_rejection_rate(self) -> float:
        return self.oos_rejected / self.oos_total if self.oos_total else 1.0


def load_eval(path: str | Path = EVAL_PATH) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def evaluate(
    classifier: RuleBasedClassifier | None = None,
    extractor: EntityExtractor | None = None,
    path: str | Path = EVAL_PATH,
) -> EvalResult:
    catalog: CQCatalog = load_catalog()
    clf = classifier or RuleBasedClassifier(catalog)
    ext = extractor or EntityExtractor()
    data = load_eval(path)

    cases = data.get("cases", [])
    top1 = top3 = 0
    confusion: Counter = Counter()
    misses: list[tuple[str, str, str]] = []

    for case in cases:
        text, expected = case["text"], case["expected"]
        entities = ext.extract(text)
        ranked = clf.rank(text, entities)
        predicted = [cid for cid, _ in ranked]
        top1_id = predicted[0] if predicted else ""
        confusion[(expected, top1_id)] += 1
        if top1_id == expected:
            top1 += 1
        if expected in predicted[:3]:
            top3 += 1
        else:
            misses.append((text, expected, top1_id))

    oos_cases = data.get("out_of_scope", [])
    oos_rejected = 0
    for case in oos_cases:
        entities = ext.extract(case["text"])
        if clf.classify(case["text"], entities).cq_id is None:
            oos_rejected += 1

    return EvalResult(
        total=len(cases),
        top1_correct=top1,
        top3_correct=top3,
        oos_total=len(oos_cases),
        oos_rejected=oos_rejected,
        confusion=confusion,
        misses=misses,
    )


def format_report(result: EvalResult) -> str:
    lines = [
        f"cases          : {result.total}",
        f"top-1 accuracy : {result.top1_correct}/{result.total} = {result.top1_accuracy:.3f}",
        f"top-3 accuracy : {result.top3_correct}/{result.total} = {result.top3_accuracy:.3f}",
        f"out-of-scope   : {result.oos_rejected}/{result.oos_total} rejected "
        f"= {result.oos_rejection_rate:.3f}",
    ]
    if result.misses:
        lines.append("\ntop-3 misses:")
        for text, expected, got in result.misses:
            lines.append(f"  expected {expected}, got {got or '-'} | {text}")
    lines.append("\nconfusion (expected -> top-1, count):")
    for (expected, got), count in sorted(result.confusion.items()):
        mark = "" if expected == got else "  <--"
        lines.append(f"  {expected} -> {got or '-':6s} {count:3d}{mark}")
    return "\n".join(lines)
