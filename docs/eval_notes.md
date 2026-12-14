# Eval notes

Questions tested by hand before the eval set exists.

| # | Question | Correct choice | First result | Fix | After fix |
|---|---|---|---|---|---|
| 1 | Which plan has the highest churn? | monthly_churn_rate by membership__plan_name, -order | Correct | — | Correct |
| 2 | Which gym has the highest churn? | monthly_churn_rate by location__location_name, -order | Correct | — | Correct |
| 3 | What was total revenue by year? | revenue by metric_time__year | Correct | — | Correct |
| 4 | Do Premium members visit more than Basic members? | visits_per_member_month by membership__plan_name | Correct | — | Correct |
| 5 | How many members do we have? | active_members, metric_time__day, 2025-12-31 | Wrong: no date (would count everyone ever) | Prompt rule for "now" + code check | Correct |
| 6 | What is our churn by year? | churn_rate_over_time by metric_time__year | Wrong: monthly_churn_rate | Description + code check | Correct (added an unrequested sort) |
| 7 | How many active members did we have at the end of 2025? | active_members, metric_time__day, 2025-12-31 | Correct | — | Correct |

Notes:
- Questions 1 and 7 closely match the prompt's examples, so they're easy passes.
- The model sometimes adds an order the question didn't ask for (question 6).
- Visits: it rounded 7.48 to 7.5 and 3.74 to 3.7, despite "copy each number exactly". It's harmless here, but it's a rule break. Your Week 5 scoring needs to decide whether that counts as wrong.
- "We have 3,917 active members" leaves out "as of Dec 31, 2025." A real user could take that as today's number. One way to fix it later: show the date in the answer whenever start_time is set.

## Day 5: full pipeline tests (Nov 27)

Five questions run end to end: choose, check, run, answer, log. Final result: 5 of 5 correct.

| Failure | Cause | Fix |
|---|---|---|
| Revenue years swapped in the answer | mf returned rows unsorted, with long timestamps | Sort time results in code; shorten dates |
| "Premium visits about the same as Standard" (7.48 vs 4.70) | The prompt asked the model to judge "close together" | Rule removed; give each group's number instead |
| Crash: duplicate metrics | Model repeated `cancellations` 3 times | Remove duplicates in `choose()` |
| "$3,917" for a head count | Model applied the money rule to the wrong column | Format numbers in Python, not in the model |
| Invented "21.3%" for top cancel reason | Model did its own maths (2,126 / 10,000) | "Calculate nothing new" rule; numbers pre-formatted |
| Answers were fragments ("Basic") | qwen2.5-coder is a coding model, weak at prose | Two worked examples in the answer prompt |

**Design lesson:** every fix took a decision away from the model. It now only picks from a list and writes a sentence.

### Open quirks (for the Week 5 eval)
- "We have 3,917 active members" leaves out "as of Dec 31, 2025".

## Week 5, Day 2: new metrics and regressions (Dec 2)

Added `revenue_per_member_month` and `first_90_day_churn_rate`, then reran the earlier questions.

| Finding | Fix |
|---|---|
| Assumed the first row is the highest (unsorted groups): named Gainesville top instead of Riverside | Sort grouped results largest first in code |
| Truncated 7.48 to 7.4 (wrong). Escalation of the Day 5 rounding quirk | One decimal in code; old formatting rules removed from the answer prompt |
| Added an unrequested second metric (`member_months_by_day`, then `failed_charges` once helpers were hidden) | Hide helper metrics, plus one metric per question in code |
| Visits by plan switched to `member__current_plan` after the catalog changed (7.1 / 3.8 instead of 7.5 / 3.7). A quiet wrong answer | `current_plan` description now says when not to use it |
| "Are new members more likely to cancel?" asserted a comparison with only one number (10.8%) | Not fixed: one-metric limit. Decide in the eval week |
| "How much does each gym make per member?" answered as a top-two ranking | Partial: the scoring rubric decides |

## Week 5, Day 3: joins per open month (Dec 3)

Added `joins_per_open_month`, then reran the regression questions. Churn, visits and cancel reason all still pass, and the cancel-reason grammar fixed itself.

## Week 5, Day 4: (Dec 4)
- Refusals: 3 of 3 correct (marketing, satisfaction, 2027 forecast). 0 of 5 over-refusals.
- Wording: "not available in the catalog" is system language. Candidate tweak: "We don't have … data."
- The "as of" quirk resolved itself after the date rule and example were added.
- The invented average (30.3) reproduces exactly, so it's a stable failure.

| Finding | Fix |
|---|---|
| "Which gym attracts the fewest new members?" invented "an average of 30.3 at other gyms". The true average is 30.4; 30.3 is Gainesville's value. Second invented calculation, after the 21.3% on Nov 27 | Not fixed. The answer check must catch it: a number-only check would miss it, because 30.3 is in the result, so also flag words like "average", "total" and "overall" |

## Lessons learned
- Every catalog change is a prompt change. Adding or hiding metrics changed the routes of questions that passed before, so rerun the eval set after every metric change.
- Some wrong answers are quiet: the sentence reads well and the numbers look plausible. Only SQL-checked expected answers catch them.

## Rubric decisions

- **Counts asked, rate given = fail.** If a question asks for a total or "how many" (q09 revenue by location, q14 cancellations by tier), a rate answers a different business question. Decided Dec 4.
- **Filter questions pass if the asked-for item is named with its correct number.** The system can't filter yet, so a question about one gym (q30, Ocala) returns all ten. The answer passes only if it names Ocala and gives Ocala's correct value. Decided Dec 4.
- **Equivalent dimensions are accepted only where checked.** For payment metrics, `payment__plan_name` gives the same numbers as `membership__plan_name` (the plan held at the time of the charge), so q10 and q34 accept either. Not accepted for q14: cancellations can't be split by a payment dimension. Decided Dec 9, after the first run.
- **Ambiguous questions are reworded, not scored.** q33 originally asked "Which plan gets the most visits?", which literally asks for a count and conflicts with the counts rule. Reworded to "most regular gym-goers". Decided Dec 9.

## First full run (Dec9)

 - **32 of 40; outcome 35/40, route 27/34, numbers 29/34) and the five-group table (A to E) from two messages back

 ## Score history

| Run | Date | Score | What changed | Changed |
|---|---|---|---|---|
| 1. Baseline | Dec 9 | 32 of 40 | Nothing: first full run | — |
| 2. Time-safe twins | Dec 9 | 35 of 40 | Code swaps a rate for its time-safe twin when a question splits by time (q21, q22, q26) | System |
| 3. Rubric changes | Dec 9 | 38 of 40 | Accepted `payment__plan_name` for q10 and q34; reworded ambiguous q33 | Test |
| 4. Last two fixes | Dec 10 | 39 of 40 | q14 dimension description; no-cost-data rule. q14 and q40 fixed; q16 regressed (read "keeps members" as visits) | System |
| 5. Order direction | Dec 10 | 40 of 40 | "Lower is better" rule for churn and failed payments (system); sort order now scored on ranking questions, using the order the system actually ran (test) | System + Test |
| 6. Answer check on | 37 of 40 | Answer wording now scored (numbers from the result, no invented summary words, asked-for label named). All 3 flags were false alarms: a clock time (q18) and "average" describing a per-member rate (q17, q33) | Test |
| 7. Answer check refined | 40 of 40 | Clock times read as hours; "average" allowed for per-member metrics only. Cleared run 6's 3 false alarms | Test |
| 8. Best-first default sort | 40 of 40 | With no order given, lower-is-better metrics (churn, failed payments) sort lowest first. Fixed the held-out "best member retention" question; no eval changes | System |

 - Of the 6 points gained, 3 came from improving the system and 3 from correcting the test. Both are recorded with their reasons under "Rubric decisions".
 - Run 4, q16 regression: the prompt change shifted the reading of 'keeps its members' from churn to visits. The answer also invented an average ('4.9 at other locations'), the third time this has happened.
 - Run 4's q16 answer passed Route and Numbers while naming the wrong gym. The order check closes part of that gap. The Answer check (run 6) closes the rest.


**What the score covers:** outcome, route and numbers. Answer wording is not scored automatically yet, so a pass can still contain an invented phrase (q35's "average of the others").

**Still failing:**
- **q14:** chose `payment__plan_name` for cancellations, so MetricFlow errored. Two "plan" dimensions confuse the model.
- **q40:** answered "most profitable" with revenue per member-month, and named Lake Nona, which isn't even the top row. Should have refused: there's no cost data.

## Failure Solutions (Dec 10)
- **q14:** Updated description in `plan_name` "...Use only with payment metrics: revenue, charge_attempts, failed_charges and failed_payment_rate. For anything else by plan (churn, cancellations, visits, active members), use membership__plan_name."
- **q40:** Profit, margin and return on spend are not available in the catalog", is the prompt's own wording copied back. It's correct, but it shows the refusal came straight from the rule. The cost question's reason is in the model's own words, and that's the better evidence the rule is understood

## New Known Quirks and Held-out Checks (Dec 11)
- **q16:** Q16 passed yesterday partly by luck of wording. "Keeps its members best" got an explicit order from the model, and "best member retention" didn't.  The route is right, the numbers are in the result, 6.7%, and there are no summary words. This wrong answer passes all four checks, including the new Answer.  No automated check can verify that "Southside is best" is true, because that needs the check to know what "best" means for this metric.
- **Held-out retention checks:** "Where do members stick around the longest?" passed (Tallahassee 6.2%). "Which gym has the best member retention?" failed: the model left order empty, the default largest-first sort put Ocala on top, and the answer named Southside (6.7%). That wrong answer passes all four automated checks. Fix planned for run 7: sort lower-is-better metrics best first by default.

## Hosted model comparison (Dec 14)

**Goal:** run the same 40 questions on a hosted model and compare it with the local one. Same questions, same rubric, same prompts: no per-model prompt tuning. If a model needs its own prompt to score well, that is the finding.

**Setup**
- Provider switch in `ask.py`: `IRONWOOD_PROVIDER` (default `ollama`; set to `bedrock` for AWS). Only the two model calls change: choosing the metric and writing the sentence. The validator, MetricFlow, formatting and scoring are identical for both.
- Bedrock calls use the Converse API. Schema-checked JSON comes from a required tool call (`toolChoice`), the Bedrock equivalent of Ollama's `format=schema`.
- Region `us-east-2` (the account default), with a default in code and an `AWS_REGION` override. Authentication is a short-term Bedrock API key in the `AWS_BEARER_TOKEN_BEDROCK` terminal variable, never stored in the repo.
- Results go to `eval/results_bedrock.csv`; the local results stay in `eval/results.csv`.
- A model error on one question is scored as an `error` outcome, so a run doesn't stop part way.

**Model choice**
- Planned: Claude Haiku 5.5 on Bedrock. It wasn't available on a free-plan AWS account ("not available for this account").
- Used instead: **Amazon Nova Lite** (`amazon.nova-lite-v1:0`), Amazon's own model. A test call cost 10 input and 24 output tokens.

**Differences found before the full run (format, not answers)**
| Difference | Handling |
|---|---|
| Nova leaves out empty text fields (`start_time`, `end_time`) even though the schema marks them required | Adapter treats a missing text field as `""`. The decision fields (`answerable`, `metrics`, `group_by`) are still required, and missing ones are an error |
| Nova starts replies with "Answer:", copied from the prompt examples | Adapter strips a leading "Answer:" |

Neither change alters a prompt. They make the adapter accept the same meaning in a different shape.

**Hand checks on Nova, before the full run**
- "Which tier loses members fastest?": same route as qwen, Basic 7.9%. Pass.
- "How many staff work at each gym?": refused. Pass.
- "How many active members did we have each year?": Nova picked the same wrong route as qwen (active members by year), and `validate()` blocked it. The business rules protect the result whichever model is used.

| | Local: qwen2.5-coder 7B | Hosted: Amazon Nova Lite (Bedrock) |
|---|---|---|
| Score (same prompts and rubric) | 40 of 40 | 38 of 40 |
| Outcome / Route / Numbers / Answer | 40 / 34 / 34 / 34 | 40 / 32 / 33 / 34 |
| Refusals | 5 of 5 | 5 of 5 |
| Seconds per question | about 6 to 7 (refusals about 1.8) | about 4 to 6 (refusals about 0.9) |
| Cost per 40-question run | Free | About $0.01 (about 130K input and 5K output tokens, at Nova Lite list price) |

Nova scored 36 on its first run. Two shared rubric fixes (numbers in a metric's name; an equivalent plan dimension for q29) raised it to 38 and left qwen at 40.
Nova's 2 remaining failures: q01 split a total by year; q16 sorted "keeps members best" highest-first and swapped two labels.
Lesson: the code guards carried over to a new model, but prompt rules did not always. An explicit wrong sort order bypasses the best-first default.