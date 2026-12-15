import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import config
import os

# Charts either go in figures/main_study or in figures/midterms
def save(fig, name, folder=None):
    folder = folder or config.MAIN_STUDY_FIGURES_DIR
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    fig.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return path

# Plots one dot per price bucket for each category vs the perfect calibration diagonal
def plot_calibration(table, name="calibration.png", when="one week before close", folder=None):
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.plot([0, 1], [0, 1], "--", label="Perfect calibration")
    for category, rows in table.groupby("category"):
        rows = rows[rows["markets"] >= config.MIN_MARKETS_PER_BUCKET]
        ax.scatter(rows["average_price"], rows["share_resolved_yes"], label=category)
    ax.set_xlabel(f"Price {when}")
    ax.set_ylabel("Share that resolved YES")
    ax.legend()
    return save(fig, name, folder)

# Plots one specific midterm market, includes YES price, volume and open interest
def plot_case_study(candles, ticker, election_day):
    data = candles[candles["ticker"] == ticker].set_index("time")
    daily_volume = data["volume"].resample("1D").sum()
    open_interest = data["open_interest"].resample("1D").last()

    fig, (top, bottom) = plt.subplots(2, 1, figsize=(11, 6), sharex=True)
    top.plot(data.index, data["price"], color="black")
    top.set_ylim(0, 1)
    top.set_ylabel("YES price ($)")
    result = "YES" if data["outcome"].iloc[0] == 1 else "NO"
    top.set_title(f"{data['series_title'].iloc[0]}: {data['market_title'].iloc[0]} (resolved {result})")

    bottom.bar(daily_volume.index, daily_volume, width=0.8, label="Volume on each day")
    # Days with spikes: grey x = news blip only, red dot = at least one sustained spike
    if "sustained_spike" in data:
        day_of = data.index.floor("D")
        sustained_days = day_of[data["sustained_spike"].to_numpy()].unique()
        news_days = day_of[data["news_spike"].to_numpy()].unique().difference(sustained_days)
        bottom.scatter(news_days, daily_volume.reindex(news_days), marker="x", color="grey", zorder=3,
                       label="News blip")
        bottom.scatter(sustained_days, daily_volume.reindex(sustained_days), color="red", s=18, zorder=3,
                       label="Sustained spike")
    bottom.set_ylabel("Daily volume")
    oi_axis = bottom.twinx()
    oi_axis.plot(open_interest.index, open_interest, color="orange", label="Open interest")
    oi_axis.set_ylabel("Open interest (contracts)")
    bottom.legend(loc="upper left")
    oi_axis.legend(loc="upper right")
    for ax in (top, bottom):
        ax.axvline(election_day, color="red", linestyle="--", label="Election day" if ax is top else None)
    top.legend(loc="upper left")
    return save(fig, f"midterm_{ticker}.png", config.MIDTERM_FIGURES_DIR)
