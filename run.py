import os
import argparse
import pandas as pd
import config
from common import charts
from common.download import download_markets, download_price_history, download_series
from common.kalshi_client import KalshiClient
from common.load import load_candles, load_markets
from main_study import calibration, exposure, regression, spikes, traction
from midterms import analysis as midterms
from midterms import download as midterm_download
from midterms import regression as midterm_regression
from midterms import trends


# 1. Main study
# Downloads the series, the settled markets and their hourly history, or one of those steps
def download(step):
    client = KalshiClient()
    if step in ("all", "series"):
        download_series(client)
    if step in ("all", "markets"):
        download_markets(client)
    if step in ("all", "candles"):
        download_price_history(client)

# Polymarket comment counts per category
def social_exposure():
    df = exposure.download_exposure()
    summary = exposure.summarize_exposure(df)
    summary.to_csv(os.path.join(config.DATA_DIR, "exposure_by_category.csv"), index=False)

# Sample, YES bias, calibration, spikes and traction
def analyze():
    candles_df = load_candles()
    candles_df = spikes.add_spike_columns(candles_df)
    candles_df = spikes.add_sustained_column(candles_df)
    snapshot_df = calibration.price_one_week_before_close(candles_df)

    # Sample and YES bias a week before close
    sample = calibration.sample_by_category(load_markets(), snapshot_df)
    sample.to_csv(os.path.join(config.DATA_DIR, "sample_by_category.csv"), index=False)
    bias = calibration.overall_bias(snapshot_df)
    bias.to_csv(os.path.join(config.DATA_DIR, "yes_bias_by_category.csv"), index=False)
    charts.plot_calibration(calibration.calibration_table(snapshot_df))

    # Spikes by category
    market_summary = spikes.summarize_markets(candles_df)
    spikes.summarize_categories(market_summary).to_csv(os.path.join(config.DATA_DIR, "spikes_by_category.csv"))

    # More vs fewer spikes, and more vs less traction, than the category's median
    spike_counts = spikes.spikes_at_snapshot(candles_df, snapshot_df)
    spikes.compare_groups(spike_counts).to_csv(os.path.join(config.DATA_DIR, "spike_median_split.csv"), index=False)
    gaining_traction = traction.traction_at_snapshot(candles_df, snapshot_df)
    traction.compare_groups(gaining_traction).to_csv(os.path.join(config.DATA_DIR, "traction_median_split.csv"), index=False)

# Regressions of mispricing on virality
def run_regressions():
    candles_df = load_candles()
    candles_df = spikes.add_spike_columns(candles_df)
    candles_df = spikes.add_sustained_column(candles_df)
    snapshot_df = calibration.price_one_week_before_close(candles_df)
    markets_df = load_markets()
    open_times_df = markets_df.set_index("ticker")["open_time"]

    features = regression.market_features(candles_df, snapshot_df, open_times_df)
    results = regression.main_study_models(features)
    results.to_csv(os.path.join(config.DATA_DIR, "regression_results.csv"), index=False)

# 2. Midterm elections
# Downloads the midterm markets and their hourly history, or only one of those steps
def download_midterms(step):
    client = KalshiClient()
    if step in ("all", "markets"):
        midterm_download.download_midterm_markets(client)
    if step in ("all", "candles"):
        midterm_download.download_midterm_candles(client)

# Runs every midterm analysis and saves the tables and charts
def analyze_midterms():
    folder = config.MIDTERMS_DIR
    candles_df = midterms.load_midterm_candles()
    candles_df = spikes.add_spike_columns(candles_df)
    candles_df = spikes.add_sustained_column(candles_df)
    markets_df = pd.read_csv(os.path.join(folder, "markets.csv"))
    midterms.markets_by_group(markets_df).to_csv(os.path.join(folder, "markets_by_group.csv"), index=False)

    # Pricing by product type
    table = midterms.calibration_by(candles_df, "group")
    table.to_csv(os.path.join(folder, "calibration_by_group.csv"), index=False)

    products = midterms.calibration_by(candles_df, "product")
    products.to_csv(os.path.join(folder, "calibration_by_product.csv"), index=False)

    morning = midterms.snapshot_at(candles_df, midterms.snapshot_time("election morning"))
    buckets = calibration.calibration_table(morning.rename(columns={"group": "category"}))
    charts.plot_calibration(buckets, name="midterm_calibration.png", when="on election morning",
                            folder=config.MIDTERM_FIGURES_DIR)

    # Party check
    by_side, party_models = midterms.party_check(candles_df)
    by_side.to_csv(os.path.join(folder, "party_check.csv"), index=False)
    party_models.to_csv(os.path.join(folder, "party_check_models.csv"), index=False)

    # Attention per race and Google Trends
    races, by_kind = midterms.race_attention(candles_df)
    races.to_csv(os.path.join(folder, "race_attention.csv"), index=False)
    by_kind.to_csv(os.path.join(folder, "race_attention_by_kind.csv"))

    searches = trends.trends_vs_kalshi(candles_df, markets_df)
    searches.to_csv(os.path.join(folder, "trends_by_race.csv"), index=False)
    correlations, totals = trends.summarize(searches)
    correlations.to_csv(os.path.join(folder, "trends_correlations.csv"), index=False)
    pd.DataFrame([totals]).to_csv(os.path.join(folder, "trends_totals.csv"), index=False)

    # Case studies
    election_day = pd.Timestamp(config.ELECTION_DAY, tz="America/New_York")
    for ticker in config.MIDTERM_CASE_STUDIES:
        charts.plot_case_study(candles_df, ticker, election_day)

    # Regressions on election morning
    open_times_df = markets_df.set_index("ticker")["open_time"]
    features = regression.market_features(candles_df, morning, open_times_df)
    results = midterm_regression.midterm_models(features)
    results.to_csv(os.path.join(folder, "regression_results.csv"), index=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["download", "exposure", "analyze", "regression",
                                            "midterms", "midterms-analyze"])
    parser.add_argument("--step", choices=["all", "series", "markets", "candles"], default="all")
    args = parser.parse_args()

    if args.command == "download":
        download(args.step)
    elif args.command == "exposure":
        social_exposure()
    elif args.command == "analyze":
        analyze()
    elif args.command == "regression":
        run_regressions()
    elif args.command == "midterms":
        download_midterms(args.step)
    elif args.command == "midterms-analyze":
        analyze_midterms()