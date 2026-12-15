import time
import requests
import config

BASE_URL = "https://api.elections.kalshi.com/trade-api/v2"

class KalshiClient:
    def __init__(self):
        self.session = requests.Session()
        self.last_request_time = 0.0
        self.max_number_attempts = 5

    # Sends a request to Kalshi, waits between requests and retries if needed
    def _get(self, path, params=None):
        url = BASE_URL + path
        if params:
            params = {key: value for key, value in params.items() if value is not None}

        for attempt in range(self.max_number_attempts):
            time_since_last_request = time.monotonic() - self.last_request_time
            if time_since_last_request < config.SECONDS_BETWEEN_REQUESTS:
                time.sleep(config.SECONDS_BETWEEN_REQUESTS - time_since_last_request)
            try:
                self.last_request_time = time.monotonic()
                response = self.session.get(url, params=params, timeout=30)
            except requests.RequestException:
                self._wait_before_retry(attempt)
                continue

            if response.status_code == 429 or response.status_code >= 500:
                self._wait_before_retry(attempt)
                continue
            if response.status_code == 404:
                return {}
            response.raise_for_status()
            return response.json()

        raise Exception(f"No answer after {self.max_number_attempts} attempts from {url}")

    def _wait_before_retry(self, attempt):
        time.sleep(2 ** attempt)

    # Some endpoints return pages with a cursor
    def _get_all_pages(self, path, list_name, params=None, max_items=None):
        params["limit"] = 1000
        items = []
        while True:
            res = self._get(path, params)
            items.extend(res.get(list_name) or [])
            if max_items and len(items) >= max_items:
                return items[:max_items]
            next_cursor = res.get("cursor")
            if not next_cursor:
                return items
            params["cursor"] = next_cursor

    # Returns every series with its category and volume
    def get_all_series(self):
        res = self._get("/series", {"include_volume": "true"})
        return res.get("series") or []

    # Returns up to max_items settled markets of a series
    def get_settled_markets(self, series_ticker, max_items):
        markets_by_ticker = {}

        recent = self._get_all_pages(
            "/markets", "markets",
            {"series_ticker": series_ticker, "status": "settled"}, max_items
        )
        for market in recent:
            market["source"] = "recent"
            markets_by_ticker[market["ticker"]] = market

        if len(markets_by_ticker) < max_items:
            old = self._get_all_pages(
                "/historical/markets", "markets",
                {"series_ticker": series_ticker}, max_items
            )
            for market in old:
                if len(markets_by_ticker) >= max_items:
                    break
                if market["ticker"] not in markets_by_ticker:
                    market["source"] = "historical"
                    markets_by_ticker[market["ticker"]] = market

        return list(markets_by_ticker.values())

    # Returns the hourly candles of a market between start and end
    def get_price_history(self, series_ticker, ticker, start_time, end_time, is_historical):
        if is_historical:
            path = f"/historical/markets/{ticker}/candlesticks"
        else:
            path = f"/series/{series_ticker}/markets/{ticker}/candlesticks"

        chunk_seconds = config.CANDLE_MINUTES * 60 * config.MAX_CANDLES_PER_REQUEST
        candles = []
        chunk_start = start_time
        while chunk_start < end_time:
            chunk_end = min(end_time, chunk_start + chunk_seconds)
            res = self._get(path, {
                "start_ts": chunk_start,
                "end_ts": chunk_end,
                "period_interval": config.CANDLE_MINUTES
            })
            candles.extend(res.get("candlesticks") or [])
            chunk_start = chunk_end + 1
        return candles