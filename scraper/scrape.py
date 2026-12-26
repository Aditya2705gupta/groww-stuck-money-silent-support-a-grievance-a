"""Scrape recent App Store (India) reviews for Groww and two broker competitors into data/live/*.csv.

Source: Apple's public customer-review RSS feed (JSON), listed in workflow/data/live_sources.md.
polite.get checks robots.txt and waits between requests. Reviewer names are dropped (personal data).
Run: .venv/bin/python scraper/scrape.py

Status 2026-12-26: refused. itunes.apple.com/robots.txt disallows /search* and /*/rss/*, so polite.get raises
PermissionError and the project uses synthetic data (see project.json dataSource). Kept as a record.
"""
import csv
from datetime import datetime, timezone
from pathlib import Path

try:
    from scraper import polite
except ImportError:  # run as a script
    import polite

OUT = Path(__file__).resolve().parent.parent / "data" / "live"
APPS = {"Groww": "groww", "Zerodha Kite": "zerodha kite", "Upstox": "upstox"}
SEARCH = "https://itunes.apple.com/search?term={}&country=in&entity=software&limit=5"
FEED = "https://itunes.apple.com/in/rss/customerreviews/page={}/id={}/sortby=mostrecent/json"


def save(name: str, rows: list[dict]) -> Path:
    """Write rows to data/live/<name>.csv with a fetched_at column."""
    if not rows:
        raise SystemExit(f"{name}: no rows scraped; the page may have changed")
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    path = OUT / f"{name}.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=[*rows[0].keys(), "fetched_at"])
        w.writeheader()
        w.writerows({**r, "fetched_at": stamp} for r in rows)
    return path


def app_info(brand: str, term: str) -> dict:
    """First search hit whose name contains the brand's first word (Search API, India store)."""
    hits = polite.get(SEARCH.format(term.replace(" ", "+"))).json()["results"]
    key = brand.split()[0].lower()
    a = next(h for h in hits if key in h["trackName"].lower())
    return {"app": brand, "app_id": a["trackId"], "track_name": a["trackName"], "seller": a.get("sellerName", ""),
            "avg_rating": a.get("averageUserRating"), "rating_count": a.get("userRatingCount"),
            "current_version": a.get("version")}


def reviews(app: dict) -> list[dict]:
    rows = []
    for page in range(1, 11):  # the feed serves at most 10 pages of 50
        entries = polite.get(FEED.format(page, app["app_id"])).json().get("feed", {}).get("entry", [])
        if isinstance(entries, dict):
            entries = [entries]
        got = [e for e in entries if "im:rating" in e]  # skip the app-summary entry
        if not got:
            break
        rows += [{"app": app["app"], "review_id": e["id"]["label"], "date": e["updated"]["label"][:10],
                  "rating": int(e["im:rating"]["label"]), "version": e["im:version"]["label"],
                  "title": e["title"]["label"].strip(), "text": " ".join(e["content"]["label"].split())}
                 for e in got]
    return rows


def main() -> None:
    apps = [app_info(b, t) for b, t in APPS.items()]
    save("apps", apps)
    rows = [r for a in apps for r in reviews(a)]
    save("reviews", rows)
    for a in apps:
        n = sum(r["app"] == a["app"] for r in rows)
        print(f"{a['app']} ({a['track_name']}, id {a['app_id']}): {n} reviews")


if __name__ == "__main__":
    main()
