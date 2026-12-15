# Does Virality Impact Prediction Markets?

## Setup

Python 3.10 or later
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## How to run

Run everything in this order from this folder (download can be skipped as the data has been pushed to the repository):

```bash
# Main study
python run.py download            # Kalshi series, markets and hourly history
python run.py exposure            # Polymarket comment counts per category
python run.py analyze             # spikes, calibration, traction
python run.py regression          # regressions

# Midterms
python run.py midterms            # midterm markets and hourly history
python run.py midterms-analyze    # products, party check, Google Trends, case studies, regressions
```



## Outputs

- `data/`: tables for the main study
- `data/midterms/`: tables for the midterms
- `figures/main_study/` and `figures/midterms/`: the figures used in the report
- `data/midterms/trends`: manually exported from Google Trends