"""All pre-registered constants for the fundamental LTR top-1 study.

Frozen pre-registration: docs/science-superpowers/preregistrations/2026-11-30-fundamental-ltr-top1-backtest.md
Do not change any value here after the freeze without documenting a deviation.
"""
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RAW = REPO / "data" / "raw"
DERIVED = REPO / "data" / "derived"
RESULTS = REPO / "data" / "results" / "2026-11-30-fundamental-ltr-top1"

# Universe / PIT rules
UNIVERSE_MIN = 300
LAG_Q = 45          # days after period_end for quarterly statements
LAG_A = 90          # days after period_end for annual statements
LAG_SENSITIVITY = 90  # all statements (robustness only)

# Sample split (v2 pre-registered: annual-only features, max yfinance period)
DEV_START = "2023-08-01"
DEV_END = "2025-10-31"
HOLDOUT_START = "2025-11-01"
HOLDOUT_END = "2026-11-27"

# Walk-forward folds (development only, v2)
FOLDS = {
    "A": {
        "train": ("2023-08-01", "2024-06-30"),
        "val": ("2024-07-01", "2024-12-31"),
        "test": ("2025-01-01", "2025-05-31"),
    },
    "B": {
        "train": ("2023-08-01", "2025-05-31"),
        "val": ("2025-06-01", "2025-08-31"),
        "test": ("2025-09-01", "2025-10-31"),
    },
}
PURGE_DAYS = 2      # label spans t+1..t+2
EMBARGO_DAYS = 20

# Costs
COST_BPS_SIDE = 6
COST_STRESS_BPS_SIDE = 20

# Inference
BT_BLOCK = 20
BT_N = 10000
SEED = 20261130
HAC_LAG = 5

# Model configs (smoke-tested on synthetic data before freeze)
BASE_PARAMS = dict(
    objective="rank:pairwise",
    eval_metric="ndcg@1",
    n_estimators=500,
    learning_rate=0.05,
    subsample=0.7,
    colsample_bytree=0.7,
    reg_lambda=1.0,
    tree_method="hist",
    random_state=SEED,
    n_jobs=4,
    early_stopping_rounds=30,
)
CONFIGS = {
    "C1": {**BASE_PARAMS, "max_depth": 3, "min_child_weight": 10},
    "C2": {**BASE_PARAMS, "max_depth": 4, "min_child_weight": 30},
}
TRIALS = 5  # 4 dev fits + 1 final (for DSR)

# Files
PRICES = RAW / "prices" / "sp500_daily.parquet"
STATEMENTS = RAW / "fundamentals" / "sp500_statements_long.parquet"
SP500_CSV = RAW / "sp500_github" / "sp500.csv"
SPELLS_CSV = RAW / "sp500_github" / "sp500_ticker_start_end.csv"
UNIVERSE_PARQUET = DERIVED / "universe_pit.parquet"
PANEL_Q = DERIVED / "statements_wide_q.parquet"
PANEL_A = DERIVED / "statements_wide_a.parquet"
FEATURES = DERIVED / "features_daily.parquet"
LABELS = DERIVED / "labels_daily.parquet"
DEV_PREDICTIONS = DERIVED / "dev_predictions.parquet"
DEV_TRIALS = DERIVED / "dev_trials.json"
SELECTED_CONFIG = DERIVED / "selected_config.json"
HOLDOUT_PREDICTIONS = DERIVED / "holdout_predictions.parquet"
HOLDOUT_LOCK = DERIVED / "holdout_lock.json"
