-- Expected answers for eval/questions.yml, written directly against the dbt marts.
-- This SQL never goes through MetricFlow, so it is an independent check of the semantic layer.
-- Run from the repo root:  python scripts/run_sql.py eval/expected.sql
-- Each query lists the questions it answers. No semicolons inside comments.

-- q01: total revenue
select round(sum(revenue), 2) as total
from main.fct_payments;

-- q02: failed payment rate
select round(avg(case when status = 'failed' then 1.0 else 0 end), 4) as total
from main.fct_payments;

-- q03: first-90-day churn rate
select round(sum(case when is_cancelled_first_90_days then 1 else 0 end)
             / (sum(first_90_member_days) / 30.0), 4) as total
from main.fct_memberships;

-- q04: revenue per member-month, overall
select round((select sum(revenue) from main.fct_payments)
             / (select sum(member_days) / 30.0 from main.fct_memberships), 2) as total;

-- q05: new members by year
select year(join_date) as label, count(*) as new_members
from main.dim_members
group by 1 order by 1;

-- q06: total cancellations
select count(*) as total
from main.fct_memberships
where status = 'cancelled';

-- q07: monthly churn rate by age band
select m.age_band as label,
       round(sum(case when f.is_cancelled then 1 else 0 end) / (sum(f.member_days) / 30.0), 4) as monthly_churn_rate
from main.fct_memberships f
join main.dim_members m using (member_id)
group by 1 order by 1;

-- q08: monthly churn rate by gender
select m.gender as label,
       round(sum(case when f.is_cancelled then 1 else 0 end) / (sum(f.member_days) / 30.0), 4) as monthly_churn_rate
from main.fct_memberships f
join main.dim_members m using (member_id)
group by 1 order by 1;

-- q09: revenue by gym
select l.location_name as label, round(sum(p.revenue), 2) as revenue
from main.fct_payments p
join main.dim_locations l on l.location_id = p.location_id
group by 1 order by 2 desc;

-- q10: failed payment rate by plan (plan held at the time of the charge)
select f.plan_name as label,
       round(avg(case when p.status = 'failed' then 1.0 else 0 end), 4) as failed_payment_rate
from main.fct_payments p
join main.fct_memberships f on f.membership_id = p.membership_id
group by 1 order by 1;

-- q11: visits per member-month by age band
with v as (
    select m.age_band, count(*) as visits
    from main.fct_check_ins c
    join main.dim_members m using (member_id)
    group by 1
),
mm as (
    select m.age_band, sum(f.member_days) / 30.0 as member_months
    from main.fct_memberships f
    join main.dim_members m using (member_id)
    group by 1
)
select age_band as label, round(visits / member_months, 4) as visits_per_member_month
from v join mm using (age_band)
order by 1;

-- q12: new members by gym
select l.location_name as label, count(*) as new_members
from main.dim_members m
join main.dim_locations l on l.location_id = m.location_id
group by 1 order by 2 desc;

-- q13 and q19: revenue per member-month by gym
with r as (
    select location_id, sum(revenue) as revenue
    from main.fct_payments group by 1
),
mm as (
    select location_id, sum(member_days) / 30.0 as member_months
    from main.fct_memberships group by 1
)
select l.location_name as label, round(r.revenue / mm.member_months, 2) as revenue_per_member_month
from r
join mm using (location_id)
join main.dim_locations l using (location_id)
order by 2 desc;

-- q14: cancellations by plan
select plan_name as label, count(*) as cancellations
from main.fct_memberships
where status = 'cancelled'
group by 1 order by 2 desc;

-- q15: monthly churn rate by plan
select plan_name as label,
       round(sum(case when is_cancelled then 1 else 0 end) / (sum(member_days) / 30.0), 4) as monthly_churn_rate
from main.fct_memberships
group by 1 order by 2 desc;

-- q16 and q35: monthly churn rate by gym
select l.location_name as label,
       round(sum(case when f.is_cancelled then 1 else 0 end) / (sum(f.member_days) / 30.0), 4) as monthly_churn_rate
from main.fct_memberships f
join main.dim_locations l on l.location_id = f.location_id
group by 1 order by 2;

-- q17 and q33: visits per member-month by plan (plan held on the visit date)
with v as (
    select f.plan_name, count(*) as visits
    from main.fct_check_ins c
    join main.fct_memberships f on f.membership_id = c.membership_id
    group by 1
),
mm as (
    select plan_name, sum(member_days) / 30.0 as member_months
    from main.fct_memberships group by 1
)
select plan_name as label, round(visits / member_months, 4) as visits_per_member_month
from v join mm using (plan_name)
order by 2 desc;

-- q18: visits by hour of day
select check_in_hour as label, count(*) as visits
from main.fct_check_ins
group by 1 order by 2 desc;

-- q20: new members by age band
select age_band as label, count(*) as new_members
from main.dim_members
group by 1 order by 2 desc;

-- q21: new members by month in 2025
select strftime(join_date, '%Y-%m') as label, count(*) as new_members
from main.dim_members
where year(join_date) = 2025
group by 1 order by 1;

-- q22: churn rate over time by year (cancellations dated by end date, member-days by day)
with c as (
    select year(end_date) as yr, count(*) as cancellations
    from main.fct_memberships
    where status = 'cancelled' group by 1
),
d as (
    select year(date_day) as yr, count(*) / 30.0 as member_months
    from main.fct_member_days group by 1
)
select yr as label, round(cancellations / member_months, 4) as churn_rate_over_time
from c join d using (yr)
order by 1;

-- q23: revenue by month
select strftime(charge_date, '%Y-%m') as label, round(sum(revenue), 2) as revenue
from main.fct_payments
group by 1 order by 1;

-- q24: visits by year
select year(check_in_date) as label, count(*) as visits
from main.fct_check_ins
group by 1 order by 1;

-- q25: cancellations by year
select year(end_date) as label, count(*) as cancellations
from main.fct_memberships
where status = 'cancelled'
group by 1 order by 1;

-- q26 and q31: churn rate over time by month
with c as (
    select strftime(end_date, '%Y-%m') as mon, count(*) as cancellations
    from main.fct_memberships
    where status = 'cancelled' group by 1
),
d as (
    select strftime(date_day, '%Y-%m') as mon, count(*) / 30.0 as member_months
    from main.fct_member_days group by 1
)
select mon as label, round(cancellations / member_months, 4) as churn_rate_over_time
from c join d using (mon)
order by 1;

-- q27 and q28: active members on single dates
select date_day as label, count(distinct member_id) as active_members
from main.fct_member_days
where date_day in (date '2023-12-31', date '2025-06-30')
group by 1 order by 1;

-- q29: active members by plan on 2025-12-31
select f.plan_name as label, count(distinct d.member_id) as active_members
from main.fct_member_days d
join main.fct_memberships f on f.membership_id = d.membership_id
where d.date_day = date '2025-12-31'
group by 1 order by 2 desc;

-- q30: active members by gym on 2025-12-31
select l.location_name as label, count(distinct d.member_id) as active_members
from main.fct_member_days d
join main.dim_members m on m.member_id = d.member_id
join main.dim_locations l on l.location_id = m.location_id
where d.date_day = date '2025-12-31'
group by 1 order by 2 desc;

-- q34: revenue by plan (plan held at the time of the charge)
select f.plan_name as label, round(sum(p.revenue), 2) as revenue
from main.fct_payments p
join main.fct_memberships f on f.membership_id = p.membership_id
group by 1 order by 2 desc