# Build log

## Week 4 (Nov 30 - Dec 4)
 - **What I did:** Built the semantic layer: 12 metrics across 5 semantic models, every one checked against hand-written SQL. Then built an LLM question-and-answer layer that runs locally on Ollama. A plain-English question goes in, and out comes a correct answer, the result table and the SQL. It runs the whole way without the model writing SQL.
- **What broke or confused me:**
    - Online docs that didn't match my installed version (--order-by against --order).
    - Relative paths and which folder the terminal was in.
    - Forgetting dbt parse after YAML changes.
    - The model being confidently wrong: inventing numbers, mislabelling years, putting a "$" on a head count.
- **What I learned:**
    - A semantic layer gives the LLM a menu instead of a blank page.
    - Metric descriptions work as prompts.
    - Small models follow examples better than written rules.
    - The most reliable fix is to move decisions out of the model and into code.
    - --help is the source of truth for the installed version.
- **Hours:**- 13 hours

## Week 3 (Nov 23 to 27)
- **What I did:** Installed MetricFlow and validated.
- **What broke or confused me:** MetricFlow couldn't find the profile in ~/.dbt, so I moved it into the project.  Cancellations by start date showed churn falling when it was rising. A metric needs the right time dimension.  mf only sees what dbt parse last wrote. Check the Artifact Modified Time. Chose Ollama with qwen2.5-coder:7b. Starting with this model, will switch only if it picks wrong metrics. Plan to compare with a hosted model in Week 6.
- **What I learned:**
- **Hours:** ~ 14 hours

## Week 2 (Nov 16 to 20)
- **What I did:** 7 staging models with type fixes, 48 dbt tests, 6 marts (3 dims, 3 facts), docs site, metric definitions, README.
- **What broke or confused me:**
- **What I learned:** setting up automated tests on "unique" and "not_null", etc when models run, this is clean, transparent and efficient.
- **Hours:** 16 hours

## Week 1 (Nov 9 to 13)
- **What I did:** data generator, generated, tested and defined raw tables and dbt sources, commit to git.
- **What broke or confused me:**
- **What I learned:** reinforced understanding with python, duckdb and new concepts and possibilitied with dbt
- **Hours:** 18 hours
