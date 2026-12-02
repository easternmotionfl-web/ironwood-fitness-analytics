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
- Rounded 7.48 to 7.5 despite "copy each number exactly".
- "We have 3,917 active members" leaves out "as of Dec 31, 2025".
- Clumsy grammar: "Not using it has the most common cancellation reason".
- Assumed the first row is the highest (unsorted groups)
- The model correctly left order empty since the question didn't say "most" but only delivered a partial answer, top three.

## Week 5: Eval Notes
- Truncated 7.48 to 7.4 (wrong). Escalation of the Day 5 rounding quirk. Fix: show one decimal in code.

## Lessons Learned
-Every catalog change is a prompt change, and it can break questions that used to pass.


## Week 5, Day 2 session summary (Wed Dec 2, 2026)

Day 2's work, done on Day 3's date. Still a week ahead overall.

- Built
    - revenue_per_member_month: a ratio of revenue to member_months.
    - Checks: Basic $25.23, Standard $40.08, Premium $69.45, overall about $40.17.
    - By gym: Riverside $40.90 down to Ocala $37.60.
    - Each plan lands slightly above its price because a member-month is 30 days and a calendar month averages 30.4.
    - first_90_day_churn_rate: a ratio of first_90_cancellations to first_90_member_months.
    - New column first_90_member_days in fct_memberships. It counts the overlap of the row with join_date to join_date + 89: greatest(0, date_diff(start_date, least(effective end, join_date + 89)) + 1).

- Checks: 745,547 first-90 member-days and 2,675 first-90 cancellations. Rate 10.8% (0.1076).
    - By plan: Basic 12.4%, Standard 10.8%, Premium 5.9%. That matches the planted rule (plan churn times 2).

- Code changes
    - ask.py:
    - build_command sorts grouped results largest first when no order was given.
    - format_value:
    - Plain decimals now show one decimal place.
    - revenue_per_member_month shows as money with cents.
    - choose() keeps one metric per question ([:1]).
    - A NO_TIME_GROUPING dict and loop in validate() block time splits for monthly_churn_rate, revenue_per_member_month and first_90_day_churn_rate.

ANSWER_PROMPT rules replaced: copy numbers exactly; calculate nothing new; label each number; give each group's number; add no facts. The old "rates as percentages" and "money with $" rules were still there from Day 5.
catalog.py: HELPER_METRICS {member_months, member_months_by_day, first_90_member_months} are hidden from the LLM. MetricFlow still uses them inside the ratios.

_marts.yml: the current_plan description now says to use membership__plan_name for visits, churn and revenue by plan.
Cheat sheet: (cd ironwood && <command>) runs dbt and mf without leaving the repo root.
Eval findings today (for eval_notes.md)
Finding	Fix
Assumed the first row is the highest (unsorted groups): named Gainesville top instead of Riverside	Sort grouped results largest first in code
Truncated 7.48 to 7.4	One decimal in code; old formatting rules removed from the answer prompt
Added an unrequested second metric (member_months_by_day, then failed_charges once helpers were hidden)	Hide helper metrics, and one metric per question in code
Visits by plan switched to member__current_plan after the catalog changed (7.1/3.8 instead of 7.5/3.7). A quiet wrong answer	The current_plan description says when not to use it
"Are new members more likely to cancel?" asserted a comparison with only one number (10.8%)	Not fixed: one-metric limit. Decide in the eval week (an after-90-day rate, or allow two metrics)
"How much does each gym make per member?" answered as a top-two ranking	Partial: let the scoring rubric decide

Key lesson: every catalog change is a prompt change. Adding or hiding metrics changed the routes of questions that passed before. Rerun the eval set after every metric change.