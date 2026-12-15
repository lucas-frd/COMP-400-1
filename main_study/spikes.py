import numpy as np
import pandas as pd
import config
from common.stats import mean_with_event_se

# To find volume spikes, we must compute the past week average volume as a comparison
def previous_week_average(market_df):
    volume = market_df.set_index("time")["volume"]
    past_volume = (volume.rolling(f"{config.NORMAL_VOLUME_HOURS}h", closed="both").sum() - volume).to_numpy()
    hours_seen = ((volume.index - volume.index[0]) / pd.Timedelta(hours=1)).to_numpy()
    hours_seen = hours_seen.clip(max=config.NORMAL_VOLUME_HOURS)
    hours_seen[hours_seen < 24] = np.nan # Don't include hours with less than 24hours of history
    average = past_volume / hours_seen
    return pd.Series(average, index=market_df.index)

# Finds spikes and adds them one market at a time
def add_spike_columns(candles_df):
    candles_df["normal_volume"] = pd.concat(
        [previous_week_average(market) for _, market in candles_df.groupby("ticker")[["time", "volume"]]]
    )

    candles_df["volume_ratio"] = candles_df["volume"] / (candles_df["normal_volume"] + 1)

    candles_df["is_spike"] = (
        (candles_df["volume_ratio"] >= config.SPIKE_RATIO)
        & (candles_df["volume"] >= config.MIN_SPIKE_VOLUME)
        & (candles_df["hours_to_close"] > config.IGNORE_FINAL_HOURS)
    )
    return candles_df

# Splits spikes into sustainded spikes and news blips
def add_sustained_column(candles_df):
    def average_volume_after(market_df):
        window = pd.Timedelta(hours=config.SPIKE_SUSTAIN_HOURS)
        volume_after = pd.Series(np.nan, index=market_df.index)
        for row, spike_time in market_df.loc[market_df["is_spike"], "time"].items():
            after = (market_df["time"] > spike_time) & (market_df["time"] <= spike_time + window)
            volume_after[row] = market_df.loc[after, "volume"].sum() / config.SPIKE_SUSTAIN_HOURS
        return volume_after

    candles_df["volume_after"] = pd.concat(
        [average_volume_after(market) for _, market in candles_df.groupby("ticker")[["time", "volume", "is_spike"]]]
    )

    is_sustained = candles_df["volume_after"] >= config.SPIKE_SUSTAIN_RATIO * candles_df["normal_volume"]
    falls_back = candles_df["volume_after"] < config.SPIKE_SUSTAIN_RATIO * candles_df["normal_volume"]
    candles_df["sustained_spike"] = candles_df["is_spike"] & is_sustained
    candles_df["news_spike"] = candles_df["is_spike"] & falls_back
    return candles_df

# Computes number of spikes for each market up to its price snapshot
def spikes_at_snapshot(candles_df, snapshot_df):
    snapshot_time = snapshot_df.set_index("ticker")["time"]
    before = candles_df[candles_df["time"] <= candles_df["ticker"].map(snapshot_time)]
    spikes_before = before.groupby("ticker")["is_spike"].sum()

    df = snapshot_df.copy()
    df["spikes_before"] = df["ticker"].map(spikes_before).fillna(0)
    low, high = config.UNCERTAIN_PRICE_RANGE
    df["still_uncertain"] = df["price"].between(low, high, inclusive="neither")
    return df

# For each category, markets with more/less spikes than its median, with Brier score
def compare_groups(df):
    uncertain = df[df["still_uncertain"]].copy()
    median = uncertain.groupby("category")["spikes_before"].transform("median")
    uncertain["attention"] = np.where(uncertain["spikes_before"] > median, "more spikes", "fewer spikes")

    rows = []
    for (category, group), markets in uncertain.groupby(["category", "attention"]):
        average, se, n_events = mean_with_event_se(markets["brier"], markets["event_ticker"])
        rows.append({
            "category": category,
            "attention": group,
            "markets": len(markets),
            "events": n_events,
            "median_spikes": markets["spikes_before"].median(),
            "average_price": markets["price"].mean(),
            "average_brier": average,
            "standard_error": se
        })
    return pd.DataFrame(rows)

# One row per market with its number of spikes (separated between news blips and sustained)
def summarize_markets(candles_df):
    return (
        candles_df.groupby("ticker")
        .agg(
            category=("category", "first"),
            spikes=("is_spike", "sum"),
            news_spikes=("news_spike", "sum"),
            sustained_spikes=("sustained_spike", "sum")
        )
        .reset_index()
    )

# For each category, share of events with at least one comment and number of comments per 100k traded
def summarize_categories(market_summary):
    return market_summary.groupby("category").agg(
        markets=("ticker", "count"),
        share_with_a_spike=("spikes", lambda s: (s > 0).mean()),
        spikes_per_market=("spikes", "mean"),
        news_blips_per_market=("news_spikes", "mean"),
        sustained_per_market=("sustained_spikes", "mean")
    )