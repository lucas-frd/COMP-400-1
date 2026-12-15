import os

# Directories config
CURRENT_DIR            = os.getcwd()
DATA_DIR               = os.path.join(CURRENT_DIR, "data")
CANDLES_DIR            = os.path.join(DATA_DIR, "candles")
MIDTERMS_DIR           = os.path.join(DATA_DIR, "midterms")
MIDTERM_CANDLES_DIR    = os.path.join(MIDTERMS_DIR, "candles")
TRENDS_DIR             = os.path.join(MIDTERMS_DIR, "trends")
FIGURES_DIR            = os.path.join(CURRENT_DIR, "figures")
MAIN_STUDY_FIGURES_DIR = os.path.join(FIGURES_DIR, "main_study")
MIDTERM_FIGURES_DIR    = os.path.join(FIGURES_DIR, "midterms")

# Studied markets config
HIGH_SOCIAL_EXPOSURE_CATEGORIES = ["Politics", "Elections", "Entertainment"]
LOW_SOCIAL_EXPOSURE_CATEGORIES  = ["Economics", "Financials"]
CATEGORIES                      = HIGH_SOCIAL_EXPOSURE_CATEGORIES + LOW_SOCIAL_EXPOSURE_CATEGORIES

# Markets downloading config
MAX_SERIES_PER_CATEGORY  = 50   # A series is a group of related events
MAX_MARKETS_PER_SERIES   = 2000 # A market is a contract in an event
CANDLE_MINUTES           = 60   # 60 so we get one row of data per hour
DAYS_BEFORE_CLOSE        = 30   # For each market, download data up to 30 days before it finished
MIN_MARKET_VOLUME        = 500  # We want to ignore markets with a volume that's too small (units is contracts)
MAX_MARKETS_PER_CATEGORY = 2000 # To limit number of markets downloaded, they are sorted before
                                # filtering so we download the ones with most volume first
MIN_MARKET_DAYS          = 21   # We need at least 3 weeks of data to measure traction which we use to estimate virality

# Virality measures config
# 1. Volume spikes
NORMAL_VOLUME_HOURS = 168 # average of the previous week
SPIKE_RATIO         = 10  # Define spike as 10x "normal" volume
MIN_SPIKE_VOLUME    = 100 # Ignore spikes with little volume
IGNORE_FINAL_HOURS  = 48  # Volume goes up in the last 48hours, so we ignore them
SPIKE_SUSTAIN_HOURS = 72  # After a spike, we look at the next 3 days
SPIKE_SUSTAIN_RATIO = 3   # If the volume goes under 3x the "normal" volume, it's likely to be a news event
# 2. Traction
NUM_TRACTION_DAYS   = 7   # compare the last 7 days of volume with the 7 days before

# Bucket mispricing calibration config
HOURS_BEFORE_CLOSE     = 168 # We judge mispricings by comparing the outcome with the price one week before close
MIN_MARKETS_PER_BUCKET = 5   # Filter to remove buckets with low number of markets on graphs
                             # as they are mostly just noise

# Markets outside the 0.10$-0.90$ are basically decided in advance so we ignore them for parts of the analysis
UNCERTAIN_PRICE_RANGE = (0.10, 0.90)

# Kalshi API config
SECONDS_BETWEEN_REQUESTS = 0.05
MAX_CANDLES_PER_REQUEST  = 2000

# We use Polymarket's API to get the number of comments for each event
# this way we can try and measure the social exposure per category
POLYMARKET_COMMENT_TAGS = {
    "Politics"            : ["politics", "geopolitics"],
    "Elections"           : ["elections", "world-elections"],
    "Entertainment"       : ["pop-culture", "movies", "music"],
    "Economics"           : ["economy", "fed", "fed-rates", "inflation"],
    "Financials"          : ["finance", "business", "stocks"]
}
POLYMARKET_COMMENT_STUDY_PERIOD = ("2026-01-01", "2026-10-31")

# US midterm elections experiment
ELECTION_DAY        = "2026-11-03"
MIDTERM_SERIES      = 150 # Only keep the series with most volume
MIDTERM_DAYS_BEFORE = 60  # For each market, download hourly data from up to 60 days before election day
MIDTERM_SNAPSHOTS   = {   # We compare the outcomes with these price snapshots (Eastern Time)
    "week before"     : "2026-10-27 06:00",
    "day before"      : "2026-11-02 06:00",
    "election morning": "2026-11-03 06:00"
}
# Selected case studies for charts
MIDTERM_CASE_STUDIES = ["SENATEKS-26-D", "SENATEMS-26-D"]