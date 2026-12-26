# Stuck-money tickets age 4.7x worse: a 72-hour ageing tracker for Groww support

An independent project on **Groww**, built with public information by Aditya Gupta, B.Tech, NSUT.
It is not affiliated with or endorsed by Groww.

**Live prototype:** https://groww-stuck-money-silent-support-a.vercel.app  ·  **Report:** [report/report.pdf](report/report.pdf)

> Synthetic data, generated to match public facts. Findings are illustrative, not the company's real numbers.

**Headline:** in a synthetic sample of 3,844 tickets, **589 of every 1,000 stuck-money tickets were still
unresolved after 72 hours, against 126 for other issues.**

![Open tickets by issue type and age](report/heatmap.png)

## Problem

When a Groww customer's shares or money go missing, they wait in chat with no ticket age, no owner and no date
for the next update. Groww's Play listing claims 24x7 support; the [grievance route](https://groww.in/investor-charters-and-grievance)
is email or ticket, then escalation officers on weekdays, and no in-app resolution time is shown. Dated
app-store reviews (RESEARCH.md problem log rows 1 and 8, checked 26 Dec 2026):

- 15 Dec 2026: waited 30 minutes in chat, no reply, left the chat.
- 14 Dec 2026: shares missing from the portfolio; support said there was no record.
- 8 Dec 2026: chat, emails and callbacks with no proper response (114 people found it helpful).
- 24 Nov 2026: US-stock money stuck; told 3 days, then 5; deducted for 13 days with no way to see where.
- 23 Oct 2026: account activation unresolved for days.

Developer replies on 8, 14 and 15 Dec still redirect to email plus a ticket ID. The GR-1 AI assistant (expanded
28 Nov 2026) covers research and orders, not support cases.

## The customer

An investor who opens the app and finds shares missing from the portfolio, or a withdrawal or US-stocks
deposit that has not arrived.

1. Opens chat. Waits 30 minutes. No reply.
2. Is told to write an email with a ticket ID.
3. Hears nothing, so chases on chat, then email, then asks for a callback.
4. Gets timelines that change ("3 days, then 5"), and still cannot see who has the case.
5. After 72 hours the money is still missing and there is no date to wait for.

It hurts at step 3: the customer is not chasing because they are impatient, but because nothing tells them the
case is moving. In this sample, stuck-money tickets that ran past 72 hours drew 5.06 customer contacts each,
against 2.41 for those fixed inside 72 hours.

## Product thinking

- **Why this first:** it is the most repeated verified complaint in the research (3 dated cases in December
  alone), and every case is already timestamped in chat, email and callback systems, so it can be measured
  next week without new tracking.
- **Success metric:** median and 90th-percentile hours to resolve by issue type, and the repeat-contact rate.
- **Guardrail:** do not close a ticket on a template reply. Track the share of template closures where the
  customer comes back.
- **Smallest version worth shipping:** one internal ageing screen (queues by issue type, oldest and
  highest-rupee first, flagged past 72 hours) plus a next-update time shown to the customer.
- **Trade-off:** a public resolution SLA is a promise Groww does not fully control (banks, RTAs, the US broker).
  So start with internal ageing and a promised *update* time, not a resolution guarantee.
- **Test next:** an A/B on new stuck-money tickets: control sees today's chat, variant sees the ticket card
  with age, owner and next update. Decision rule: ship if contacts per ticket fall and the 72-hour rate does
  not rise.

## Business questions

- How many tickets per 1,000 are still unresolved after 72 hours, stuck money vs other issues?
- What would a 24-hour, 48-hour or 7-day promise cost in missed tickets?
- Which issue types have the longest median and 90th-percentile time to resolve?
- How often does the customer have to contact support again?
- Which open tickets should the team work first this morning, and which have missed their promised update?
- Can the first 24 hours of a ticket tell us which ones will breach 72 hours?

## Findings

1. **Stuck money is where tickets age.** 589 of 1,000 stuck-money tickets were still open after 72 hours,
   against 126 for other issues (4.7x). Even a 7-day promise would be missed on 296 of 1,000.
2. **The tail is US stocks and missing holdings.** US stocks funds: median 140.9 hours, 90th percentile 548.8
   hours. Missing holdings: median 107.1, 90th percentile 339.0. Login or PIN: median 13.8.
3. **Customers chase.** 94.4% of US-stocks-funds tickets and 93.0% of missing-holdings tickets had a repeat
   contact, against 44.3% for other issues. The rate barely moves by month (stuck money 90.7% in October,
   89.2% in December).
4. **Today's queue:** 180 open tickets, 124 stuck money; 77 stuck-money tickets are past 72 hours with
   Rs 34,20,800 stuck; 99 of the 180 have missed their own next-update time.
5. **The hour-24 signals help a little.** On December tickets the risk score's AUC is 0.704 against 0.669 for
   the issue-type rule; of the 20% it flags first, 75.6% did breach, against 67.5% for the rule.

## Recommendations

1. **One ageing queue by issue type**, stuck money first, then oldest and highest rupees, flagged past 72 hours.
   Owner: CX operations. Impact: the 77 stuck-money tickets past 72 hours become a named list each morning.
   Test: shadow mode for two weeks next to today's queue; compare the 72-hour rate per 1,000.
2. **Show the customer the same state:** ticket age, owner team and a next-update time 24 hours after the last
   reply, kept even when nothing is fixed. Owner: product owner for in-app support. Impact: fewer chases (today
   5.06 contacts per stuck-money ticket past 72 hours). Test: A/B on new stuck-money tickets.
3. **Route by the hour-24 score:** money stuck plus no agent reply in 8 hours goes to a senior agent. Owner:
   support team leads. Test: one month, flagged tickets routed vs not, compare breach rates.

## SQL queries

| Query | Purpose | Rows |
|---|---|---|
| `breach_72h_per_1000` | Headline: unresolved after 72 h per 1,000, stuck money vs other | 2 |
| `breach_curve` | The same rate for 24 h, 48 h, 72 h, 5 days and 7 days | 10 |
| `resolution_by_type` | Median and 90th-percentile hours to resolve, by issue type (`percentile_cont`) | 6 |
| `repeat_contact_by_type` | Repeat-contact rate and hours between chases (`LAG`) | 6 |
| `ageing_heatmap` | Open tickets by issue type and age bucket | 24 |
| `open_queue` | Every open ticket ranked (`RANK()`), with owner, next promised update, overdue flag, risk score | 180 |
| `template_closures` | Guardrail: template closures and how often the customer came back | 4 |
| `weekly_trend` | Weekly stuck-money breach rate, week-on-week change (`LAG`), running total | 13 |

Python: `analysis.py` (pandas cross-check of the headline, repeat-contact cohorts, Tableau extracts, chart),
`model/escalation.py` (the risk score). Tableau: `tableau/dashboard_spec.md` and the extracts beside it.

## Walkthrough

1. In the customer view, tap the first ticket in the **With the fix** phone. You see its age, owner team,
   amount and the next promised update, or that the update is overdue and the ticket is with a senior agent.
2. Tap **Notify me at the next update**: the customer gets a time instead of a reason to chase.
3. In the **Today** phone, tap **Ask again** twice: each tap is another unanswered repeat contact.
4. Flip the switch to the **Groww team view**. Change **Promise to resolve within** to 48 hours: the rate per
   1,000 goes to 719 for stuck money, and more queue rows turn red.
5. Pick an **Issue type** and **Sort the queue** by highest risk. The heatmap, hours table and queue narrow.
6. **Check the numbers** links each figure to its SQL lines and CSV files.

## Tested with

`tests/test_project.py`, on Neon, each scenario loaded into its own scratch schema:

1. **Nothing breaches** (every ticket resolved within 10 hours): 0 per 1,000 for both groups, in SQL and pandas.
   Passed.
2. **All open, all stuck money** (4 tickets opened 5 days ago): stuck money 1,000 per 1,000, no "Other" row
   and no divide-by-zero; every queue row flagged and overdue. Passed.
3. **Template closure comes back** (1 of 2 template closures gets a later customer message): 50% came back for
   template closures, 0% for the rest; repeat contact 25%. Passed.

Plus: the data reproduces, every query returns rows on Neon, and the risk features only use the first 24 hours.

## How I used AI

Claude (Claude Code) wrote the generator, SQL, model, prototype and first drafts of this README and the report
from my plan. I checked: the headline is computed twice, in SQL on Neon and in a separate pandas function, and a
test fails if they disagree; every number here was copied from `analysis.py` output. One correction: the first
model gave "no agent reply in 24 hours" a negative weight, because almost every ticket gets some reply within
a day; I changed the signal to 8 hours, which matches the chat-wait complaints, and the weight became positive.

## Decisions

- **Synthetic data.** The review feed, Groww's grievance reports and NSE could not be fetched (see
  `project.json` dataSource.why), and ticket data is private. The generator is shaped to the dated cases; all
  rates are assumptions written in `generate_dataset.py`.
- **72 hours as the headline threshold,** from the idea's success metric; the team view lets you try 24 hours
  to 7 days.
- **Next-update promise = 24 hours after the last agent reply.** An overdue promise is shown to the customer as
  overdue, and the prototype then promises a senior-agent update within 4 hours. Both are my rules, not Groww's.
- **"Now" is fixed at 26 Dec 2026, 12:00** so the numbers reproduce; a live version would use the current time.
- **Stuck money = missing holdings, stuck funds and US stocks funds.** Activation is slow but no money is stuck.
- **Font:** Figtree (the design master's default); I could not check Groww's site font without web access.
  Groww green (#00d09c) is the accent with dark text, because white on that green fails AA contrast.
- **Customer mock is a phone,** because the complaints are about in-app chat.
- **Cluster master:** the issue types, queries and screen fit any broker (Zerodha, Upstox, Angel One, INDmoney).
  Company-specific parts are the evidence, the owner team names in `generate_dataset.py` and the copy.

## Limitations

- Synthetic data: real numbers will differ.
- Only template closures can reopen in the generator, so the template-closure guardrail shows a gap by
  construction; it is a metric to track, not a finding.
- The risk score is learned from the same assumptions that made the data; it shows the method, not real
  predictive power.
- No phone walk-through of the logged-in support flow (it needs an account); the journey comes from public
  reviews and help pages in RESEARCH.md.
- No cost per ticket: there is no public figure for agent cost or grievance penalties, so the business case is
  in contacts and rupees stuck. The weekly refresh job re-runs a scraper whose source refused access, so it will
  fail until the data has a live source.

## Reproduce

Needs a Postgres connection string in `.env` as `DATABASE_URL` (a free Neon database works).

```bash
pip install -r requirements.txt
python generate_dataset.py      # writes data/*.csv (fixed seed) and the risk scores
python helpers.py               # loads the CSVs into Postgres and runs every query in sql/queries.sql
python -m pytest -q
python analysis.py              # prints every number in this README, writes tableau/*.csv and report/heatmap.png
```
