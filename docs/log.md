# Build log
## Week 6 (Dec 10 - Dec 17)

**What I did**
- Eval checks: added a sort-order check (`expect_order`) and an answer-wording check (no numbers that aren't in the result, no invented summaries, asked-for item named). Every change logged as System or Test.
- Code fixes: lower-is-better rule for churn and failed payments, and a best-first default sort in `build_command`. Local model at 40/40 across runs 5-8.
- Held-out questions: tested three questions outside the eval set. "Which gym has the best member retention?" passed every check but named the wrong gym (sorted worst-first). The best-first sort fixed it.
- Hosted model: added Amazon Bedrock (Nova Lite) as a second provider through the Converse API, with a forced tool call for the JSON. 36/40 on its first run, 38/40 after two scoring fixes applied to both models. About $0.01 per 40-question run; about 96% of tokens are input.
- CI: GitHub Actions runs `dbt build` and `mf validate-configs` on every push. First run green: PASS=68 (15 models, 53 tests).
- Published the dbt docs and lineage graph on GitHub Pages.
- README: Evaluation section (score history, model comparison, what the score doesn't cover); finished `metrics.md`; repo description, topics and website link; LinkedIn project update; recorded a demo video (answered, refused, blocked).

**What broke or confused me**
- Pasting Python straight into zsh. Fixed with a heredoc.
- Bedrock setup: NoRegionError (set the region in code); Claude Haiku wasn't available on the free plan, so I switched to Nova Lite; Nova left out empty fields and started answers with "Answer:".
- The answer-wording check dropped the score from 40 to 37 with three false alarms ("18:00" read as a number, "average" in correct answers). The test was wrong, not the system.
- A scorer line placed after the check it was meant to feed did nothing.
- GitHub Pages returned a 404 at the site root until I added a redirect.
- A Node 20 deprecation warning in CI. Fixed by bumping the action versions.

**What I learned**
- Rules written within the code carry over to a model (ex. quen2.5-coder 7B and AWS Nova Lite) but the prompt rules don't always carry over.
- Similar to catalog changes, every metric description change is a prompt change, rerun the full eval (or for all affected steps) after every change.
- Passing every check isn't the same as a successful or a correct answer, review all changes and eval runs for regression and other possible breaks or changes.
- Label every change as a system or test, if not you might confuse real progress from a moved goalpost.

**Hours spent this week:** __

**Final scores**
- Local (qwen2.5-coder 7B): 40/40
- Hosted (Amazon Nova Lite on Bedrock): 38/40 (36/40 untuned)

**Notes / carry forward**
- Optional: a larger held-out set (~10 questions); a third model.
- Week 7: n8n setup and the PRD outline.


## Week 5 (Dec 5 - Dec 9)

**What I did**
- New metrics in the semantic layer, each checked against SQL:
  - `revenue_per_member_month`: Basic $25.23, Standard $40.08, Premium $69.45, overall $40.17.
  - `first_90_day_churn_rate`: 10.8% overall (Basic 12.4%, Standard 10.8%, Premium 5.9%), using a new `first_90_member_days` column in `fct_memberships` that counts only the days in each member's first 90.
  - `new_members` and `joins_per_open_month`: Ocala 16.1 against 29.1 to 32.9 for the other gyms.
- Hid helper metrics (member_months and similar) from the LLM's catalog. MetricFlow still uses them inside the ratios.
- Honest no: added `answerable` and `reason` to the JSON the model returns, so it refuses questions the data can't answer (staff, marketing, costs).
- Moved more decisions into code: sorting grouped results, number formatting, one metric per question, and blocking time splits for rates that can't be split by time.
- Eval set: 40 questions in 7 categories (`eval/questions.yml`), with expected answers from 29 independent SQL queries against the marts (`eval/expected.sql`).
- Eval runner (`eval/run_eval.py`): scores outcome, route and numbers and writes `eval/results.csv`. Split `ask.py` so the runner can call `answer_question()` directly.
- First full run: 32/40. Time-safe twin swap (churn and joins split by time go to their time-safe version): 35/40. Accepted an equivalent dimension on two questions and reworded one ambiguous question: 38/40.

**What broke or confused me**
- The model assumed the first row was the highest when results weren't sorted, and named the wrong gym.
- It cut 7.48 to 7.4, and added a second metric nobody asked for.
- After a catalog change, "visits by plan" quietly switched to the member's current plan and gave different numbers. No error, just a wrong answer.
- "Are new members more likely to cancel?" stated a comparison with only one number (the one-metric limit).
- Two "plan" dimensions (membership and payment) confused the model, and one choice made MetricFlow throw an error.
- "Most profitable" was answered with revenue. There's no cost data available.
- December 2025 churn looks half the normal rate. That's due to the limited data in the data set, not a real drop.

**What I learned**
- Each time a change is made to the catalog a prompt change must accompany, run eval after each change and adjust as necessary.
- Change the test and the system in separate runs, record all changes as you progress through.

**Hours spent this week:** 18

**Score at end of week:** 38/40 (outcome, route and numbers; answer wording not scored yet)

**Notes / carry forward**
- q14 and q40 still failing, both fixed in Week 6.
- Add an answer-wording check and a sort-order check.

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
- **Hours:** ~ 14 hours

## Week 2 (Nov 16 to 20)
- **What I did:** 7 staging models with type fixes, 48 dbt tests, 6 marts (3 dims, 3 facts), docs site, metric definitions, README.
- **What I learned:** setting up automated tests on "unique" and "not_null", etc when models run, this is clean, transparent and efficient.
- **Hours:** 16 hours

## Week 1 (Nov 9 to 13)
- **What I did:** data generator, generated, tested and defined raw tables and dbt sources, commit to git.
- **What I learned:** reinforced understanding with python, duckdb and new concepts and possibilities with dbt (dbt training)
- **Hours:** 18 hours
