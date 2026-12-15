# Ironwood Fitness Analytics

[![dbt build](https://github.com/easternmotionfl-web/ironwood-fitness-analytics/actions/workflows/dbt.yml/badge.svg)](https://github.com/easternmotionfl-web/ironwood-fitness-analytics/actions/workflows/dbt.yml)

**[Browse the dbt docs and lineage graph](https://easternmotionfl-web.github.io/ironwood-fitness-analytics/dbt/)**

An AI-enabled analytics project built from scratch on synthetic membership data for a fictional 10-location gym franchise. Raw data is modeled and tested in dbt, business metrics are defined once in a semantic layer, and an LLM answers plain-English questions using only those metrics. A 40-question eval set, with answers checked by independent SQL, measures how often it gets them right.

**Status: work in progress.** The data layer, semantic layer, LLM layer and eval set are working. Eval score: 40 of 40 on the local model and 38 of 40 on a hosted model (Amazon Nova Lite), scored on outcome, route, sort order, numbers and answer wording.

## How it fits together

```mermaid
flowchart LR
    A[Python generator] --> B[(DuckDB<br/>7 raw tables)]
    B --> C[dbt staging<br/>7 views]
    C --> D[dbt marts<br/>3 dims, 4 facts]
    D --> E[Semantic layer<br/>19 metrics]
    E --> F[LLM layer]
    Q[Plain-English question] --> F
    F --> G[Answer + SQL used]
    G --> H[Eval set<br/>40 questions]
```

The LLM never queries tables directly. It can only choose from the defined metrics, so answers are consistent and every answer shows the SQL it ran.

## What's built

| Part | What it does | Status |
|---|---|---|
| Data generator (`generator/generate.py`) | Creates about 584,000 rows across 7 tables with a fixed seed, so every run is identical. Five patterns are planted on purpose for the LLM to find. | Done |
| Raw checks (`checks/`) | SQL that confirms the tables reconcile and the planted patterns show up as rates | Done |
| dbt staging (`ironwood/models/staging/`) | One view per raw table: dates cast to DATE, money to exact decimals | Done |
| dbt marts (`ironwood/models/marts/`) | `dim_locations`, `dim_plans`, `dim_members`, `fct_memberships`, `fct_check_ins`, `fct_payments`, `fct_member_days` | Done |
| Time spine (`ironwood/models/utilities/`) | One row per day, used by MetricFlow | Done |
| Tests | 53 dbt tests: keys, relationships, allowed values, and three custom tests (two reconciliation checks and a row-count check on the daily member table) | Done |
| Metric definitions (`docs/metrics.md`) | 11 metrics with formulas, dimensions and checks | Done |
| Semantic layer | 19 metrics across 6 semantic models in MetricFlow, including the building blocks inside the rates: churn (overall, over time and in the first 90 days), new members and joins per open month, revenue and revenue per member-month, failed payments, visits per member-month and active members, each checked against numbers verified with SQL | Done |
| LLM question-and-answer layer | Question in, metric chosen, answer and SQL out. Refuses questions the data can't answer. Runs on a local model (Ollama, qwen2.5-coder 7B) or Amazon Nova Lite on Bedrock, switched with one setting | Working |
| Eval set (`eval/`) | 40 questions in 7 categories, expected answers from independent SQL (`expected.sql`), scored by `run_eval.py` on outcome, route, sort order, numbers and answer wording | Local 40 of 40; hosted 38 of 40 |

## Example

```
$ python llm/ask.py "Which plan has the highest churn?"

Result:
  Basic | 7.9%
  Standard | 6.5%
  Premium | 3.7%

Answer: Basic has the highest churn at 7.9%, compared with 6.5% for Standard and 3.7% for Premium.
```

The model chooses `monthly_churn_rate` by `membership__plan_name` from the metric catalog. MetricFlow writes and runs the SQL, and the answer only uses numbers from the result. Every fix during testing took a decision away from the model: sorting (including best-first for lower-is-better metrics), number formatting, duplicate checks and swapping a rate for its time-safe twin happen in Python.

## Known limitations

- **One metric per question.** "Revenue and churn by plan" answers only the first part. A comparison like "Are new members more likely to cancel?" gets one number, so the answer can state a conclusion it doesn't show.
- **Every catalog change can change routes.** Adding or hiding metrics changed the choice for questions that passed before, so the eval set is rerun after every metric change.
- **Rates with a start-date denominator can't be split by time.** Monthly churn, revenue per member-month and first-90-day churn are blocked from month or year splits in code; churn over time has its own metric.
- **No filters.** "Active members at Ocala" returns all ten gyms; the answer has to pick Ocala out.
- **The last month undercounts churn.** December 2025 shows about half the usual churn, because a cancellation is only recorded when a membership month ends. The latest month in any report is incomplete.

## The planted patterns

| Pattern | How it shows in the data |
|---|---|
| January and September join spikes | About twice the joins of other months |
| Higher churn in the first 90 days | 10.8% a month against 4.9% after |
| One underperforming gym (Ocala) | About half the joins per open month and 1.5x the churn |
| Premium members visit more and churn less | About twice the visits per member-month of Basic, and half the churn |
| Summer dip in visits | About 20% fewer visits per member-day from June to August |

## Ask a question with the semantic layer

Metrics are defined once in YAML. MetricFlow writes the SQL.

```bash
cd ironwood
mf query --metrics monthly_churn_rate --group-by membership__plan_name
```

| Plan | Monthly churn rate |
|---|---|
| Basic | 7.9% |
| Standard | 6.5% |
| Premium | 3.7% |

Two decisions worth noting:
- **Churn over time uses daily member-months**, so each member-day counts in the period it happened. Churn fell from 8.1% to 6.0% a month between 2023 and 2025, even as total cancellations rose.
- **Active members is a count on a single day.** Grouped by year, it would count anyone who was a member at any point that year, which is a different question.

## Data quality decisions

The raw tables arrive the way a source system would export them, with a few problems fixed in staging. See `docs/data_model.md` for the full list.

- Dates arrive as midnight timestamps and are cast to DATE.
- Money arrives as floating-point numbers and is cast to DECIMAL(10,2).
- Rates use member-days, not head counts, so partial months are counted fairly. Counting "active members" made January look like a slow month when it wasn't.

## Run it yourself

Requires Python 3.12.

```bash
git clone https://github.com/easternmotionfl-web/ironwood-fitness-analytics.git
cd ironwood-fitness-analytics
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
mkdir -p data

python generator/generate.py           # build the raw data (about 10 seconds)
python scripts/run_sql.py checks/01_reconcile.sql

cd ironwood
dbt build                              # build every model and run every test
mf query --metrics revenue --group-by metric_time__year   # ask a metric question
dbt docs generate && dbt docs serve    # browse the docs and lineage graph (Ctrl + C to stop)
cd ..
# LLM layer: install Ollama (https://ollama.com), then
ollama pull qwen2.5-coder:7b
python llm/catalog.py                  # build the metric catalog
python llm/ask.py "Which plan has the highest churn?"
python eval/run_eval.py                # score all 40 eval questions (about 5 minutes)
# Optional: run on Amazon Bedrock instead (needs an AWS account and a Bedrock API key)
export AWS_BEARER_TOKEN_BEDROCK="your-key"
export IRONWOOD_PROVIDER=bedrock
python eval/run_eval.py                # writes eval/results_bedrock.csv
```

## Repo layout

```
generator/      Python data generator
checks/         SQL checks on the raw data
scripts/        Helper to run SQL files
ironwood/       dbt project (staging, marts, tests, semantic layer)
docs/           Data model, rules and metric definitions
llm/            Metric catalog and the question-and-answer script
eval/           Eval set: questions, expected answers (SQL) and the scoring script

```

## Tools

Python, NumPy, pandas, DuckDB, dbt Core, Git, MetricFlow, Ollama (qwen2.5-coder:7b), Amazon Bedrock (Nova Lite, Converse API).
