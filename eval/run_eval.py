"""Run the eval set and score every question.

Run from the repo root:
    python eval/run_eval.py              # all 40 questions
    python eval/run_eval.py q01 q15 q36  # only these questions

Scores four checks (outcome, route, numbers, answer), writes one row per question
to eval/results.csv (or eval/results_bedrock.csv when IRONWOOD_PROVIDER=bedrock),
and prints the score by check and by category."""

import csv
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "llm"))  # so Python can find ask.py and catalog.py

from ask import PROVIDER, answer_question, build_command  # noqa: E402
from catalog import build_catalog  # noqa: E402

QUESTIONS_FILE = ROOT / "eval" / "questions.yml"
RESULTS_FILE = ROOT / "eval" / ("results.csv" if PROVIDER == "ollama" else f"results_{PROVIDER}.csv")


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


SUMMARY_WORDS = ["average", "overall", "total", "typical", "combined", "mean"]
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> set:
    """Every number in a piece of text, as a float: '$1,366,745' -> 1366745.0, '7.9%' -> 7.9."""
    return {float(n.replace(",", "")) for n in NUMBER.findall(text)}


def check_answer(question: dict, record: dict) -> tuple:
    """The sentence may only use numbers from the result (or the question), must not
    add summary words the question didn't use, and must name anything the question asked about.
    Returns (passed, note)."""
    answer = record["answer"]
    answer_numbers = re.sub(r"\b(\d{1,2}):00\b", r"\1", answer)  # "18:00" -> "18"
    asked = question["question"].lower()
    problems = []

    allowed = numbers_in(question["question"])
    for row in record["shown"]:
        for value in row.values():
            allowed |= numbers_in(str(value))
    allowed |= numbers_in(" ".join(record["choice"]["metrics"]).replace("_", " "))  # e.g. the 90 in first_90_day_churn_rate
    for number in sorted(numbers_in(answer_numbers) - allowed):
        problems.append(f"number not in result: {number:g}")

    metric = record["choice"]["metrics"][0]
    for word in SUMMARY_WORDS:
        if word == "average" and "per_member" in metric:
            continue  # these metrics ARE an average per member, so the word describes them
        if re.search(rf"\b{word}\b", answer, re.IGNORECASE) and word not in asked:
            problems.append(f"summary word: {word}")

    for label in question.get("expect_values", {}):
        if label != "total" and label.lower() in asked and label.lower() not in answer.lower():
            problems.append(f"asked-for label missing: {label}")

    return not problems, "; ".join(problems)


def score(question: dict, record: dict) -> dict:
    """Score one question. It passes only if every check that applies passes."""
    expected_outcome = question["expect_outcome"]
    result = {
        "id": question["id"],
        "model": record["model"],
        "category": question["category"],
        "question": question["question"],
        "expect_outcome": expected_outcome,
        "outcome": record["outcome"],
        "outcome_ok": record["outcome"] == expected_outcome,
        "route_ok": "",
        "numbers_ok": "",
        "answer_ok": "",
        "note": "; ".join(record.get("problems", [])) or record.get("error", "")[:200],
        "metrics": ",".join(record["choice"]["metrics"]),
        "group_by": ",".join(record["choice"]["group_by"]),
        "swapped": record["choice"].get("swapped", ""),
        "answer": record.get("answer", record["choice"].get("reason", "")),
    }
    # Route, Numbers and Answer only apply to questions that should be answered
    if expected_outcome == "answer":
        result["route_ok"] = check_route(question, record["choice"])
        if record["outcome"] == "answer":
            result["numbers_ok"], number_note = check_numbers(question, record)
            result["answer_ok"], answer_note = check_answer(question, record)
            result["note"] = "; ".join(n for n in [result["note"], number_note, answer_note] if n)
        else:
            result["numbers_ok"] = False
            result["answer_ok"] = False
    checks = [result["outcome_ok"], result["route_ok"], result["numbers_ok"], result["answer_ok"]]
    result["passed"] = all(c for c in checks if c != "")
    return result


def summarise(results: list) -> None:
    """Print the total, each check, and each category."""
    total = len(results)
    print(f"\nPassed: {sum(r['passed'] for r in results)} of {total}")
    for check in ["outcome_ok", "route_ok", "numbers_ok", "answer_ok"]:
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