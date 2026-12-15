import re
import os
import config
import pandas as pd
from common.kalshi_client import KalshiClient
from common.parsing import candle_to_row, market_to_row

# Downloads every series with its category and volume
def download_series(client: KalshiClient):
    rows = []
    for series in client.get_all_series():
        rows.append({
            "series_ticker": series.get("ticker"),
            "title": series.get("title"),
            "category": series.get("category"),
            "frequency": series.get("frequency"),
            "volume": float(series.get("volume_fp") or series.get("volume") or 0)
        })
    series_df = pd.DataFrame(rows)
    series_df.to_csv(os.path.join(config.DATA_DIR, "series.csv"), index=False)
    print(f"Saved {len(series_df)} series to data/series.csv")

# Downloads every settled yes/no markets of the busiest series of each category
def download_markets(client: KalshiClient):
    series_df = pd.read_csv(os.path.join(config.DATA_DIR, "series.csv"))
    rows = []

    for category in config.CATEGORIES:
        busiest_series = (
            series_df[series_df["category"] == category]
            .sort_values("volume", ascending=False)
            .head(config.MAX_SERIES_PER_CATEGORY)
        )
        if busiest_series.empty:
            print(f"No series found for '{category}'")
            continue

        for _, series in busiest_series.iterrows():
            markets = client.get_settled_markets(series["series_ticker"], config.MAX_MARKETS_PER_SERIES)
            for market in markets:
                if market.get("market_type") == "binary": # keep only yes/no markets
                    rows.append(market_to_row(market, series["series_ticker"], category, series["title"]))
            print(f"{category} {series['series_ticker']} {len(markets)} settled markets")

    markets_df = pd.DataFrame(rows).drop_duplicates("ticker")
    markets_df.to_csv(os.path.join(config.DATA_DIR, "markets.csv"), index=False)
    print(f"Saved {len(markets_df)} markets to data/markets.csv")

# Downloads the hourly history of the specified markets in the last 30 days before close
def download_price_history(client: KalshiClient):
    markets_df = pd.read_csv(os.path.join(config.DATA_DIR, "markets.csv"))

    markets = markets_df[markets_df["outcome"].notna() & (markets_df["volume"] >= config.MIN_MARKET_VOLUME)]
    markets = markets[open_long_enough(markets)]
    markets = (
        markets.sort_values("volume", ascending=False)
        .groupby("category")
        .head(config.MAX_MARKETS_PER_CATEGORY)
    )

    to_download = [m for _, m in markets.iterrows() if not os.path.exists(candle_file(m["ticker"]))]
    print(f"{len(markets)} markets selected, {len(to_download)} not downloaded yet")

    for market in to_download:
        close_time = to_unix(market["close_time"])
        open_time = to_unix(market["open_time"])
        if close_time is None:
            continue
        start_time = close_time - config.DAYS_BEFORE_CLOSE * 24 * 3600
        if open_time is not None:
            start_time = max(start_time, open_time)

        try:
            candles = client.get_price_history(
                market["series_ticker"],
                market["ticker"],
                start_time,
                close_time,
                is_historical=(market["source"] == "historical")
            )
        except Exception as error:
            print(f"Skipped {market['ticker']}: {error}")
            continue

        rows = [candle_to_row(market["ticker"], candle) for candle in candles]
        pd.DataFrame(
            rows,
            columns=["ticker", "ts", "close", "mean", "yes_bid", "yes_ask","volume", "open_interest"]
        ).to_csv(candle_file(market["ticker"]), index=False)

# True for markets open at least MIN_MARKET_DAYS days
def open_long_enough(markets):
    opened = pd.to_datetime(markets["open_time"], utc=True, format="ISO8601")
    closed = pd.to_datetime(markets["close_time"], utc=True, format="ISO8601")
    return (closed - opened) >= pd.Timedelta(days=config.MIN_MARKET_DAYS)

# Removes unsafe characters from file name, called before saving
def candle_file(ticker, folder=config.CANDLES_DIR):
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", ticker)
    return os.path.join(folder, f"{safe_name}.csv")

# Converts Kalshi time
def to_unix(iso_time):
    if not isinstance(iso_time, str):
        return None
    return int(pd.Timestamp(iso_time).timestamp())
