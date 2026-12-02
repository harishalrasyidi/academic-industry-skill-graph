"""CI gate for held-out intent classification quality.

Thresholds are set below the current measured scores so regressions fail while
allowing minor noise. Run `scripts/intent_eval_report.py` for the full report.
"""
from app.services.intent_eval import evaluate

TOP1_GATE = 0.90
TOP3_GATE = 0.98
OOS_GATE = 0.80


def test_intent_eval_top1():
    result = evaluate()
    assert result.total > 0
    assert result.top1_accuracy >= TOP1_GATE, (
        f"top-1 {result.top1_accuracy:.3f} < {TOP1_GATE}; misses={result.misses}"
    )


def test_intent_eval_top3():
    result = evaluate()
    assert result.top3_accuracy >= TOP3_GATE, (
        f"top-3 {result.top3_accuracy:.3f} < {TOP3_GATE}"
    )


def test_intent_eval_out_of_scope():
    result = evaluate()
    assert result.oos_rejection_rate >= OOS_GATE, (
        f"out-of-scope rejection {result.oos_rejection_rate:.3f} < {OOS_GATE}"
    )
