# Kalshi sends numbers as strings which could be empty so we try to convert
def to_number(value):
    try:
        return float(value)
    except:
        return None

# Kalshi has changed the formatting over time so we try all possible conventions
def read_price(obj, name):
    if not obj:
        return None
    price = to_number(obj.get(name + "_dollars"))
    if not price:
        price = to_number(obj.get(name))
        if price is not None and price > 1: # the old format used cents instead of dollars
            price = price / 100
    return price

# Parse one settled market into a row to create csv
def market_to_row(market, series_ticker, category, series_title):
    result = (market.get("result") or "").lower()
    if result == "yes":
        outcome = 1
    elif result == "no":
        outcome = 0
    else:
        outcome = None

    return {
        "ticker": market.get("ticker"),
        "event_ticker": market.get("event_ticker"),
        "series_ticker": series_ticker,
        "category": category,
        "series_title": series_title,
        "market_title": market.get("yes_sub_title") or market.get("title"),
        "market_type": market.get("market_type"),
        "open_time": market.get("open_time"),
        "close_time": market.get("close_time"),
        "result": result,
        "outcome": outcome,
        "volume": to_number(market.get("volume_fp", market.get("volume"))),
        "last_price": read_price(market, "last_price"),
        "source": market.get("source", "recent")
    }


# Parse one hourly candle into a row to create csv
def candle_to_row(ticker, candle):
    price = candle.get("price") or {}
    bid = candle.get("yes_bid") or {}
    ask = candle.get("yes_ask") or {}

    return {
        "ticker": ticker,
        "ts": int(candle["end_period_ts"]),   # Unix timestamp
        "close": read_price(price, "close"),
        "mean": read_price(price, "mean"),    # volume-weighted average price
        "yes_bid": read_price(bid, "close"),
        "yes_ask": read_price(ask, "close"),
        "volume": to_number(candle.get("volume_fp", candle.get("volume"))) or 0.0,
        "open_interest": to_number(candle.get("open_interest_fp", candle.get("open_interest")))
    }
