import pandas as pd
from main_study.regression import FEATURES, fit

# Same models as the main study, but comparing winner markets to brackets and combos instead of categories
def midterm_models(df):
    uncertain = df[df["still_uncertain"]]
    results = [
        fit(df, "brier", FEATURES, "group", "Brackets and Combos", "M1. all midterm markets"),
        fit(uncertain, "brier", FEATURES, "group", "Brackets and Combos", "M2. still uncertain (10-90c)"),
        fit(df, "yes_minus_price", FEATURES, "group", "Brackets and Combos", "M3. signed error (YES overpricing)")
    ]
    return pd.concat(results, ignore_index=True)