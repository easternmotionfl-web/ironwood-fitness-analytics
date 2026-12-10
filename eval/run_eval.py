"""Run the eval set and score every question.

Run from the repo root:
    python eval/run_eval.py              # all 40 questions
    python eval/run_eval.py q01 q15 q36  # only these questions

Scores three checks, writes one row per question to eval/results.csv,
and prints the score by check and by category.
"""
import csv
import sys
import time
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "llm"))  # so Python can find ask.py and catalog.py

from ask import answer_question, build_command  # noqa: E402
from catalog import build_catalog  # noqa: E402

QUESTIONS_FILE = ROOT / "eval" / "questions.yml"
RESULTS_FILE = ROOT / "eval" / "results.csv"


def close_enough(metric: str, got: float, expected: float) -> bool:
    """Rates may differ by 0.001 (0.1 point). Counts and money by 0.5%."""
    if "_rate" in metric:
        return abs(got - expected) <= 0.001
    return abs(got - expected) <= 0.005 * abs(expected)


def effective_order(choice: dict) -> str:
    """The sort order the system actually used, including the code's default sort."""
    command = build_command(choice)
    return command[command.index("--order") + 1] if "--order" in command else ""


def check_route(question: dict, choice: dict) -> bool:
    """The right metric, the right group-by (in any order), the right sort order and dates, if expected."""
    if choice["metrics"] != question.get("expect_metrics", []):
        return False
    allowed = [question.get("expect_group_by", [])] + question.get("accept_group_by", [])
    if not any(set(choice["group_by"]) == set(option) for option in allowed):
        return False
    if "expect_order" in question and effective_order(choice) != question["expect_order"]:
        return False
    if "expect_dates" in question:
        return [choice["start_time"], choice["end_time"]] == [str(d) for d in question["expect_dates"]]
    return True


def check_numbers(question: dict, record: dict) -> tuple:
    """Every expected value must be in the raw result. Returns (passed, note)."""
    metric = record["choice"]["metrics"][0]
    rows = record["rows"]
    for label, expected in question.get("expect_values", {}).items():
        if label == "total":
            matches = rows[:1] if len(rows) == 1 else []
        else:
            matches = [r for r in rows if label in {str(v) for k, v in r.items() if k != metric}]
        if not matches or metric not in matches[0]:
            return False, f"{label} not in result"
        got = matches[0][metric]
        if not close_enough(metric, float(got), float(expected)):
            return False, f"{label}: got {got}, expected {expected}"
    return True, ""


def score(question: dict, record: dict) -> dict:
    """Score one question. It passes only if every check that applies passes."""
    expected_outcome = question["expect_outcome"]
    result = {
        "id": question["id"],
        "category": question["category"],
        "question": question["question"],
        "expect_outcome": expected_outcome,
        "outcome": record["outcome"],
        "outcome_ok": record["outcome"] == expected_outcome,
        "route_ok": "",
        "numbers_ok": "",
        "note": "; ".join(record.get("problems", [])) or record.get("error", "")[:200],
        "metrics": ",".join(record["choice"]["metrics"]),
        "group_by": ",".join(record["choice"]["group_by"]),
        "swapped": record["choice"].get("swapped", ""),
        "answer": record.get("answer", record["choice"].get("reason", "")),
    }
    # Route and Numbers only apply to questions that should be answered
    if expected_outcome == "answer":
        result["route_ok"] = check_route(question, record["choice"])
        if record["outcome"] == "answer":
            result["numbers_ok"], number_note = check_numbers(question, record)
            result["note"] = result["note"] or number_note
        else:
            result["numbers_ok"] = False
    checks = [result["outcome_ok"], result["route_ok"], result["numbers_ok"]]
    result["passed"] = all(c for c in checks if c != "")
    return result


def summarise(results: list) -> None:
    """Print the total, each check, and each category."""
    total = len(results)
    print(f"\nPassed: {sum(r['passed'] for r in results)} of {total}")
    for check in ["outcome_ok", "route_ok", "numbers_ok"]:
        scored = [r for r in results if r[check] != ""]
        print(f"  {check:<11} {sum(r[check] for r in scored)} of {len(scored)}")
    by_category = defaultdict(list)
    for r in results:
        by_category[r["category"]].append(r["passed"])
    print("\nBy category:")
    for category, passes in by_category.items():
        print(f"  {category:<15} {sum(passes)} of {len(passes)}")


def main() -> None:
    questions = yaml.safe_load(QUESTIONS_FILE.read_text())
    only = set(sys.argv[1:])
    if only:
        questions = [q for q in questions if q["id"] in only]

    catalog = build_catalog()  # built once, shared by every question
    results = []
    for question in questions:
        start = time.time()
        record = answer_question(question["question"], catalog)
        result = score(question, record)
        result["seconds"] = round(time.time() - start, 1)
        results.append(result)
        mark = "PASS" if result["passed"] else "FAIL"
        print(f"{question['id']}  {mark}  {result['seconds']:>5}s  {question['question']}")

    with open(RESULTS_FILE, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)

    summarise(results)
    print(f"\nWrote {RESULTS_FILE}")


if __name__ == "__main__":
    main()