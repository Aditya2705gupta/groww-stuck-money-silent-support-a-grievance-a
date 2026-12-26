# Plan: stuck-money support ageing tracker (Groww, Investing cluster master)

## Who uses it
The CX / support operations lead at Groww, with the grievance and compliance team (cases that can go to SEBI
SCORES or SMART ODR) and the product owners of portfolio, payments and US stocks. They open it each morning
to see which stuck-money tickets are oldest, who owns them and which ones will breach next.

## The one question
How many support tickets are still unresolved after 72 hours, per 1,000 tickets, and is it worse when the
customer's money or shares are stuck than for other issues?

## Data model (synthetic, fixed seed, as of 2026-12-26 12:00 IST)
No public ticket data exists, so the sample is synthetic and shaped to the dated cases in RESEARCH.md row 1
(chat waits, missing shares, stuck US-stock money, activation delays, login failures, Oct–Dec 2026).

- `tickets.csv`: one row per ticket. ticket_id, opened_at, issue_type, stuck_money (bool), amount_inr (stuck
  money only), first_channel (chat, email, callback), owner_team, resolved_at (blank if open),
  closed_with_template (bool).
- `contacts.csv`: one row per message. contact_id, ticket_id, contact_at, channel, sender (customer, agent),
  template_reply (bool).
- `risk_scores.csv`: written by `model/escalation.py`. ticket_id, risk_score (0–100) from signals in the first
  24 hours.

Issue types: missing holdings, stuck funds (add money / withdrawal), US stocks funds (stuck money), account
activation, login or PIN, other. Volume shares and resolution times are assumptions, written in
`generate_dataset.py` and in README "Decisions".

## Analysis
- SQL (`sql/queries.sql`, Postgres on Neon): ticket-to-contact-to-resolution joins, ageing buckets, 72-hour
  breach per 1,000 (stuck money vs other), breach curve across SLA choices (24–168 h), median and p90 hours by
  issue type (`percentile_cont`), repeat-contact rate, weekly trend with LAG, the open queue ranked oldest and
  highest-rupee first with an escalation flag and the next promised update.
- Python: `analysis.py` checks the SQL headline against pandas, builds the repeat-contact cohorts, exports
  Tableau extracts and the static heatmap chart.
- Model: `model/escalation.py`. Will a ticket still be open at 72 hours, judged from its first 24 hours?
  Baseline: "stuck-money issue type" rule. Model: logistic regression on 6 yes/no signals, shown as points.
  Time split: train on tickets opened in Oct–Nov, test on December. Metrics: AUC and the share of real
  breaches in the top 20% flagged.

## Prototype screen
One page. Customer view: two phones, today's support chat (no reply, asked to email) and the fix, a ticket
card that shows the same age, owner and next promised update the team sees. Team view: the ageing tracker:
the headline per 1,000, an SLA picker that recomputes it, an issue-type filter, the ageing heatmap, the open
queue sorted oldest / highest rupees / risk, and "Check the numbers".

## Three test scenarios (differ from the main data)
1. No ticket ever breaches: every ticket resolved within 10 hours → breach per 1,000 is 0 for both groups.
2. All open, all stuck money: tickets opened 5 days ago, none resolved → stuck-money breach 1,000, other has no
   tickets (no row, no divide by zero).
3. Template closures: a ticket closed on a template reply with a later customer contact counts as a repeat
   contact and shows up in the template-closure guardrail.

## Headline number
Tickets still unresolved after 72 hours per 1,000 tickets: stuck money vs other issues (from
`breach_72h_per_1000`).
