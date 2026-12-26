-- Every query starts with "-- name: <query_name>". helpers.py runs them by name.
-- Postgres (Neon). helpers.py sets the search_path to this project's schema, so use bare table names.
-- The CSVs load timestamps as text, so each query casts them. "Now" is the snapshot moment, 2026-12-26 12:00 IST
-- (shortcut: a fixed literal; swap for now() when the tables are fed by a live ticket system).
-- Stuck money = missing holdings, stuck funds, US stocks funds (tickets.stuck_money).

-- name: breach_72h_per_1000
-- Headline: of tickets at least 72 h old, how many were not resolved within 72 h, per 1,000.
WITH t AS (
  SELECT stuck_money, opened_at::timestamp AS opened, resolved_at::timestamp AS resolved
  FROM tickets
), eligible AS (
  SELECT stuck_money,
         COALESCE(resolved, TIMESTAMP '2026-12-26 12:00') - opened > INTERVAL '72 hours' AS breached
  FROM t
  WHERE opened <= TIMESTAMP '2026-12-26 12:00' - INTERVAL '72 hours'
)
SELECT CASE WHEN stuck_money THEN 'Stuck money' ELSE 'Other issues' END AS issue_group,
       COUNT(*) AS tickets,
       SUM(breached::int) AS breached,
       ROUND(1000.0 * AVG(breached::int)) AS per_1000
FROM eligible
GROUP BY stuck_money
ORDER BY stuck_money DESC;

-- name: breach_curve
-- The same rate for other SLA choices, so the team can see what a promise would cost.
WITH t AS (
  SELECT stuck_money, opened_at::timestamp AS opened,
         COALESCE(resolved_at::timestamp, TIMESTAMP '2026-12-26 12:00') - opened_at::timestamp AS took
  FROM tickets
)
SELECT s.sla_hours,
       CASE WHEN t.stuck_money THEN 'Stuck money' ELSE 'Other issues' END AS issue_group,
       COUNT(*) AS tickets,
       ROUND(1000.0 * AVG((t.took > make_interval(hours => s.sla_hours))::int)) AS per_1000
FROM (VALUES (24), (48), (72), (120), (168)) AS s(sla_hours)
JOIN t ON t.opened <= TIMESTAMP '2026-12-26 12:00' - make_interval(hours => s.sla_hours)
GROUP BY s.sla_hours, t.stuck_money
ORDER BY s.sla_hours, t.stuck_money DESC;

-- name: resolution_by_type
-- Median and 90th-percentile hours from first contact to resolution, by issue type (resolved tickets).
WITH t AS (
  SELECT issue_type, stuck_money, owner_team, resolved_at IS NULL AS is_open,
         EXTRACT(EPOCH FROM resolved_at::timestamp - opened_at::timestamp) / 3600 AS hours
  FROM tickets
)
SELECT issue_type, stuck_money, owner_team,
       COUNT(*) AS tickets,
       SUM(is_open::int) AS open_now,
       ROUND(percentile_cont(0.5) WITHIN GROUP (ORDER BY hours)::numeric, 1) AS median_hours,
       ROUND(percentile_cont(0.9) WITHIN GROUP (ORDER BY hours)::numeric, 1) AS p90_hours
FROM t
GROUP BY issue_type, stuck_money, owner_team
ORDER BY p90_hours DESC;

-- name: repeat_contact_by_type
-- Repeat contact: the customer had to write or call again. Gap between chases with LAG.
WITH c AS (
  SELECT ticket_id, contact_at::timestamp AS at,
         LAG(contact_at::timestamp) OVER (PARTITION BY ticket_id ORDER BY contact_at::timestamp) AS prev_at
  FROM contacts
  WHERE sender = 'customer'
), per_ticket AS (
  SELECT ticket_id, COUNT(*) AS customer_contacts,
         AVG(EXTRACT(EPOCH FROM at - prev_at) / 3600) AS hours_between
  FROM c
  GROUP BY ticket_id
)
SELECT t.issue_type, t.stuck_money,
       COUNT(*) AS tickets,
       ROUND(100.0 * AVG((p.customer_contacts >= 2)::int), 1) AS repeat_contact_pct,
       ROUND(AVG(p.customer_contacts), 2) AS contacts_per_ticket,
       ROUND(AVG(p.hours_between)::numeric, 1) AS hours_between_chases
FROM tickets t
JOIN per_ticket p USING (ticket_id)
GROUP BY t.issue_type, t.stuck_money
ORDER BY repeat_contact_pct DESC;

-- name: ageing_heatmap
-- Open tickets now, by issue type and age bucket: the ageing heatmap.
WITH open_t AS (
  SELECT issue_type, stuck_money,
         EXTRACT(EPOCH FROM TIMESTAMP '2026-12-26 12:00' - opened_at::timestamp) / 3600 AS age_hours
  FROM tickets
  WHERE resolved_at IS NULL
)
SELECT issue_type, stuck_money,
       CASE WHEN age_hours < 24 THEN '0-24 h'
            WHEN age_hours < 72 THEN '1-3 days'
            WHEN age_hours < 168 THEN '3-7 days'
            WHEN age_hours < 336 THEN '7-14 days'
            ELSE '14+ days' END AS age_bucket,
       CASE WHEN age_hours < 24 THEN 1 WHEN age_hours < 72 THEN 2 WHEN age_hours < 168 THEN 3
            WHEN age_hours < 336 THEN 4 ELSE 5 END AS bucket_order,
       COUNT(*) AS open_tickets
FROM open_t
GROUP BY 1, 2, 3, 4
ORDER BY issue_type, bucket_order;

-- name: open_queue
-- The working queue: every open ticket, oldest and highest-rupee first, with owner, next promised update,
-- escalation flag past 72 h and the escalation-risk score.
WITH last_agent AS (
  SELECT ticket_id, MAX(contact_at::timestamp) AS last_update
  FROM contacts WHERE sender = 'agent' GROUP BY ticket_id
), chases AS (
  SELECT ticket_id, COUNT(*) AS customer_contacts
  FROM contacts WHERE sender = 'customer' GROUP BY ticket_id
), q AS (
  SELECT t.ticket_id, t.issue_type, t.stuck_money, t.owner_team, t.first_channel,
         COALESCE(t.amount_inr, 0) AS amount_inr,
         t.opened_at::timestamp AS opened,
         ROUND((EXTRACT(EPOCH FROM TIMESTAMP '2026-12-26 12:00' - t.opened_at::timestamp) / 3600)::numeric, 1) AS age_hours,
         -- the promise shown to the customer: 24 h after the last agent update (or after opening)
         COALESCE(a.last_update, t.opened_at::timestamp) + INTERVAL '24 hours' AS next_update_due,
         COALESCE(c.customer_contacts, 0) AS customer_contacts,
         r.risk_score
  FROM tickets t
  LEFT JOIN last_agent a USING (ticket_id)
  LEFT JOIN chases c USING (ticket_id)
  LEFT JOIN risk_scores r USING (ticket_id)
  WHERE t.resolved_at IS NULL
)
SELECT ticket_id, issue_type, stuck_money, owner_team, first_channel, amount_inr, opened, age_hours,
       next_update_due, next_update_due < TIMESTAMP '2026-12-26 12:00' AS update_overdue,
       customer_contacts, risk_score,
       age_hours > 72 AS escalate,
       RANK() OVER (ORDER BY stuck_money DESC, age_hours DESC, amount_inr DESC) AS queue_rank
FROM q
ORDER BY queue_rank;

-- name: template_closures
-- Guardrail: tickets closed on a template reply, and how often the customer came back after the close.
WITH closed AS (
  SELECT t.ticket_id, t.stuck_money, t.closed_with_template, t.resolved_at::timestamp AS resolved
  FROM tickets t WHERE t.resolved_at IS NOT NULL
), came_back AS (
  SELECT DISTINCT c.ticket_id
  FROM contacts c JOIN closed USING (ticket_id)
  WHERE c.sender = 'customer' AND c.contact_at::timestamp > closed.resolved
)
SELECT CASE WHEN stuck_money THEN 'Stuck money' ELSE 'Other issues' END AS issue_group,
       closed_with_template,
       COUNT(*) AS closed_tickets,
       ROUND(100.0 * AVG((b.ticket_id IS NOT NULL)::int), 1) AS came_back_pct
FROM closed LEFT JOIN came_back b USING (ticket_id)
GROUP BY stuck_money, closed_with_template
ORDER BY stuck_money DESC, closed_with_template DESC;

-- name: weekly_trend
-- Weekly stuck-money tickets and their 72-hour breach rate, with week-on-week change (LAG) and a running total.
WITH t AS (
  SELECT date_trunc('week', opened_at::timestamp)::date AS week, opened_at::timestamp AS opened,
         COALESCE(resolved_at::timestamp, TIMESTAMP '2026-12-26 12:00') - opened_at::timestamp > INTERVAL '72 hours' AS breached
  FROM tickets
  WHERE stuck_money AND opened_at::timestamp <= TIMESTAMP '2026-12-26 12:00' - INTERVAL '72 hours'
), w AS (
  SELECT week, COUNT(*) AS tickets, SUM(breached::int) AS breached
  FROM t GROUP BY week
)
SELECT week, tickets, breached,
       ROUND(1000.0 * breached / tickets) AS per_1000,
       tickets - LAG(tickets) OVER (ORDER BY week) AS tickets_change,
       SUM(breached) OVER (ORDER BY week) AS breached_running_total
FROM w
ORDER BY week;
