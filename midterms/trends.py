import os
import glob
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
import config
from midterms.analysis import snapshot_at, snapshot_time

WEEK = pd.Timedelta(days=7)

# Daily searches for the two candidates of a race
def load_race(path):
    df = pd.read_csv(path, skiprows=2).replace("<1", 0.5)
    dem_column = df.columns[1]
    rep_column = df.columns[2]
    searches_df = pd.DataFrame({
        "day": pd.to_datetime(df["Day"]),
        "dem": pd.to_numeric(df[dem_column]),
        "rep": pd.to_numeric(df[rep_column])
    })
    dem_name = dem_column.split(": (")[0]
    rep_name = rep_column.split(": (")[0]
    return searches_df, dem_name, rep_name

# Computes the Democrats share of searches in the last week,
# And the growth in searches vs the week before
def search_measures(searches_df, moment):
    day = moment.tz_localize(None).normalize()
    last_week = searches_df[(searches_df["day"] >= day - WEEK) & (searches_df["day"] < day)]
    week_before = searches_df[(searches_df["day"] >= day - 2 * WEEK) & (searches_df["day"] < day - WEEK)]

    last_week_total = last_week["dem"].sum() + last_week["rep"].sum()
    week_before_total = week_before["dem"].sum() + week_before["rep"].sum()

    dem_search_share = last_week["dem"].sum() / last_week_total if last_week_total > 0 else np.nan
    search_growth = np.log1p(last_week_total) - np.log1p(week_before_total)
    return {"dem_search_share": dem_search_share, "search_growth": search_growth}

# For each race, compares the results from Google trends vs the Kalshi activity
def trends_vs_kalshi(candles_df, markets_df):
    moment = snapshot_time("week before")
    prices = snapshot_at(candles_df, moment).set_index("ticker")["price"]

    rows = []
    for path in sorted(glob.glob(os.path.join(config.TRENDS_DIR, "*.csv"))):
        race = os.path.splitext(os.path.basename(path))[0]
        searches_df, dem_name, rep_name = load_race(path)
        contracts = markets_df[markets_df["event_ticker"] == race]

        dem = contracts[contracts["market_title"] == dem_name]
        if dem.empty:
            dem = contracts[contracts["ticker"].str.endswith("-D")]

        dem = dem.iloc[0]
        rep = contracts.drop(dem.name).sort_values("volume").iloc[-1]

        measures = search_measures(searches_df, moment)
        rows.append({
            "race": race,
            "democrat": dem_name,
            "republican": rep_name,
            "dem_price": prices.get(dem["ticker"], np.nan),
            "dem_won": dem["outcome"],
            "dem_volume_share": dem["volume"] / (dem["volume"] + rep["volume"]),
            "contracts": dem["volume"] + rep["volume"],
            "dem_search_share": measures["dem_search_share"],
            "search_growth": measures["search_growth"]
        })

    df = pd.DataFrame(rows)
    df["dem_error"] = df["dem_won"] - df["dem_price"]
    return df

# Spearman correlations between the measures
def summarize(df):
    pairs = [
        ("dem_search_share", "dem_price"),
        ("dem_search_share", "dem_volume_share"),
        ("search_growth", "contracts"),
        ("search_growth", "dem_error"),
        ("dem_volume_share", "contracts")
    ]
    rows = []
    for measure, against in pairs:
        rho, p_value = spearmanr(df[measure], df[against], nan_policy="omit")
        rows.append({
            "measure": measure,
            "against": against,
            "spearman_rho": rho,
            "p_value": p_value
        })

    totals = {
        "races": len(df),
        "democrats_won": int(df["dem_won"].sum()),
        "democrat_wins_implied_by_prices": df["dem_price"].sum(),
        "dem_share_of_contracts": (df["dem_volume_share"] * df["contracts"]).sum() / df["contracts"].sum()
    }
    return pd.DataFrame(rows), totals