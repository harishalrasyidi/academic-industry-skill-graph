import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.services.intent_eval import evaluate, format_report

result = evaluate()
print(format_report(result))
