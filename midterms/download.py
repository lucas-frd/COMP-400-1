import os
import config
import pandas as pd
from common.kalshi_client import KalshiClient
from common.download import candle_file, to_unix
from common.parsing import candle_to_row, market_to_row

# Filter markets based on if they match the keywords to be part of the midterm analysis
MIDTERM_WORDS = ["senate", "house", "governor", "congress", "midterm", "balance of power", "seats"]
EXCLUDED_WORDS = ["primary", "nominee", "2028"]

# Returns the busiest Elections series about the midterms
def midterm_series():
    series_df = pd.read_csv(os.path.join(config.DATA_DIR, "series.csv"))
    series_df["title_lower"] = series_df["title"].fillna("").str.lower()
    midterm_df = series_df[series_df["category"] == "Elections"]
    midterm_df = midterm_df[midterm_df["title_lower"].str.contains("|".join(MIDTERM_WORDS))]
    midterm_df = midterm_df[~midterm_df["title_lower"].str.contains("|".join(EXCLUDED_WORDS))]
    return midterm_df.sort_values("volume", ascending=False).head(config.MIDTERM_SERIES)

# Downloads the settled markets of these series that closed on or after election day
def download_midterm_markets(client: KalshiClient):
    election_day = pd.Timestamp(config.ELECTION_DAY, tz="UTC")
    rows = []

    for _, series in midterm_series().iterrows():
        markets = client.get_settled_markets(series["series_ticker"], config.MAX_MARKETS_PER_SERIES)
        for market in markets:
            if market.get("market_type") not in (None, "binary"): # keep only yes/no markets
                continue
            row = market_to_row(market, series["series_ticker"], series["category"], series["title"])
            close_time = pd.to_datetime(row["close_time"], utc=True, errors="coerce", format="ISO8601")
            if pd.notna(close_time) and close_time >= election_day: # ignore any earlier elections
                rows.append(row)

    markets_df = pd.DataFrame(rows).drop_duplicates("ticker")
    markets_df.to_csv(os.path.join(config.MIDTERMS_DIR, "markets.csv"), index=False)

# Downloads hourly history from 2 months before the election until each market closed
def download_midterm_candles(client: KalshiClient):
    markets_df = pd.read_csv(os.path.join(config.MIDTERMS_DIR, "markets.csv"))
    markets = markets_df[markets_df["outcome"].notna() & (markets_df["volume"] >= config.MIN_MARKET_VOLUME)]

    first_time = to_unix(config.ELECTION_DAY + "T00:00:00Z") - config.MIDTERM_DAYS_BEFORE * 24 * 3600
    markets_to_download = [m for _, m in markets.iterrows() if not os.path.exists(candle_file(m["ticker"], config.MIDTERM_CANDLES_DIR))]

    for market in markets_to_download:
        start_time = first_time
        close_time = to_unix(market["close_time"])
        open_time = to_unix(market["open_time"])
        if close_time is None:
            continue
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
            columns=["ticker", "ts", "close", "mean", "yes_bid", "yes_ask", "volume", "open_interest"]
        ).to_csv(candle_file(market["ticker"], config.MIDTERM_CANDLES_DIR), index=False)