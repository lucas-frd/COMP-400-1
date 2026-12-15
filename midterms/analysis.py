import os
import glob
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
import config
from common.load import best_price_estimate
from common.stats import mean_with_event_se
from main_study.traction import traction_at

# Filter to find markets that are brackets or combos
BRACKET_AND_COMBO_WORDS = ["combo", "sweep", "margin", "mov", "turnout", "how many", "seats", "popular vote", "occur", "closest", "exact"]

# Returns whether the market is a bracket and combos, or winner markets
def market_group(series_ticker, title):
    text = f"{series_ticker} {title}".lower()
    if any(word in text for word in BRACKET_AND_COMBO_WORDS):
        return "Brackets and Combos"
    return "Winner markets"

# More granular split of the brackets & combos
def product_type(series_ticker, title):
    text = f"{series_ticker} {title}".lower()
    if market_group(series_ticker, title) == "Winner markets":
        return "winner"
    if "margin" in text or "mov" in text:
        return "margin of victory"
    if "turnout" in text:
        return "turnout"
    if "how many" in text or "seats" in text:
        return "seat counts"
    return "combos and other"

# Margin brackets have the last letter of the event_ticker (ex: KXMIDTERMMOV-FL26R-P7 -> R)
# whereas Winner brackets have the last letter of the ticker (ex: KXHOUSERACE-NC03-26-D -> D)
def party_side(series_ticker, event_ticker, ticker):
    if series_ticker == "KXMIDTERMMOV":
        letter = event_ticker.split("-")[1][-1]
    else:
        letter = ticker.rsplit("-", 1)[-1]
    if letter in ("D", "R"):
        return letter
    else:
        return None

# Gives same id to house races or margin brackets so that they are clustered together
def race_id(series_ticker, event_ticker):
    code = event_ticker.split("-")[1]
    if series_ticker == "KXMIDTERMMOV":
        return code[:-1]
    if series_ticker == "KXHOUSERACE":
        return code
    return event_ticker

# Returns the kind of race
def race_kind(title):
    title = title.lower()
    if title in ("house winner", "senate winner"):
        return "Chamber control"
    if "senate" in title:
        return "Senate"
    if "gov" in title:
        return "Governor"
    if "house" in title:
        return "House races"
    return "other"

# Returns timestamp for snapshot using New York time
def snapshot_time(name):
    return pd.Timestamp(config.MIDTERM_SNAPSHOTS[name], tz="America/New_York")

# Loads the hourly history of the midterm markets with their group, product and price
def load_midterm_candles():
    markets_df = pd.read_csv(os.path.join(config.MIDTERMS_DIR, "markets.csv"))
    groups = []
    products = []
    for _, market in markets_df.iterrows():
        groups.append(market_group(market["series_ticker"], market["series_title"]))
        products.append(product_type(market["series_ticker"], market["series_title"]))
    markets_df["group"] = groups
    markets_df["product"] = products
    markets_df["kind"] = markets_df["series_title"].map(race_kind)

    files = sorted(glob.glob(os.path.join(config.MIDTERM_CANDLES_DIR, "*.csv")))
    dfs = [pd.read_csv(f) for f in files]
    dfs = [df for df in dfs if len(df) > 0]
    candles_df = pd.concat(dfs, ignore_index=True)

    candles_df = candles_df.merge(
        markets_df[["ticker", "series_ticker", "series_title", "event_ticker", "market_title",
                    "outcome", "group", "kind", "product", "close_time"]],
        on="ticker"
    )
    candles_df = candles_df.sort_values(["ticker", "ts"]).reset_index(drop=True)

    candles_df["time"] = pd.to_datetime(candles_df["ts"], unit="s", utc=True)
    close_time = pd.to_datetime(candles_df["close_time"], utc=True, format="ISO8601")
    candles_df["hours_to_close"] = (close_time - candles_df["time"]) / pd.Timedelta(hours=1)
    candles_df["price"] = best_price_estimate(candles_df)
    return candles_df

# Each market's last known price at the specified moment, ignored if it is older than 3 days
def snapshot_at(candles_df, moment):
    before = candles_df[(candles_df["time"] <= moment) & candles_df["price"].notna()]
    snapshot_df = before.groupby("ticker").tail(1)
    snapshot_df = snapshot_df[snapshot_df["time"] >= moment - pd.Timedelta(days=3)].copy()
    snapshot_df["yes_minus_price"] = snapshot_df["outcome"] - snapshot_df["price"]
    snapshot_df["brier"] = snapshot_df["yes_minus_price"] ** 2
    return snapshot_df

# YES bias and Brier score at each snapshot, by "group" or by "product"
def calibration_by(candles_df, column):
    low, high = config.UNCERTAIN_PRICE_RANGE
    rows = []
    for snapshot in config.MIDTERM_SNAPSHOTS:
        snapshot_df = snapshot_at(candles_df, snapshot_time(snapshot))
        for column_name, markets in snapshot_df.groupby(column):
            bias, bias_se, n_events = mean_with_event_se(markets["yes_minus_price"], markets["event_ticker"])
            brier, brier_se, _ = mean_with_event_se(markets["brier"], markets["event_ticker"])
            rows.append({
                "snapshot": snapshot,
                column: column_name,
                "markets": len(markets),
                "events": n_events,
                "still_uncertain": markets["price"].between(low, high, inclusive="neither").sum(),
                "yes_minus_price": bias,
                "bias_se": bias_se,
                "average_brier": brier,
                "brier_se": brier_se
            })
    return pd.DataFrame(rows)


# Uses all "winner" and "margin of victory" markets that backed a specific party and computes the error for both:
# Republican_error = signed error for Republican contracts - signed error for Democratic contracts
def party_check(candles_df):
    low, high = config.UNCERTAIN_PRICE_RANGE
    bucket_edges = [0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    by_side = []
    models = []

    for snapshot in config.MIDTERM_SNAPSHOTS:
        snapshot_df = snapshot_at(candles_df, snapshot_time(snapshot))
        snapshot_df = snapshot_df[snapshot_df["product"].isin(["winner", "margin of victory"])].copy()
        parties = []
        races = []
        for _, contract in snapshot_df.iterrows():
            parties.append(party_side(contract["series_ticker"], contract["event_ticker"], contract["ticker"]))
            races.append(race_id(contract["series_ticker"], contract["event_ticker"]))
        snapshot_df["party"] = parties
        snapshot_df["race"] = races
        snapshot_df = snapshot_df[snapshot_df["party"].notna()].copy()

        snapshot_df["republican_error"] = np.where(snapshot_df["party"] == "R", 1, -1) * snapshot_df["yes_minus_price"]
        snapshot_df["still_uncertain"] = snapshot_df["price"].between(low, high, inclusive="neither")

        # YES bias for each product and party, on all contracts and on those priced 10-90 cents
        for (product, party), markets in snapshot_df.groupby(["product", "party"]):
            samples = {"all": markets, "priced 10-90c": markets[markets["still_uncertain"]]}
            for sample, contracts in samples.items():
                bias, bias_se, n_races = mean_with_event_se(contracts["yes_minus_price"], contracts["race"])
                by_side.append({
                    "snapshot": snapshot,
                    "product": product,
                    "party": party,
                    "sample": sample,
                    "markets": len(contracts),
                    "races": n_races,
                    "yes_minus_price": bias,
                    "bias_se": bias_se
                })

        # Overall Republican-side error
        overall, overall_se, n_races = mean_with_event_se(snapshot_df["republican_error"], snapshot_df["race"])
        snapshot_df["price_bucket"] = pd.cut(snapshot_df["price"], bucket_edges, include_lowest=True).astype(str)
        race_ids = pd.factorize(snapshot_df["race"])[0]

        # How much more margin brackets overrated Republicans than winner markets at the same prices
        model = smf.ols("republican_error ~ C(product, Treatment('winner')) + C(price_bucket)", snapshot_df).fit(
            cov_type="cluster", cov_kwds={"groups": race_ids}
        )
        term = "C(product, Treatment('winner'))[T.margin of victory]"
        models.append({
            "snapshot": snapshot,
            "markets": len(snapshot_df),
            "races": n_races,
            "republican_error": overall,
            "republican_error_se": overall_se,
            "margin_minus_winner": model.params[term],
            "se": model.bse[term],
            "p_value": model.pvalues[term]
        })

    return pd.DataFrame(by_side), pd.DataFrame(models)

# For every winner market, how attention built up before election morning
def race_attention(candles_df):
    moment = snapshot_time("election morning")
    winners = candles_df[(candles_df["group"] == "Winner markets") & (candles_df["time"] <= moment)]

    rows = []
    for ticker, market in winners.groupby("ticker"):
        priced = market[market["price"].notna()]
        price = priced["price"].iloc[-1] if len(priced) > 0 else np.nan
        measures = traction_at(market, moment)
        rows.append({
            "ticker": ticker,
            "race": market["series_title"].iloc[0],
            "kind": market["kind"].iloc[0],
            "candidate": market["market_title"].iloc[0],
            "outcome": market["outcome"].iloc[0],
            "price_on_election_morning": price,
            "contracts_traded": market["volume"].sum(),
            "news_blips": int(market["news_spike"].sum()),
            "sustained_spikes": int(market["sustained_spike"].sum()),
            "volume_growth": measures["volume_growth"],
            "oi_growth": measures["oi_growth"]
        })

    df = pd.DataFrame(rows)
    spikes = df["news_blips"] + df["sustained_spikes"]
    df["share_sustained"] = df["sustained_spikes"] / spikes.replace(0, np.nan)

    by_kind = df.groupby("kind").agg(
        markets=("ticker", "count"),
        news_blips_per_market=("news_blips", "mean"),
        sustained_per_market=("sustained_spikes", "mean"),
        share_sustained=("share_sustained", "mean"),
        median_volume_growth=("volume_growth", "median"),
        median_oi_growth=("oi_growth", "median")
    )
    return df, by_kind

# Number of midterm markets, events and contracts traded by group, with winner markets split by race
def markets_by_group(markets_df):
    markets_df = markets_df.copy()
    groups = []
    kinds = []
    for _, market in markets_df.iterrows():
        groups.append(market_group(market["series_ticker"], market["series_title"]))
        kinds.append(race_kind(market["series_title"]))
    markets_df["group"] = groups
    markets_df["kind"] = kinds
    markets_df["with_hourly_history"] = markets_df["outcome"].notna() & (markets_df["volume"] >= config.MIN_MARKET_VOLUME)

    rows = []
    for group, markets in markets_df.groupby("group"):
        rows.append({
            "group": group,
            "kind": "all",
            "settled_markets": len(markets),
            "events": markets["event_ticker"].nunique(),
            "contracts_traded": markets["volume"].sum(),
            "with_hourly_history": markets["with_hourly_history"].sum()
        })
        if group == "Winner markets":
            for kind, race_markets in markets.groupby("kind"):
                rows.append({
                    "group": group,
                    "kind": kind,
                    "settled_markets": len(race_markets),
                    "events": race_markets["event_ticker"].nunique(),
                    "contracts_traded": race_markets["volume"].sum(),
                    "with_hourly_history": race_markets["with_hourly_history"].sum()
                })
    return pd.DataFrame(rows)