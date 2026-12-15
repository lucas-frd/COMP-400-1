import sys
import os
import pandas as pd
import config
import glob
from common.download import open_long_enough

# Loads the downloaded markets
def load_markets():
    path = os.path.join(config.DATA_DIR, "markets.csv")
    if not os.path.exists(path):
        print("No data yet. Run: python run.py download")
        sys.exit()
    return pd.read_csv(path)

# Loads the hourly history
def load_candles():
    markets_df = load_markets()
    markets_df = markets_df[markets_df["category"].isin(config.CATEGORIES) & open_long_enough(markets_df)]
    markets_df = remove_midterm_markets(markets_df)

    files = sorted(glob.glob(os.path.join(config.CANDLES_DIR, "*.csv")))
    dfs = [pd.read_csv(f) for f in files]
    dfs = [t for t in dfs if len(t) > 0]
    if not dfs:
        print("No price history yet. Run: python run.py download")
        sys.exit()
    candles_df = pd.concat(dfs, ignore_index=True)

    candles_df = candles_df.merge(
        markets_df[["ticker", "category", "series_ticker", "event_ticker", "market_title", "outcome", "close_time"]],
        on="ticker", how="inner"
    )
    candles_df = candles_df.sort_values(["ticker", "ts"]).reset_index(drop=True)

    candles_df["time"] = pd.to_datetime(candles_df["ts"], unit="s", utc=True)
    close_time = pd.to_datetime(candles_df["close_time"], utc=True, format="ISO8601")
    candles_df["hours_to_close"] = (close_time - candles_df["time"]) / pd.Timedelta(hours=1)
    candles_df["price"] = best_price_estimate(candles_df)

    return candles_df

# We study the midterm elections separately
def remove_midterm_markets(markets):
    close_time = pd.to_datetime(markets["close_time"], utc=True, format="ISO8601")
    election_day = pd.Timestamp(config.ELECTION_DAY, tz="UTC")
    keep = (markets["category"] != "Elections") | (close_time < election_day)
    return markets.loc[keep]

# If there is no price for the current hour, we:
# Use the last traded price, if there is none we use the bid-ask midpoint if the spread is under 0.1
def best_price_estimate(candles):
    traded = candles["close"].fillna(candles["mean"])
    last_traded = traded.groupby(candles["ticker"]).ffill()

    spread = candles["yes_ask"] - candles["yes_bid"]
    midpoint = (candles["yes_ask"] + candles["yes_bid"]) / 2
    midpoint = midpoint.where(spread <= 0.1)

    return last_traded.fillna(midpoint)
