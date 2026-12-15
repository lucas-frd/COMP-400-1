import pandas as pd
import requests
import config
import os

GAMMA_API = "https://gamma-api.polymarket.com"

# Downloads every event under a tag
def fetch_events_for_tag(session, tag):
    start, end = config.POLYMARKET_COMMENT_STUDY_PERIOD
    params = {
        "tag_slug": tag,
        "closed": "true",
        "limit": 100,
        "end_date_min": f"{start}T00:00:00Z",
        "end_date_max": f"{end}T23:59:59Z"
    }
    events = []
    while True:
        response = session.get(f"{GAMMA_API}/events/keyset", params=params, timeout=30)
        response.raise_for_status()
        page = response.json()
        for event in page["events"]:
            event_tags = {t.get("slug") for t in (event.get("tags") or [])}
            if tag in event_tags: # keep only events that actually carry the tag
                events.append(event)
        if not page.get("next_cursor"): # no cursor means this was the last page
            break
        params["after_cursor"] = page["next_cursor"]
    return events

# Runs the downloader for every tag of every category and saves into a csv
def download_exposure():
    session = requests.Session()
    rows = []
    for category, tags in config.POLYMARKET_COMMENT_TAGS.items():
        for tag in tags:
            events = fetch_events_for_tag(session, tag)
            for event in events:
                rows.append({
                    "category": category,
                    "tag": tag,
                    "event_id": event.get("id"),
                    "title": event.get("title"),
                    "end_date": event.get("endDate"),
                    "comments": event.get("commentCount"),
                    "volume": event.get("volume")
                })
    df = pd.DataFrame(rows)
    df = df.drop_duplicates(["category", "event_id"])
    df.to_csv(os.path.join(config.DATA_DIR, "polymarket_exposure.csv"), index=False)
    return df

# For each category, share of events with at least one comment and number of comments per 100k traded
def summarize_exposure(df):
    df["comments"] = pd.to_numeric(df["comments"], errors="coerce").fillna(0)
    df["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0)
    social_categories = set(config.HIGH_SOCIAL_EXPOSURE_CATEGORIES)

    rows = []
    for category, events in df.groupby("category"):
        comments = events["comments"].to_numpy()
        volume = events["volume"].to_numpy()
        rows.append({
            "category": category,
            "group": "social" if category in social_categories else "control",
            "events": len(events),
            "share_commented": (comments > 0).mean(),
            "per_100k": comments.sum() / volume.sum() * 100_000
        })
    return pd.DataFrame(rows).sort_values("share_commented", ascending=False)
