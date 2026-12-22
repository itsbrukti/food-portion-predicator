"""
ML Pipeline: Preprocessing, Training, Evaluation, and Export
Smart Food Preparation Prediction System
"""

import pandas as pd
import numpy as np
import os
import json
import math
from datetime import datetime

from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.tree import DecisionTreeRegressor
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import joblib
import warnings
warnings.filterwarnings("ignore")


# ─── Paths ────────────────────────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(BASE_DIR, "..", "data", "public_kaggle", "processed", "kaggle_restaurant_3_training_25_columns.csv")
ARTIFACTS_DIR = os.path.join(BASE_DIR, "..", "artifacts")
REPORTS_DIR = os.path.join(BASE_DIR, "..", "reports")
os.makedirs(ARTIFACTS_DIR, exist_ok=True)
os.makedirs(REPORTS_DIR, exist_ok=True)

# ─── Feature definitions ──────────────────────────────────────────────────────
CATEGORICAL_FEATURES = ["item_id", "category", "unit", "day_of_week", "weather_condition"]
NUMERIC_FEATURES = [
    "day_of_week_num", "month", "is_weekend", "is_holiday", "is_fasting_day",
    "temperature_forecast_c", "precipitation_mm",
    "lag_1_sales", "lag_7_sales", "same_weekday_last_week",
    "rolling_7_service_avg", "rolling_14_service_avg",
]
# Binary flags stored as int
BOOL_FEATURES = ["is_weekend", "is_holiday", "is_fasting_day"]
TARGET = "quantity_sold"


def load_and_validate(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["service_date"])
    print(f"Loaded {len(df):,} rows from {path}")

    # Basic validation
    assert df["quantity_sold"].ge(0).all(), "Negative sales found"
    assert df["quantity_prepared"].dropna().ge(0).all(), "Negative preparation found"
    dup = df.duplicated(["item_id", "service_date", "service_period"]).sum()
    if dup > 0:
        print(f"WARNING: {dup} duplicate item/date/period rows found — dropping extras")
        df = df.drop_duplicates(["item_id", "service_date", "service_period"], keep="first")

    for b in BOOL_FEATURES:
        if df[b].dtype == bool:
            df[b] = df[b].astype(int)

    # Only keep rows that have at least lag_1_sales (drop first day per item)
    df = df.dropna(subset=["lag_1_sales"])
    print(f"After dropping initial NaN lag rows: {len(df):,} rows")
    return df


def chronological_split(df: pd.DataFrame, train_frac=0.70, val_frac=0.15):
    """Split by date to avoid leakage."""
    dates = sorted(df["service_date"].unique())
    n = len(dates)
    train_end_idx = int(n * train_frac)
    val_end_idx = int(n * (train_frac + val_frac))

    train_cut = dates[train_end_idx]
    val_cut = dates[val_end_idx]

    train = df[df["service_date"] < train_cut]
    val = df[(df["service_date"] >= train_cut) & (df["service_date"] < val_cut)]
    test = df[df["service_date"] >= val_cut]

    print(f"Train: {len(train):,} rows | Val: {len(val):,} rows | Test: {len(test):,} rows")
    print(f"Train up to: {train['service_date'].max().date()} | "
          f"Val: {val['service_date'].min().date()} - {val['service_date'].max().date()} | "
          f"Test from: {test['service_date'].min().date()}")
    return train, val, test


def build_preprocessor():
    cat_pipe = Pipeline([
        ("impute", SimpleImputer(strategy="constant", fill_value="UNKNOWN")),
        ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
    ])
    num_pipe = Pipeline([
        ("impute", SimpleImputer(strategy="median")),
        ("scale", StandardScaler()),
    ])
    return ColumnTransformer([
        ("cat", cat_pipe, CATEGORICAL_FEATURES),
        ("num", num_pipe, NUMERIC_FEATURES),
    ])


def evaluate(name: str, model, X_val, y_val):
    preds = model.predict(X_val)
    preds_clipped = np.clip(preds, 0, None)
    mae = mean_absolute_error(y_val, preds_clipped)
    rmse = math.sqrt(mean_squared_error(y_val, preds_clipped))
    r2 = r2_score(y_val, preds_clipped)
    print(f"  {name:30s}  MAE={mae:.2f}  RMSE={rmse:.2f}  R²={r2:.4f}")
    return {"name": name, "MAE": round(mae, 4), "RMSE": round(rmse, 4), "R2": round(r2, 4)}


def historical_baseline(train: pd.DataFrame, val: pd.DataFrame) -> float:
    """Simple baseline: mean sold per item+weekday from training set."""
    baseline = train.groupby(["item_id", "day_of_week"])["quantity_sold"].mean().reset_index()
    baseline.columns = ["item_id", "day_of_week", "baseline_pred"]
    merged = val.merge(baseline, on=["item_id", "day_of_week"], how="left")
    merged["baseline_pred"] = merged["baseline_pred"].fillna(
        train.groupby("item_id")["quantity_sold"].mean().mean()
    )
    mae = mean_absolute_error(val["quantity_sold"], merged["baseline_pred"])
    rmse = math.sqrt(mean_squared_error(val["quantity_sold"], merged["baseline_pred"]))
    r2 = r2_score(val["quantity_sold"], merged["baseline_pred"])
    print(f"  {'Historical Baseline':30s}  MAE={mae:.2f}  RMSE={rmse:.2f}  R²={r2:.4f}")
    return {"name": "Historical Baseline", "MAE": round(mae, 4), "RMSE": round(rmse, 4), "R2": round(r2, 4)}


def per_item_error_analysis(model, X_val, val_df: pd.DataFrame) -> dict:
    preds = np.clip(model.predict(X_val), 0, None)

    val_df = val_df.copy()
    val_df["pred"] = preds
    val_df["error"] = val_df["pred"] - val_df["quantity_sold"]
    val_df["absolute_error"] = val_df["error"].abs()

    result = {}

    for item, grp in val_df.groupby("item_name"):
        mae = mean_absolute_error(grp["quantity_sold"], grp["pred"])
        rmse = np.sqrt(np.mean(grp["error"] ** 2))
        bias = grp["error"].mean()

        result[item] = {
            "MAE": round(float(mae), 3),
            "RMSE": round(float(rmse), 3),
            "Bias": round(float(bias), 3)
        }

    return result


def robustness_analysis(model, X_test, test_df: pd.DataFrame) -> dict:
    """Evaluate prediction errors across different test-set conditions."""

    predictions = np.clip(model.predict(X_test), 0, None)

    analysis_df = test_df.copy()
    analysis_df["prediction"] = predictions

    analysis_df["absolute_error"] = (
        analysis_df["prediction"] - analysis_df[TARGET]
    ).abs()

    analysis_df["squared_error"] = (
        analysis_df["prediction"] - analysis_df[TARGET]
    ) ** 2

    results = {}

    conditions = {
        "weekend": "is_weekend",
        "holiday": "is_holiday",
        "weather": "weather_condition"
    }

    for condition_name, column in conditions.items():
        results[condition_name] = {}

        for value, group in analysis_df.groupby(column):
            mae = group["absolute_error"].mean()
            rmse = np.sqrt(group["squared_error"].mean())

            results[condition_name][str(value)] = {
                "rows": int(len(group)),
                "MAE": round(float(mae), 4),
                "RMSE": round(float(rmse), 4)
            }

    return results


def train_and_export():
    print("=" * 60)
    print("SMART FOOD PREP — ML PIPELINE")
    print("=" * 60)

    df = load_and_validate(DATA_PATH)

    train, val, test = chronological_split(df)

    X_train = train[CATEGORICAL_FEATURES + NUMERIC_FEATURES]
    y_train = train[TARGET]
    X_val = val[CATEGORICAL_FEATURES + NUMERIC_FEATURES]
    y_val = val[TARGET]
    X_test = test[CATEGORICAL_FEATURES + NUMERIC_FEATURES]
    y_test = test[TARGET]

    preprocessor = build_preprocessor()

    # ─── Candidate models ─────────────────────────────────────────────────────
    candidates = {
        "LinearRegression": LinearRegression(),
        "DecisionTree": DecisionTreeRegressor(max_depth=12, min_samples_leaf=10, random_state=42),
        "RandomForest": RandomForestRegressor(n_estimators=120, max_depth=15,
                                               min_samples_leaf=5, random_state=42, n_jobs=-1),
        "GradientBoosting": GradientBoostingRegressor(n_estimators=120, max_depth=6,
                                                       learning_rate=0.08, random_state=42),
    }

    print("\n-- Validation results ------------------------------")
    baseline_metrics = historical_baseline(train, val)
    all_metrics = [baseline_metrics]
    fitted_models = {}
    for model_name, estimator in candidates.items():
        pipe = Pipeline([("prep", preprocessor), ("model", estimator)])
        pipe.fit(X_train, y_train)
        metrics = evaluate(model_name, pipe, X_val, y_val)
        all_metrics.append(metrics)
        fitted_models[model_name] = pipe

    # Select best model by MAE on validation set
    ml_metrics = [m for m in all_metrics if m["name"] != "Historical Baseline"]
    best = min(ml_metrics, key=lambda m: m["MAE"])
    print(f"\nBest model: {best['name']} (Validation MAE={best['MAE']})")

    best_pipe = fitted_models[best["name"]]

       # ─── Final evaluation on test set ─────────────────────────────────────────
    print("\n-- Test set evaluation -----------------------------")

    # Evaluate the historical baseline using the same test set
    baseline_test_metrics = historical_baseline(train, test)
    baseline_test_metrics["name"] = "Historical Baseline (TEST)"

        # Evaluate the selected machine learning model
    test_metrics = evaluate(f"{best['name']} (TEST)", best_pipe, X_test, y_test)

    # Calculate overall prediction bias on the test set
    test_predictions = np.clip(best_pipe.predict(X_test), 0, None)
    overall_bias = float(np.mean(test_predictions - y_test.to_numpy()))

    print(f"\nOverall Test Bias: {overall_bias:+.3f}")

    per_item = per_item_error_analysis(best_pipe, X_test, test)

    robustness = robustness_analysis(best_pipe, X_test, test)

    print("\n-- Robustness Analysis (test set) ----------------")

    for condition, groups in robustness.items():
        print(f"\n{condition.upper()}:")

        for value, metrics in groups.items():
            print(
                f"  {value:20s} "
                f"Rows={metrics['rows']:5d}  "
                f"MAE={metrics['MAE']:.2f}  "
                f"RMSE={metrics['RMSE']:.2f}"
            )

    print("\n-- Per-item Error Analysis (test set) ----------------")

    for item, metrics in sorted(
        per_item.items(),
        key=lambda x: x[1]["MAE"],
        reverse=True
    ):
        print(
            f"  {item:40s} "
            f"MAE={metrics['MAE']:.2f}  "
            f"RMSE={metrics['RMSE']:.2f}  "
            f"Bias={metrics['Bias']:+.2f}"
        )
    print("\n-- Per-item Error Analysis (test set) ----------------")

    for item, metrics in sorted(
        per_item.items(),
        key=lambda x: x[1]["MAE"],
        reverse=True
    ):
        print(
            f"  {item:40s} "
            f"MAE={metrics['MAE']:.2f}  "
            f"RMSE={metrics['RMSE']:.2f}  "
            f"Bias={metrics['Bias']:+.2f}"
        )
    # ─── Save artifacts ───────────────────────────────────────────────────────
    version = datetime.now().strftime("%Y%m%d_%H%M%S")
    artifact_path = os.path.join(ARTIFACTS_DIR, f"model_{version}.joblib")
    joblib.dump(best_pipe, artifact_path)
    print(f"\nModel saved: {artifact_path}")

    # Save model metadata
    meta = {
        "version": version,
        "algorithm": best["name"],
        "trained_at": datetime.now().isoformat(),
        "dataset_rows": len(df),
        "dataset_source": "Kaggle Restaurant Sales Report 2024-2025 (Restaurant 3 processed training dataset)",
        "operational_readiness": "demo_only_until_validated_restaurant_records_are_available",
        "train_rows": len(train),
        "val_rows": len(val),
        "test_rows": len(test),
        "features": CATEGORICAL_FEATURES + NUMERIC_FEATURES,
        "target": TARGET,
        "validation_metrics": best,
        "baseline_test_metrics": baseline_test_metrics,
        "test_metrics": test_metrics,
        "overall_test_bias": overall_bias,
        "per_item_test_error_analysis": per_item,
        "robustness_analysis": robustness,
        "artifact_path": os.path.relpath(artifact_path, os.path.dirname(ARTIFACTS_DIR)),
        "status": "deployed",
    }
    meta_path = os.path.join(ARTIFACTS_DIR, f"model_meta_{version}.json")
    with open(meta_path, "w") as f:
        json.dump(meta, f, indent=2)

    # Save latest pointer
    latest_path = os.path.join(ARTIFACTS_DIR, "latest.json")
    with open(latest_path, "w") as f:
        json.dump({
            "version": version,
            "path": os.path.basename(artifact_path),
            "meta": os.path.basename(meta_path),
        }, f, indent=2)

     # Save validation comparison report
    report_path = os.path.join(REPORTS_DIR, f"evaluation_{version}.json")
    full_report = {
        "run_at": datetime.now().isoformat(),
        "all_validation_metrics": all_metrics,
        "best_model": best["name"],
        "baseline_test_metrics": baseline_test_metrics,
        "test_metrics": test_metrics,
        "overall_test_bias": overall_bias,
        "per_item_test_error_analysis": per_item,
        "robustness_analysis": robustness,
    }
    with open(report_path, "w") as f:
        json.dump(full_report, f, indent=2)

    print(f"Report saved: {report_path}")
    print("\nTraining pipeline complete.")
    return best_pipe, meta


def load_latest_model():
    """Load the most recently trained and deployed model."""
    latest_path = os.path.join(ARTIFACTS_DIR, "latest.json")
    if not os.path.exists(latest_path):
        raise FileNotFoundError("No trained model found. Run train_pipeline.py first.")
    with open(latest_path) as f:
        ref = json.load(f)
    model = joblib.load(ref["path"])
    with open(ref["meta"]) as f:
        meta = json.load(f)
    return model, meta


def predict_demand(model, items: list[dict], date_features: dict) -> list[dict]:
    """
    Predict demand for a list of menu items for a given date.
    items: [{"item_id", "item_name", "category", "unit"}, ...]
    date_features: {"day_of_week", "day_of_week_num", "month", "is_weekend",
                    "is_holiday", "is_fasting_day", "temperature_forecast_c",
                    "weather_condition", "precipitation_mm",
                    "lag_1_sales" (dict by item_id), ...}
    """
    rows = []
    for item in items:
        iid = item["item_id"]
        row = {
            "item_id": iid,
            "category": item["category"],
            "unit": item["unit"],
            "day_of_week": date_features["day_of_week"],
            "weather_condition": date_features["weather_condition"],
            "day_of_week_num": date_features["day_of_week_num"],
            "month": date_features["month"],
            "is_weekend": int(date_features["is_weekend"]),
            "is_holiday": int(date_features["is_holiday"]),
            "is_fasting_day": int(date_features["is_fasting_day"]),
            "temperature_forecast_c": date_features["temperature_forecast_c"],
            "precipitation_mm": date_features.get("precipitation_mm", 0.0),
            "lag_1_sales": date_features.get("lag_sales", {}).get(iid, None),
            "lag_7_sales": date_features.get("lag_7_sales", {}).get(iid, None),
            "same_weekday_last_week": date_features.get("same_weekday_last_week", {}).get(iid, None),
            "rolling_7_service_avg": date_features.get("rolling_7_avg", {}).get(iid, None),
            "rolling_14_service_avg": date_features.get("rolling_14_avg", {}).get(iid, None),
        }
        rows.append(row)

    df_pred = pd.DataFrame(rows)
    raw_preds = model.predict(df_pred[CATEGORICAL_FEATURES + NUMERIC_FEATURES])
    raw_preds = np.clip(raw_preds, 0, None)

    results = []
    for i, item in enumerate(items):
        predicted = float(raw_preds[i])
        safety = date_features.get("safety_margin", 1.05)
        # Round up to whole unit if unit is not weight-based
        recommended = math.ceil(predicted * safety)
        has_history = df_pred.iloc[i]["lag_1_sales"] is not None
        results.append({
            "item_id": item["item_id"],
            "item_name": item["item_name"],
            "unit": item["unit"],
            "predicted_demand": round(predicted, 2),
            "recommended_qty": recommended,
            "has_history": has_history,
            "warning": None if has_history else "Insufficient history — using model estimate",
        })
    return results


if __name__ == "__main__":
    train_and_export()
