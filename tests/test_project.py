import os
import sys
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).parent.parent))
from analysis import breach_per_1000  # noqa: E402
from generate_dataset import generate  # noqa: E402
from helpers import SCHEMA, engine, load, queries, run  # noqa: E402
from model.escalation import features  # noqa: E402

neon = pytest.mark.skipif(not os.environ.get("DATABASE_URL") and not (Path(__file__).parent.parent / ".env").exists(),
                          reason="needs DATABASE_URL (Neon)")
AS_OF = pd.Timestamp("2026-12-26 12:00")


def test_data_reproduces():
    assert generate().read_text() == generate().read_text()


def test_queries_are_named():
    assert len(queries()) >= 6, "sql/queries.sql needs 6-10 named queries"


@neon
def test_every_query_runs_on_neon():
    generate()
    load()
    for name in queries():
        assert len(run(name)), f"{name} returned no rows"


# --- Three scenarios that differ from the main data (PLAN.md), each in its own schema on Neon ---

def _ts(hours_before_as_of):
    return (AS_OF - pd.Timedelta(hours=hours_before_as_of)).strftime("%Y-%m-%d %H:%M")


def _scenario(tickets, contacts, query):
    """Load the two tables into a scratch schema, run one named query there, drop the schema."""
    schema = f"{SCHEMA}_scenario"
    eng = engine()
    with eng.begin() as con:
        con.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE; CREATE SCHEMA "{schema}"'))
        for name, df in {"tickets": tickets, "contacts": contacts,
                         "risk_scores": pd.DataFrame({"ticket_id": [0], "risk_score": [0]})}.items():
            df.to_sql(name, con, schema=schema, index=False)
    try:
        with eng.begin() as con:
            con.execute(text(f'SET LOCAL search_path TO "{schema}"'))
            return pd.read_sql(text(queries()[query]), con)
    finally:
        with eng.begin() as con:
            con.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))


def _tickets(n, opened_h, resolved_h, stuck, template=False):
    return pd.DataFrame({"ticket_id": range(1, n + 1), "opened_at": [_ts(opened_h)] * n,
                         "issue_type": ["stuck_funds" if stuck else "login"] * n, "stuck_money": [stuck] * n,
                         "amount_inr": [20000.0 if stuck else None] * n, "first_channel": ["chat"] * n,
                         "owner_team": ["Payments ops"] * n,
                         "resolved_at": [_ts(resolved_h) if resolved_h is not None else None] * n,
                         "closed_with_template": [template] * n})


def _opening(t):
    return pd.DataFrame({"contact_id": t["ticket_id"], "ticket_id": t["ticket_id"], "contact_at": t["opened_at"],
                         "channel": "chat", "sender": "customer", "template_reply": False})


@neon
def test_scenario_nothing_breaches():
    t = pd.concat([_tickets(5, 200, 195, True), _tickets(5, 200, 192, False).assign(ticket_id=range(6, 11))])
    out = _scenario(t, _opening(t), "breach_72h_per_1000").set_index("issue_group")
    assert out["per_1000"].tolist() == [0, 0]
    assert breach_per_1000(t) == {"Stuck money": 0, "Other issues": 0}


@neon
def test_scenario_all_open_all_stuck():
    t = _tickets(4, 120, None, True)
    out = _scenario(t, _opening(t), "breach_72h_per_1000")
    assert out.to_dict("records") == [{"issue_group": "Stuck money", "tickets": 4, "breached": 4, "per_1000": 1000}]
    q = _scenario(t, _opening(t), "open_queue")
    assert q["escalate"].all() and q["update_overdue"].all() and len(q) == 4


@neon
def test_scenario_template_closure_comes_back():
    t = pd.concat([_tickets(2, 100, 90, True, template=True), _tickets(2, 100, 90, True).assign(ticket_id=[3, 4])])
    c = pd.concat([_opening(t), pd.DataFrame({"contact_id": [10], "ticket_id": [1], "contact_at": [_ts(80)],
                                              "channel": ["chat"], "sender": ["customer"], "template_reply": [False]})])
    out = _scenario(t, c, "template_closures").set_index("closed_with_template")
    assert out.loc[True, "came_back_pct"] == 50.0 and out.loc[False, "came_back_pct"] == 0.0
    rep = _scenario(t, c, "repeat_contact_by_type")
    assert rep["repeat_contact_pct"].iloc[0] == 25.0   # 1 of 4 tickets had a second customer contact


def test_risk_features_use_first_24_hours_only():
    t = _tickets(1, 100, None, True)
    late = pd.DataFrame({"contact_id": [1, 2], "ticket_id": [1, 1], "contact_at": [_ts(100), _ts(60)],
                         "channel": "chat", "sender": ["customer", "agent"], "template_reply": [False, True]})
    f = features(t, late).iloc[0]
    assert f["slow_first_reply"] and not f["template_reply_24h"] and f["breached"] and f["labelled"]
