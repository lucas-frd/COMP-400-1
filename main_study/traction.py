import numpy as np
import pandas as pd
import config
from common.stats import mean_with_event_se

DAY = pd.Timedelta(days=1)

# Measures the traction (volume growth, open interest growth)
# By looking at the growth between the past week and the week before that
def traction_at(market_df, moment):
    days = config.NUM_TRACTION_DAYS
    before = market_df[market_df["time"] <= moment]
    if before.empty or before["time"].min() > moment - 2 * days * DAY:
        return {"volume_growth": np.nan, "oi_growth": np.nan}

    day_number = ((moment - before["time"]) // DAY).astype(int)
    daily = before.groupby(day_number)["volume"].sum().reindex(range(2 * days), fill_value=0)

    last_week = daily.loc[0:days - 1].sum()
    week_before = daily.loc[days:2 * days - 1].sum()
    volume_growth = np.log1p(last_week) - np.log1p(week_before) # log(1+x) used so days with zero volume don't break

    oi_up_to_now = before["open_interest"].dropna()
    oi_up_to_last_week = before.loc[before["time"] <= moment - days * DAY, "open_interest"].dropna()
    oi_growth = np.nan
    if len(oi_up_to_now) > 0 and len(oi_up_to_last_week) > 0:
        oi_growth = np.log1p(oi_up_to_now.iloc[-1]) - np.log1p(oi_up_to_last_week.iloc[-1])

    return {"volume_growth": volume_growth, "oi_growth": oi_growth}

# Computes traction for each market up to its price snapshot
def traction_at_snapshot(candles_df, snapshot_df):
    snapshot_time = snapshot_df.set_index("ticker")["time"]
    markets = {ticker: market for ticker, market in candles_df.groupby("ticker")}

    rows = []
    for ticker, ts in snapshot_time.items():
        measures = traction_at(markets[ticker], ts)
        rows.append({
            "ticker": ticker,
            "volume_growth": measures["volume_growth"],
            "oi_growth": measures["oi_growth"]
        })

    df = snapshot_df.merge(pd.DataFrame(rows), on="ticker")
    low, high = config.UNCERTAIN_PRICE_RANGE
    df["still_uncertain"] = df["price"].between(low, high, inclusive="neither")
    return df

# For each category, markets with more/less traction than its median
def compare_groups(df):
    uncertain = df[df["still_uncertain"] & df["volume_growth"].notna()].copy()
    median = uncertain.groupby("category")["volume_growth"].transform("median")
    uncertain["traction"] = np.where(uncertain["volume_growth"] > median, "more traction", "less traction")

    rows = []
    for (category, group), markets in uncertain.groupby(["category", "traction"]):
        average, se, n_events = mean_with_event_se(markets["brier"], markets["event_ticker"])
        rows.append({
            "category": category,
            "traction": group,
            "markets": len(markets),
            "events": n_events,
            "median_volume_growth": markets["volume_growth"].median(),
            "median_oi_growth": markets["oi_growth"].median(),
            "average_price": markets["price"].mean(),
            "average_brier": average,
            "standard_error": se
        })
    return pd.DataFrame(rows)
