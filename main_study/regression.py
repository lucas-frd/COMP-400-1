import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

import config
from main_study.traction import traction_at_snapshot

FEATURES = ["log_news_spikes", "log_sustained_spikes", "volume_growth", "oi_growth",
            "log_volume_before", "log_age_days"]


# For each market, counts the spikes and the volume traded before the snapshot
def activity_before(candles_df, snapshot_df):
    snapshot_time = snapshot_df.set_index("ticker")["time"]
    markets = {ticker: market for ticker, market in candles_df.groupby("ticker")}
    window = pd.Timedelta(hours=config.SPIKE_SUSTAIN_HOURS)

    rows = []
    for ticker, moment in snapshot_time.items():
        market_df = markets[ticker]
        before = market_df[market_df["time"] <= moment]
        finished = market_df[market_df["time"] + window <= moment]
        rows.append({
            "ticker": ticker,
            "news_spikes": finished["news_spike"].sum(),
            "sustained_spikes": finished["sustained_spike"].sum(),
            "volume_before": before["volume"].sum()
        })
    return pd.DataFrame(rows)

# Number of days between the market opening and the snapshot
def market_age(snapshot_df, open_times):
    opened = pd.to_datetime(snapshot_df["ticker"].map(open_times), utc=True, format="ISO8601", errors="coerce")
    age = (snapshot_df["time"] - opened) / pd.Timedelta(days=1)
    return age.clip(lower=0)

# Builds one row per market with everything the regressions need
def market_features(candles_df, snapshot_df, open_times):
    bucket_edges = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]

    df = traction_at_snapshot(candles_df, snapshot_df)
    df = df.merge(activity_before(candles_df, df), on="ticker")
    df["age_days"] = market_age(df, open_times)
    df["price_bucket"] = pd.cut(df["price"], bucket_edges, include_lowest=True).astype(str)
    df["yes_minus_price"] = df["outcome"] - df["price"]

    df["log_news_spikes"] = np.log1p(df["news_spikes"])
    df["log_sustained_spikes"] = np.log1p(df["sustained_spikes"])
    df["log_volume_before"] = np.log1p(df["volume_before"])
    df["log_age_days"] = np.log1p(df["age_days"])
    return df

# Fits one regression with standard errors clustered by event
def fit(df, outcome, features, compare_by, baseline, name):
    df = df.dropna(subset=[outcome] + features)
    formula = f"{outcome} ~ {' + '.join(features)} + C(price_bucket) + C({compare_by}, Treatment('{baseline}'))"

    event_ids = pd.factorize(df["event_ticker"])[0]
    model = smf.ols(formula, df).fit(cov_type="cluster", cov_kwds={"groups": event_ids})

    rows = []
    for term in model.params.index:
        if term == "Intercept" or term.startswith("C(price_bucket)"):
            continue
        rows.append({
            "model": name,
            "term": term,
            "coef": model.params[term],
            "se": model.bse[term],
            "p_value": model.pvalues[term],
            "markets": int(model.nobs),
            "events": df["event_ticker"].nunique(),
            "r_squared": model.rsquared
        })
    return pd.DataFrame(rows)

# The 5 main study regressions
def main_study_models(df):
    df["group"] = np.where(df["category"].isin(config.HIGH_SOCIAL_EXPOSURE_CATEGORIES), "social", "control")
    uncertain = df[df["still_uncertain"]]

    results = [
        fit(df, "brier", FEATURES, "category", "Economics", "1. all markets"),
        fit(uncertain, "brier", FEATURES, "category", "Economics", "2. still uncertain (10-90c)"),
        fit(df, "yes_minus_price", FEATURES, "category", "Economics", "3. signed error (YES overpricing)"),
        fit(df, "brier", FEATURES, "group", "control", "4. social vs control"),
        fit(df, "yes_minus_price", FEATURES, "group", "control", "5. social vs control, signed error")
        ]
    return pd.concat(results, ignore_index=True)