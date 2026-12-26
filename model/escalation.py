"""Escalation-risk score: will a ticket still be unresolved at 72 hours, judged from its first 24 hours?

Six yes/no signals a support lead can read off the ticket at hour 24. Baseline: the rule "stuck-money issue
type". Model: logistic regression on the six signals, shown as points (log-odds x 10) so anyone can add them up.
Time split: train on tickets opened in Oct-Nov 2026, test on December. Writes data/risk_scores.csv and
model/metrics.json.
"""
import json
from pathlib import Path

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parent.parent
AS_OF = pd.Timestamp("2026-12-26 12:00")
SPLIT = pd.Timestamp("2026-12-01")
SIGNALS = {
    "stuck_money": "Money or shares are stuck",
    "high_amount": "Rs 25,000 or more stuck",
    "chat_first": "Started in chat",
    "slow_first_reply": "No agent reply in 8 h",
    "template_reply_24h": "Template reply in 24 h",
    "chased_24h": "Customer chased in 24 h",
}


def features(tickets: pd.DataFrame, contacts: pd.DataFrame, as_of=AS_OF) -> pd.DataFrame:
    """One row per ticket still open 24 hours after opening (or still open now, if younger)."""
    t = tickets.copy()
    t["opened_at"] = pd.to_datetime(t["opened_at"])
    t["resolved_at"] = pd.to_datetime(t["resolved_at"])
    hrs = (t["resolved_at"].fillna(as_of) - t["opened_at"]).dt.total_seconds() / 3600
    t = t[hrs > 24].copy()   # resolved inside a day: nothing to score
    c = contacts.merge(t[["ticket_id", "opened_at"]], on="ticket_id")
    c = c[pd.to_datetime(c["contact_at"]) <= c["opened_at"] + pd.Timedelta(hours=24)]
    t["stuck_money"] = t["stuck_money"].astype(bool)
    t["high_amount"] = pd.to_numeric(t["amount_inr"]).fillna(0) >= 25000
    t["chat_first"] = t["first_channel"] == "chat"
    fast = c[(c["sender"] == "agent") & (pd.to_datetime(c["contact_at"]) <= c["opened_at"] + pd.Timedelta(hours=8))]
    t["slow_first_reply"] = ~t["ticket_id"].isin(fast["ticket_id"])
    t["template_reply_24h"] = t["ticket_id"].isin(c[(c["sender"] == "agent") & c["template_reply"].astype(bool)]["ticket_id"])
    t["chased_24h"] = t["ticket_id"].map(c[c["sender"] == "customer"].groupby("ticket_id").size()).fillna(0) >= 2
    # Label: not resolved within 72 hours. Known only for tickets at least 72 hours old.
    t["labelled"] = t["opened_at"] <= as_of - pd.Timedelta(hours=72)
    t["breached"] = hrs[t.index] > 72
    return t


def fit(f: pd.DataFrame) -> dict:
    lab = f[f["labelled"]]
    train, test = lab[lab["opened_at"] < SPLIT], lab[lab["opened_at"] >= SPLIT]
    X = list(SIGNALS)
    m = LogisticRegression().fit(train[X].astype(int), train["breached"])
    p = m.predict_proba(test[X].astype(int))[:, 1]
    top = test.assign(p=p).nlargest(max(1, len(test) // 5), "p")
    base_top = test.sort_values("stuck_money", ascending=False, kind="stable").head(len(top))
    return {
        "model": m,
        "metrics": {
            "train_tickets": len(train), "test_tickets": len(test),
            "test_breach_rate": round(float(test["breached"].mean()), 3),
            "baseline_auc": round(float(roc_auc_score(test["breached"], test["stuck_money"].astype(int))), 3),
            "model_auc": round(float(roc_auc_score(test["breached"], p)), 3),
            "top20_breach_rate_model": round(float(top["breached"].mean()), 3),
            "top20_breach_rate_baseline": round(float(base_top["breached"].mean()), 3),
            "points": {SIGNALS[k]: int(round(c * 10)) for k, c in zip(X, m.coef_[0])},
            "intercept_points": int(round(m.intercept_[0] * 10)),
        },
    }


def main() -> dict:
    tickets = pd.read_csv(ROOT / "data" / "tickets.csv")
    contacts = pd.read_csv(ROOT / "data" / "contacts.csv")
    f = features(tickets, contacts)
    out = fit(f)
    f["risk_score"] = (out["model"].predict_proba(f[list(SIGNALS)].astype(int))[:, 1] * 100).round().astype(int)
    f[["ticket_id", "risk_score"]].to_csv(ROOT / "data" / "risk_scores.csv", index=False)
    (ROOT / "model" / "metrics.json").write_text(json.dumps(out["metrics"], indent=2) + "\n")
    print(json.dumps(out["metrics"], indent=2))
    return out["metrics"]


if __name__ == "__main__":
    main()
