import pandas as pd

import config
from common.stats import mean_with_event_se
from common.load import remove_midterm_markets

# Return dataframe with market, last price and brier score 1 week before close
def price_one_week_before_close(candles_df):
    before_cutoff = candles_df[
        (candles_df["hours_to_close"] >= config.HOURS_BEFORE_CLOSE)
        & candles_df["price"].notna()
        & candles_df["outcome"].notna()
    ]
    snapshot_df = before_cutoff.sort_values("ts").groupby("ticker").tail(1)
    snapshot_df["brier"] = (snapshot_df["price"] - snapshot_df["outcome"]) ** 2
    return snapshot_df[["ticker", "category", "event_ticker", "ts", "time", "price", "outcome", "brier"]].reset_index(drop=True)

# For each category and 10 cent price bucket, compares average price vs average outcome
def calibration_table(snapshot_df):
    bucket_edges = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    bucket = pd.cut(snapshot_df["price"], bucket_edges, include_lowest=True)

    df = (
        snapshot_df.groupby(["category", bucket], observed=True)
        .agg(
            markets=("ticker", "count"),
            average_price=("price", "mean"),
            share_resolved_yes=("outcome", "mean")
        )
        .reset_index()
    )
    return df

# Size of the sample in each category
def sample_by_category(markets_df, snapshot_df):
    markets_df = markets_df[markets_df["category"].isin(config.CATEGORIES)]
    markets_df = remove_midterm_markets(markets_df)
    low, high = config.UNCERTAIN_PRICE_RANGE
    rows = []
    for category in config.CATEGORIES:
        settled = markets_df[markets_df["category"] == category]
        sample = snapshot_df[snapshot_df["category"] == category]
        rows.append({
            "category": category,
            "group": "social" if category in config.HIGH_SOCIAL_EXPOSURE_CATEGORIES else "control",
            "settled_markets": len(settled),
            "events": settled["event_ticker"].nunique(),
            "analysis_sample": len(sample),
            "events_in_sample": sample["event_ticker"].nunique(),
            "priced_10_90": sample["price"].between(low, high, inclusive="neither").sum()
        })
    return pd.DataFrame(rows)

# Computes YES bias per category (average outcome - average price)
def overall_bias(snapshot_df):
    rows = []
    for category, markets in snapshot_df.groupby("category"):
        average, se, n_events = mean_with_event_se(markets["outcome"] - markets["price"], markets["event_ticker"])
        longshots = markets[markets["price"] <= 0.10]
        rows.append({
            "category": category,
            "markets": len(markets),
            "events": n_events,
            "yes_minus_price": average,
            "standard_error": se,
            "longshots": len(longshots),
            "longshot_average_price": longshots["price"].mean(),
            "longshot_share_resolved_yes": longshots["outcome"].mean()
        })
    return pd.DataFrame(rows)
