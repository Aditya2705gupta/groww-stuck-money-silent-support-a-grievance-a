# Tableau dashboard spec

Aditya publishes this on Tableau Public from the extracts in this folder (written by `analysis.py` from the SQL
on Neon). Until then the README shows the static heatmap `report/heatmap.png`.

- **Data source:** `ageing_heatmap.csv`, `open_queue.csv`, `resolution_by_type.csv`, `breach_curve.csv`,
  `weekly_trend.csv`. No joins needed: each extract is one query's output. Relate `open_queue` and
  `ageing_heatmap` on `issue_type` for the shared filter.
- **Sheets:**
  - *Headline*: text, `breach_curve` where `sla_hours` = parameter *SLA hours* (default 72), `per_1000` by
    `issue_group`.
  - *Ageing heatmap*: highlight table, rows `issue_type`, columns `age_bucket` (sort by `bucket_order`),
    colour and label `SUM(open_tickets)`, single-hue grey-blue.
  - *Hours to resolve*: bar, rows `issue_type`, columns `median_hours` and `p90_hours` side by side.
  - *Open queue*: text table from `open_queue`, sorted by `queue_rank`: ticket, issue, owner, age_hours,
    amount_inr, next_update_due, risk_score; colour `update_overdue` amber.
  - *Weekly trend*: line, columns `week`, rows `per_1000` (stuck-money tickets).
- **Dashboard layout:** top: the headline (stuck money vs other per 1,000) and the *SLA hours* parameter;
  middle left: ageing heatmap; middle right: hours to resolve; bottom: open queue. Filter *issue_type* applies
  to heatmap, hours and queue.
- **Click steps:**
  1. Connect > Text file > `ageing_heatmap.csv`; add the other four CSVs as separate data sources.
  2. Create parameter *SLA hours* (integer: 24, 48, 72, 120, 168; default 72) and a calculated field
     `[sla_hours] = [SLA hours]` as a filter on the Headline sheet.
  3. Build the five sheets above; on the heatmap set Marks to Square and drag `open_tickets` to Colour and Label.
  4. New dashboard 1200 x 900; place sheets as in the layout; add `issue_type` filter "Apply to worksheets >
     Selected" for heatmap, hours and queue.
  5. Title: "Stuck-money support ageing (synthetic sample, 26 Dec 2026)". Publish to Tableau Public.
- **Published link:** not published yet.
