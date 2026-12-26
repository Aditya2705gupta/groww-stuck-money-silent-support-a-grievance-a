"""Every number used in README, the report and project.json, from the SQL on Neon plus a pandas cross-check.
Also writes the Tableau extracts (tableau/*.csv) and the static heatmap (report/heatmap.png).
Run after helpers.py: .venv/bin/python analysis.py
"""
import json
from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from helpers import ROOT, engine, run  # noqa: E402

AS_OF = pd.Timestamp("2026-12-26 12:00")
LABELS = {"missing_holdings": "Missing holdings", "stuck_funds": "Stuck funds", "us_stocks_funds": "US stocks funds",
          "activation": "Account activation", "login": "Login or PIN", "other": "Other"}


def breach_per_1000(tickets: pd.DataFrame, hours: int = 72) -> dict:
    """pandas version of breach_72h_per_1000, to cross-check the SQL."""
    t = tickets.assign(opened=pd.to_datetime(tickets["opened_at"]), resolved=pd.to_datetime(tickets["resolved_at"]))
    t = t[t["opened"] <= AS_OF - pd.Timedelta(hours=hours)]
    took = (t["resolved"].fillna(AS_OF) - t["opened"]).dt.total_seconds() / 3600
    rate = (took > hours).groupby(t["stuck_money"].astype(bool)).mean()
    return {("Stuck money" if k else "Other issues"): round(1000 * v) for k, v in rate.items()}


def repeat_cohorts(contacts: pd.DataFrame, tickets: pd.DataFrame) -> pd.DataFrame:
    """Repeat-contact rate by the month the ticket opened and whether money was stuck."""
    n = contacts[contacts["sender"] == "customer"].groupby("ticket_id").size().rename("customer_contacts")
    t = tickets.join(n, on="ticket_id")
    t["month"] = pd.to_datetime(t["opened_at"]).dt.strftime("%b")
    return (t.assign(repeat=t["customer_contacts"] >= 2)
             .groupby(["month", "stuck_money"], sort=False)["repeat"].mean().mul(100).round(1).unstack())


def contacts_by_breach(contacts: pd.DataFrame, tickets: pd.DataFrame) -> dict:
    """Workload: customer contacts per ticket, tickets past 72 h vs resolved inside 72 h (tickets >= 72 h old)."""
    n = contacts[contacts["sender"] == "customer"].groupby("ticket_id").size().rename("n")
    t = tickets.join(n, on="ticket_id").assign(opened=lambda d: pd.to_datetime(d["opened_at"]),
                                                resolved=lambda d: pd.to_datetime(d["resolved_at"]))
    t = t[t["opened"] <= AS_OF - pd.Timedelta(hours=72)]
    t["past_72h"] = (t["resolved"].fillna(AS_OF) - t["opened"]) > pd.Timedelta(hours=72)
    g = t.groupby(["stuck_money", "past_72h"])["n"].mean().round(2)
    return {f"{'stuck' if s else 'other'}_{'past' if p else 'within'}_72h": float(v) for (s, p), v in g.items()}


def heatmap(df: pd.DataFrame, path: Path) -> None:
    grid = df.pivot_table(index="issue_type", columns="age_bucket", values="open_tickets", fill_value=0)
    grid = grid.reindex(index=list(LABELS), columns=["0-24 h", "1-3 days", "3-7 days", "7-14 days", "14+ days"], fill_value=0)
    fig, ax = plt.subplots(figsize=(7, 3.4), dpi=160)
    ax.imshow(grid.values, cmap="Blues", aspect="auto")
    ax.set_xticks(range(grid.shape[1]), grid.columns)
    ax.set_yticks(range(grid.shape[0]), [LABELS[i] for i in grid.index])
    for (r, c), v in pd.DataFrame(grid.values).stack().items():
        ax.text(c, r, int(v), ha="center", va="center", fontsize=9, color="white" if v > grid.values.max() / 2 else "#0a1317")
    ax.set_title("Open tickets by issue type and age (synthetic sample, 26 Dec 2026)", fontsize=10, loc="left")
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    fig.tight_layout()
    fig.savefig(path)


def main() -> dict:
    eng = engine()
    tickets = pd.read_csv(ROOT / "data" / "tickets.csv")
    contacts = pd.read_csv(ROOT / "data" / "contacts.csv")
    views = {n: run(n, eng) for n in ["breach_72h_per_1000", "breach_curve", "resolution_by_type",
                                      "repeat_contact_by_type", "ageing_heatmap", "open_queue",
                                      "template_closures", "weekly_trend"]}
    head = views["breach_72h_per_1000"].set_index("issue_group")
    assert {k: int(v) for k, v in head["per_1000"].items()} == breach_per_1000(tickets), "SQL and pandas disagree"
    q = views["open_queue"]
    out = {
        "tickets": len(tickets), "contacts": len(contacts),
        "breach_72h_per_1000": head[["tickets", "breached", "per_1000"]].astype(int).to_dict("index"),
        "breach_curve": views["breach_curve"].astype({"per_1000": int}).to_dict("records"),
        "resolution_by_type": views["resolution_by_type"][["issue_type", "tickets", "open_now", "median_hours", "p90_hours"]].to_dict("records"),
        "repeat_contact_by_type": views["repeat_contact_by_type"][["issue_type", "repeat_contact_pct", "contacts_per_ticket", "hours_between_chases"]].to_dict("records"),
        "template_closures": views["template_closures"].to_dict("records"),
        "open_now": len(q), "open_stuck_money": int(q["stuck_money"].sum()),
        "open_past_72h": int(q["escalate"].sum()), "open_stuck_past_72h": int((q["escalate"] & q["stuck_money"]).sum()),
        "stuck_rupees_past_72h": int(q.loc[q["escalate"] & q["stuck_money"], "amount_inr"].sum()),
        "update_overdue": int(q["update_overdue"].sum()),
        "customer_contacts_by_breach": contacts_by_breach(contacts, tickets),
        "repeat_cohorts_pct":repeat_cohorts(contacts, tickets).rename(columns={True: "stuck", False: "other"}).to_dict("index"),
        "weekly_trend_last4": views["weekly_trend"].tail(4).assign(week=lambda d: d["week"].astype(str)).to_dict("records"),
        "model": json.loads((ROOT / "model" / "metrics.json").read_text()),
    }
    (ROOT / "tableau").mkdir(exist_ok=True)
    for n in ["ageing_heatmap", "open_queue", "resolution_by_type", "breach_curve", "weekly_trend"]:
        views[n].to_csv(ROOT / "tableau" / f"{n}.csv", index=False)
    heatmap(views["ageing_heatmap"], ROOT / "report" / "heatmap.png")
    print(json.dumps(out, indent=2, default=str))
    return out


if __name__ == "__main__":
    main()
