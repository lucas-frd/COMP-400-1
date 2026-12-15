import numpy as np
import pandas as pd

# Markets under the same event are not independent, so we cluster the standard error by event
def mean_with_event_se(values, events):
    df = pd.DataFrame({"value": values, "event": events}).dropna()
    n = len(df)
    if n == 0:
        return np.nan, np.nan, 0
    mean = df["value"].mean()

    event_totals = (df["value"] - mean).groupby(df["event"]).sum()
    num_events = len(event_totals)
    if num_events < 2:
        return mean, np.nan, num_events

    small_sample_correction = num_events / (num_events - 1)
    standard_error = np.sqrt((event_totals ** 2).sum() * small_sample_correction) / n
    return mean, standard_error, num_events
