"""Answer a plain-English question about the gym franchise using the semantic layer.

1. Choose: the model turns the question into a metric choice.
2. Check: the choice is checked against the catalog and business rules.
3. Run: MetricFlow runs the query and returns the numbers and the SQL.
4. Answer: the model writes a short answer using only those numbers.
5. Log: everything is saved to llm/logs/answers.jsonl.

Run from the repo root:  python llm/ask.py "Which plan has the highest churn?"
"""
import csv
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import ollama

from catalog import build_catalog

# Which model answers: "ollama" (local, the default) or "bedrock" (AWS).
# Set in the terminal, e.g.:  export IRONWOOD_PROVIDER=bedrock
PROVIDER = os.environ.get("IRONWOOD_PROVIDER", "ollama")
OLLAMA_MODEL = "qwen2.5-coder:7b"
BEDROCK_MODEL = os.environ.get("BEDROCK_MODEL_ID", "amazon.nova-lite-v1:0")
BEDROCK_REGION = os.environ.get("AWS_REGION", "us-east-2")
MODEL = BEDROCK_MODEL if PROVIDER == "bedrock" else OLLAMA_MODEL

ROOT = Path(__file__).resolve().parents[1]
DBT_DIR = ROOT / "ironwood"
LOG_DIR = ROOT / "llm" / "logs"
RESULT_FILE = LOG_DIR / "last_result.csv"
LOG_FILE = LOG_DIR / "answers.jsonl"
MF = Path(sys.executable).parent / "mf"  # the mf command inside .venv

# Rates whose denominator is dated by start date: a split by month or year would be wrong.
# Each one maps to the hint shown when the model tries it.
NO_TIME_GROUPING = {
    "monthly_churn_rate": "use churn_rate_over_time",
    "revenue_per_member_month": "use revenue for trends",
    "first_90_day_churn_rate": "it only makes sense over the whole period",
    "joins_per_open_month": "use new_members for join trends",
}

# Rates with a twin that means the same thing and CAN be split by time.
# When the model picks one of these with a time group, the code swaps in the twin.
TIME_SAFE_TWIN = {
    "monthly_churn_rate": "churn_rate_over_time",
    "joins_per_open_month": "new_members",
}

# Metrics where a lower value is better. With no order given, these sort best (lowest) first.
LOWER_IS_BETTER = {"monthly_churn_rate", "churn_rate_over_time", "first_90_day_churn_rate", "failed_payment_rate"}

SYSTEM_PROMPT = """You turn questions about a gym franchise into a metric query.

Rules:
- First decide if the catalog can answer the question. If it needs data that is not in the catalog (for example marketing, staff, equipment, member satisfaction, costs or expenses of any kind, which rules out profit, margin and return on spend, or anything after 2025-12-31), set answerable to false, say in reason which data is missing, and leave metrics and group_by empty. Otherwise set answerable to true and reason to "".
- Choose metrics and dimensions ONLY from the catalog below. Never invent names.
- Put anything the question splits by (plan, gym, gender, year, month) in group_by.
- For "highest", "most" or "top", set order to the metric name with a minus sign in front, for example "-monthly_churn_rate". For "lowest" or "least", use the metric name without the minus. For churn and failed payment rates, lower is better: "best" means the lowest value (no minus) and "worst" means the highest (minus). Otherwise leave order empty.
- For a question about a single date, such as active members at the end of a year, group by metric_time__day and set start_time and end_time to that date as YYYY-MM-DD. Otherwise leave both empty.
- When comparing groups, use rates, not raw counts: prefer monthly_churn_rate, visits_per_member_month and failed_payment_rate over cancellations, visits and failed_charges.
- The data runs to 2025-12-31. Questions about now, currently, or "how many members do we have" mean that date: use active_members grouped by metric_time__day with start_time and end_time set to 2025-12-31.

Catalog:
{catalog}

Examples:
Question: Which plan has the highest churn?
Answer: {{"answerable": true, "reason": "", "metrics": ["monthly_churn_rate"], "group_by": ["membership__plan_name"], "order": "-monthly_churn_rate", "start_time": "", "end_time": ""}}

Question: How many personal training sessions did we sell last month?
Answer: {{"answerable": false, "reason": "There is no data on personal training sessions.", "metrics": [], "group_by": [], "order": "", "start_time": "", "end_time": ""}}

Question: How many active members were there at the end of 2024?
Answer: {{"answerable": true, "reason": "", "metrics": ["active_members"], "group_by": ["metric_time__day"], "order": "", "start_time": "2024-12-31", "end_time": "2024-12-31"}}
"""

ANSWER_PROMPT = """Answer the question in one or two sentences, using ONLY the result below.
- Copy each number exactly as it is written in the result. Do not change its format.
- Do not calculate anything new: no percentages, totals, differences or averages.
- Say which year, plan, gym or reason each number belongs to.
- If the question compares groups, give the number for each group it mentions.
- Do not add any fact or cause that is not in the result.

Examples (made-up numbers, showing the style only):

Question: Which gym has the lowest failed payment rate?
Result:
[{{"location__location_name": "Orange Park", "failed_payment_rate": "2.1%"}}, {{"location__location_name": "Ocala", "failed_payment_rate": "4.0%"}}]
Answer: Orange Park has the lowest failed payment rate at 2.1%, compared with 4.0% at Ocala.

Question: How many visits were there by year?
Result:
[{{"metric_time__year": "2023", "visits": "98,000"}}, {{"metric_time__year": "2024", "visits": "150,000"}}]
Answer: There were 98,000 visits in 2023 and 150,000 in 2024.

Now answer the real question using only the real result.

Question: {question}

Result:
{rows}

"""


def make_schema(catalog: dict) -> dict:
    """The exact JSON shape the model must return. The enum lists limit it to real names."""
    metric_names = [m["name"] for m in catalog["metrics"]]
    dimension_names = [d["name"] for d in catalog["dimensions"]]
    return {
        "type": "object",
        "properties": {
            "answerable": {"type": "boolean"},
            "reason": {"type": "string"},
            "metrics": {"type": "array", "items": {"type": "string", "enum": metric_names}},
            "group_by": {"type": "array", "items": {"type": "string", "enum": dimension_names}},
            "order": {"type": "string"},
            "start_time": {"type": "string"},
            "end_time": {"type": "string"},
        },
        "required": ["answerable", "reason", "metrics", "group_by", "order", "start_time", "end_time"],
    }


def bedrock_json(system: str, user: str, schema: dict) -> dict:
    """Ask a Bedrock model for JSON that follows the schema, using a required tool call."""
    import boto3  # only needed when PROVIDER is bedrock
    client = boto3.client("bedrock-runtime", region_name=BEDROCK_REGION)
    response = client.converse(
        modelId=BEDROCK_MODEL,
        system=[{"text": system}],
        messages=[{"role": "user", "content": [{"text": user}]}],
        inferenceConfig={"temperature": 0},
        toolConfig={
            "tools": [{"toolSpec": {
                "name": "metric_choice",
                "description": "Return the metric query that answers the question.",
                "inputSchema": {"json": schema},
            }}],
            "toolChoice": {"tool": {"name": "metric_choice"}},
        },
    )
    for block in response["output"]["message"]["content"]:
        if "toolUse" in block:
            choice = block["toolUse"]["input"]
            # Some models leave out empty text fields: missing means "" here
            for key in ("reason", "order", "start_time", "end_time"):
                choice.setdefault(key, "")
            missing = [key for key in schema["required"] if key not in choice]
            if missing:
                raise RuntimeError(f"Model choice is missing: {missing}")
            return choice
    raise RuntimeError("The model did not return a metric choice.")


def bedrock_text(prompt: str) -> str:
    """Ask a Bedrock model for plain text."""
    import boto3
    client = boto3.client("bedrock-runtime", region_name=BEDROCK_REGION)
    response = client.converse(
        modelId=BEDROCK_MODEL,
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"temperature": 0},
    )
    blocks = response["output"]["message"]["content"]
    return " ".join(block["text"] for block in blocks if "text" in block).strip()


def choose(question: str, catalog: dict) -> dict:
    """Ask the model which metrics and dimensions answer the question."""
    prompt = SYSTEM_PROMPT.format(catalog=json.dumps(catalog, indent=2))
    if PROVIDER == "bedrock":
        choice = bedrock_json(prompt, question, make_schema(catalog))
    else:
        response = ollama.chat(
            model=OLLAMA_MODEL,
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": question},
            ],
            format=make_schema(catalog),
            options={"temperature": 0},
        )
        choice = json.loads(response["message"]["content"])
    # Small models sometimes repeat a name: keep each one once, in order
    choice["metrics"] = list(dict.fromkeys(choice["metrics"]))
    choice["group_by"] = list(dict.fromkeys(choice["group_by"]))

    # One metric per question: small models tend to add an unrequested second one
    choice["metrics"] = choice["metrics"][:1]

    # Swap a rate for its time-safe twin when the question splits by time
    time_groups = [g for g in choice["group_by"] if g.startswith("metric_time")]
    if choice["metrics"] and time_groups and choice["metrics"][0] in TIME_SAFE_TWIN:
        old = choice["metrics"][0]
        new = TIME_SAFE_TWIN[old]
        choice["metrics"] = [new]
        choice["order"] = choice["order"].replace(old, new)
        choice["swapped"] = f"{old} -> {new}"

    return choice


def validate(choice: dict, catalog: dict) -> list:
    """Return a list of problems with the choice. An empty list means it's valid."""
    metric_names = {m["name"] for m in catalog["metrics"]}
    dimension_names = {d["name"] for d in catalog["dimensions"]}
    problems = []

    if not choice["metrics"]:
        problems.append("No metric chosen.")
    for name in choice["metrics"]:
        if name not in metric_names:
            problems.append(f"Unknown metric: {name}")
    for name in choice["group_by"]:
        if name not in dimension_names:
            problems.append(f"Unknown dimension: {name}")

    allowed_order = {""}
    for name in choice["metrics"] + choice["group_by"]:
        allowed_order.add(name)
        allowed_order.add("-" + name)
    if choice["order"] not in allowed_order:
        problems.append(f"Order must use a chosen metric or dimension: {choice['order']}")

    # Business rules that must always hold, whatever the model chose
    if "active_members" in choice["metrics"] and not choice["start_time"]:
        problems.append("active_members needs a single date: set start_time and end_time.")
    time_groups = [g for g in choice["group_by"] if g.startswith("metric_time")]
    for name in choice["metrics"]:
        if name in NO_TIME_GROUPING and time_groups:
            problems.append(f"{name} can't be grouped by time: {NO_TIME_GROUPING[name]}.")

    return problems


def build_command(choice: dict) -> list:
    """Turn the checked choice into an mf query command, as a list of words."""
    command = [str(MF), "query", "--metrics", ",".join(choice["metrics"])]
    if choice["group_by"]:
        command += ["--group-by", ",".join(choice["group_by"])]
    time_groups = [g for g in choice["group_by"] if g.startswith("metric_time")]
    if choice["order"]:
        command += ["--order", choice["order"]]
    elif time_groups:
        command += ["--order", time_groups[0]]  # time results always in date order
    elif choice["group_by"]:
        metric = choice["metrics"][0]
        best_first = "" if metric in LOWER_IS_BETTER else "-"
        command += ["--order", best_first + metric]  # groups: best performer first
    if choice["start_time"]:
        command += ["--start-time", choice["start_time"]]
    if choice["end_time"]:
        command += ["--end-time", choice["end_time"]]
    return command


def tidy_rows(rows: list) -> list:
    """Make results easier to read: short dates and rounded numbers."""
    tidy = []
    for row in rows:
        new_row = {}
        for key, value in row.items():
            if key.endswith("__year"):
                value = value[:4]            # 2024-01-01 00:00:00 -> 2024
            elif key.endswith("__month"):
                value = value[:7]            # -> 2024-01
            elif key.endswith("__day"):
                value = value[:10]           # -> 2024-01-31
            else:
                try:
                    number = round(float(value), 4)
                    value = int(number) if number.is_integer() else number
                except ValueError:
                    pass                     # not a number, e.g. a plan name
            new_row[key] = value
        tidy.append(new_row)
    return tidy


def format_value(key: str, value):
    """Show a number the way a person would read it."""
    if not isinstance(value, (int, float)):
        return value                      # text or a date: leave it
    if key == "revenue":
        return f"${value:,.0f}"           # 1366745 -> $1,366,745
    if key == "revenue_per_member_month":
        return f"${value:,.2f}"           # 25.2312 -> $25.23
    if "_rate" in key:
        return f"{value:.1%}"             # 0.0791 -> 7.9%
    if isinstance(value, float):
        return f"{value:,.1f}"            # 7.4775 -> 7.5
    return f"{value:,}"                   # 3917 -> 3,917


def format_rows(rows: list) -> list:
    """Format every value in the result for people to read."""
    return [{key: format_value(key, value) for key, value in row.items()} for row in rows]


def run_query(choice: dict) -> tuple:
    """Run the query through MetricFlow. Return the result rows and the SQL it used."""
    LOG_DIR.mkdir(exist_ok=True)
    command = build_command(choice)

    # 1. Run the query and save the result as a CSV file
    run = subprocess.run(command + ["--csv", str(RESULT_FILE)], cwd=DBT_DIR, capture_output=True, text=True)
    if run.returncode != 0:
        raise RuntimeError(f"MetricFlow failed:\n{run.stdout}\n{run.stderr}")
    with open(RESULT_FILE, newline="") as f:
        rows = tidy_rows(list(csv.DictReader(f)))

    # 2. Run it again with --explain to get the SQL, without running it
    explain = subprocess.run(command + ["--explain"], cwd=DBT_DIR, capture_output=True, text=True)

    # Keep only the SQL: drop mf's progress messages before it
    lines = explain.stdout.splitlines()
    first = next((i for i, line in enumerate(lines) if line.startswith(("WITH", "SELECT"))), 0)
    sql = "\n".join(lines[first:])
    return rows, sql


def write_answer(question: str, rows: list) -> str:
    """Ask the model for a short answer, using only the result rows."""
    prompt = ANSWER_PROMPT.format(question=question, rows=json.dumps(rows, indent=2))
    if PROVIDER == "bedrock":
        return bedrock_text(prompt).removeprefix("Answer:").strip()
    response = ollama.chat(
        model=OLLAMA_MODEL,
        messages=[{"role": "user", "content": prompt}],
        options={"temperature": 0},
    )
    return response["message"]["content"].strip()


def log_answer(record: dict) -> None:
    """Add one line to the log file: one JSON record per question."""
    LOG_DIR.mkdir(exist_ok=True)
    with open(LOG_FILE, "a") as f:
        f.write(json.dumps(record) + "\n")


def finish(record: dict, outcome: str) -> dict:
    """Mark how the question ended, log it, and hand the record back."""
    record["outcome"] = outcome
    log_answer(record)
    return record


def answer_question(question: str, catalog: dict | None = None) -> dict:
    """Run the whole pipeline for one question and return the record. Prints nothing."""
    catalog = catalog or build_catalog()
    try:
        choice = choose(question, catalog)
    except RuntimeError as error:
        empty = {"answerable": True, "reason": "", "metrics": [], "group_by": [], "order": "", "start_time": "", "end_time": ""}
        record = {"time": datetime.now().isoformat(timespec="seconds"), "model": MODEL,
                  "question": question, "choice": empty, "error": str(error)}
        return finish(record, "error")
    record = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "model": MODEL,
        "question": question,
        "choice": choice,
    }

    if not choice["answerable"]:
        return finish(record, "refuse")

    record["problems"] = validate(choice, catalog)
    if record["problems"]:
        return finish(record, "block")

    try:
        rows, sql = run_query(choice)
    except RuntimeError as error:
        record["error"] = str(error)
        return finish(record, "error")

    shown = format_rows(rows)
    answer = write_answer(question, shown)
    record.update({"rows": rows, "shown": shown, "answer": answer, "sql": sql})
    return finish(record, "answer")


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit('Usage: python llm/ask.py "your question"')

    record = answer_question(sys.argv[1])
    print(json.dumps(record["choice"], indent=2))

    if record["outcome"] == "refuse":
        print("\nCan't answer this from the data:", record["choice"]["reason"])
    elif record["outcome"] == "block":
        print("Problems:")
        for problem in record["problems"]:
            print(" -", problem)
    elif record["outcome"] == "error":
        print(record["error"])
    else:
        print("\nResult:")
        for row in record["shown"]:
            print("  " + " | ".join(str(value) for value in row.values()))
        print("\nAnswer:", record["answer"])
        print("\nSQL used:\n" + record["sql"])


if __name__ == "__main__":
    main()