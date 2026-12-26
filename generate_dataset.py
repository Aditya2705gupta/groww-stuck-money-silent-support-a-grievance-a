"""Synthetic support tickets for the stuck-money ageing tracker. Fixed seed, so it reproduces exactly.

Shaped to the dated public cases in RESEARCH.md problem-log row 1 (Play/App Store reviews, Oct-Dec 2026):
chat waits with no reply (15 Dec), shares missing from portfolio (14 Dec), chat + email + callbacks with no
proper response (8 Dec), US-stock money stuck with changing timelines (24 Nov), activation unresolved for
days (23 Oct). Row 6: login/PIN failures. Row 8: US-stock funding took 13 days (24 Nov).
Volumes, shares and resolution times below are assumptions, not Groww's numbers.
"""
import csv
import math
import random
from datetime import datetime, timedelta
from pathlib import Path

SEED = 42
DATA = Path(__file__).parent / "data"
START = datetime(2026, 10, 1)
AS_OF = datetime(2026, 12, 26, 12, 0)   # the snapshot moment; tickets opened later do not exist yet

# issue_type: (share of tickets, stuck money?, owner team, median hours to resolve, median rupees stuck)
ISSUES = {
    "missing_holdings": (0.10, True, "Demat ops", 66, 40000),
    "stuck_funds":      (0.18, True, "Payments ops", 44, 15000),
    "us_stocks_funds":  (0.06, True, "US stocks ops", 110, 50000),
    "activation":       (0.14, False, "KYC ops", 52, 0),
    "login":            (0.20, False, "App support", 9, 0),
    "other":            (0.32, False, "Support desk", 7, 0),
}
CHANNELS = (("chat", 0.6), ("email", 0.3), ("callback", 0.1))


def _pick(rng, pairs):
    return rng.choices([k for k, _ in pairs], [w for _, w in pairs])[0]


def generate(days: int = (AS_OF - START).days, per_day: float = 42) -> Path:
    rng = random.Random(SEED)
    DATA.mkdir(exist_ok=True)
    tickets, contacts = [], []
    types = [(k, v[0]) for k, v in ISSUES.items()]
    for d in range(days + 1):
        day = START + timedelta(days=d)
        n = round(per_day * rng.uniform(0.8, 1.2) * (1.15 if day >= datetime(2026, 12, 1) else 1))  # assumed December rise
        for _ in range(n):
            opened = day + timedelta(minutes=rng.randrange(7 * 60, 23 * 60))
            if opened >= AS_OF:
                continue
            issue = _pick(rng, types)
            _, stuck, team, median_h, median_amt = ISSUES[issue]
            channel = _pick(rng, CHANNELS)
            # First agent reply: chat queues are slow (the 30-minute wait), email slower.
            # A stalled case has no owner moving it: slow first reply, few updates, an anxious customer.
            stalled = rng.random() < (0.3 if stuck else 0.15)
            first_reply_h = rng.lognormvariate(math.log({"chat": 1.5, "email": 6, "callback": 4}[channel]), 1.0)
            first_reply_h *= 4 if stalled else 1
            template_first = rng.random() < (0.45 if stuck else 0.25)   # "please email us with your ticket ID"
            hours = rng.lognormvariate(math.log(median_h), 0.9)
            hours *= 1.6 if first_reply_h > 8 else 1                     # a late first reply drags the case
            hours *= 1.3 if template_first else 1
            hours *= 2.2 if stalled else 1
            hours = max(hours, first_reply_h + 0.2)
            resolved = opened + timedelta(hours=hours)
            if resolved > AS_OF:
                resolved = None
            closed_template = resolved is not None and rng.random() < (0.12 if stuck else 0.05)
            tid = len(tickets) + 1
            tickets.append({"ticket_id": tid, "opened_at": opened, "issue_type": issue, "stuck_money": stuck,
                            "amount_inr": round(rng.lognormvariate(math.log(median_amt), 0.8), -2) if stuck else "",
                            "first_channel": channel, "owner_team": team, "resolved_at": resolved or "",
                            "closed_with_template": closed_template})
            end = resolved or AS_OF
            msgs = [(opened, channel, "customer", False)]
            t = opened + timedelta(hours=first_reply_h)
            if t < end:
                msgs.append((t, channel, "agent", template_first))
            # While unresolved the customer chases on any channel (chat + email + callbacks): first after ~24 hours
            # (~12 if stalled), then less often as they lose hope (each gap 1.6x the last).
            t, gap = opened, 12 if stalled else 24
            while True:
                t += timedelta(hours=rng.expovariate(1 / gap))
                gap *= 1.6
                if t >= end:
                    break
                msgs.append((t, _pick(rng, CHANNELS), "customer", False))
                if rng.random() < (0.3 if stalled else 0.6):
                    msgs.append((t + timedelta(hours=rng.uniform(1, 12)), "email", "agent", rng.random() < 0.5))
            if resolved:
                msgs.append((resolved, channel, "agent", closed_template))
                if closed_template and rng.random() < 0.5:   # the template closure did not fix it
                    msgs.append((resolved + timedelta(hours=rng.uniform(2, 48)), "chat", "customer", False))
            for at, ch, who, tpl in sorted(m for m in msgs if m[0] < AS_OF):
                contacts.append({"contact_id": len(contacts) + 1, "ticket_id": tid, "contact_at": at,
                                 "channel": ch, "sender": who, "template_reply": tpl})
    out = _write("tickets", tickets)
    _write("contacts", contacts)
    return out


def _write(name, rows) -> Path:
    path = DATA / f"{name}.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: v.strftime("%Y-%m-%d %H:%M") if isinstance(v, datetime) else v for k, v in r.items()})
    return path


if __name__ == "__main__":
    print(f"wrote {generate()}")
    from model.escalation import main as score
    score()
