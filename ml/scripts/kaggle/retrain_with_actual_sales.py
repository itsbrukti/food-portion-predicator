"""Retrain the operational demand model from Kaggle data plus actual sales only.

Prediction outputs are used only to link a service record to its prediction context.
The target is always DailyItemRecord.sold_qty (actual customer sales), never a
predicted or recommended quantity.
"""
from __future__ import annotations
import json
import math
import sys
from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import text
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

BASE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(BASE))
from backend.app.database import engine
from backend.app.services.prediction_service import _is_fasting

ART = BASE / "ml" / "artifacts"
REPORTS = BASE / "ml" / "reports" / "retraining"
CONTINUOUS_DATA = BASE / "ml" / "data" / "continuous_learning"
DATA = BASE / "ml" / "data" / "public_kaggle" / "processed" / "kaggle_restaurant_3_training_25_columns.csv"
CAT = ["item_id", "category", "unit", "day_of_week", "weather_condition"]
NUM = ["day_of_week_num", "month", "is_weekend", "is_holiday", "is_fasting_day",
       "temperature_forecast_c", "precipitation_mm", "lag_1_sales", "lag_7_sales",
       "same_weekday_last_week", "rolling_7_service_avg", "rolling_14_service_avg"]
FEATURES = CAT + NUM
TARGET = "quantity_sold"


def operational_rows():
    """Build one ML row per verified saved actual-sale record."""
    sql = text("""
      SELECT d.id AS source_record_id, d.item_id, m.item_code, m.name AS item_name,
             c.name AS category, m.unit, d.service_date, d.sold_qty,
             d.sold_out_flag, d.service_period, pr.is_holiday, pr.holiday_name,
             pr.special_event, wr.temperature_c, wr.condition, wr.precipitation_mm
      FROM daily_item_records d
      JOIN menu_items m ON m.id = d.item_id
      JOIN menu_categories c ON c.id = m.category_id
      LEFT JOIN prediction_items pi ON pi.id = d.prediction_item_id
      LEFT JOIN prediction_runs pr ON pr.id = pi.prediction_run_id
      LEFT JOIN weather_records wr ON wr.id = pr.weather_record_id
      WHERE d.is_verified = TRUE
        AND d.sold_qty IS NOT NULL
        AND d.sold_qty >= 0
        AND d.service_date <= CURRENT_DATE
        AND m.restaurant_id = d.restaurant_id
      ORDER BY d.service_date, d.id
    """)
    history_sql = text("""
      SELECT d.item_id, d.service_date, d.sold_qty, d.sold_out_flag,
             d.service_period, d.is_verified
      FROM daily_item_records d
      JOIN menu_items m ON m.id = d.item_id
      WHERE d.is_verified = TRUE
        AND d.sold_qty IS NOT NULL
        AND d.sold_qty >= 0
        AND d.service_date <= CURRENT_DATE
        AND m.restaurant_id = d.restaurant_id
      ORDER BY d.service_date, d.id
    """)
    with engine.connect() as conn:
        raw = pd.read_sql(sql, conn)
        history = pd.read_sql(history_sql, conn)
    if raw.empty:
        return pd.DataFrame()

    raw["service_date"] = pd.to_datetime(raw["service_date"])
    history["service_date"] = pd.to_datetime(history["service_date"])
    rows = []
    for _, record in raw.iterrows():
        service_day = record.service_date
        prior = history[(history.item_id == record.item_id)
                        & (history.service_date < service_day)
                        & (history.service_date >= service_day - pd.Timedelta(days=30))].copy()
        # Match prediction_service._get_lag_features: exclude an entire date
        # when any record for that item/day was marked sold out; prefer All-day
        # values, otherwise sum period-specific sales.
        sold_out_mask = prior.sold_out_flag.fillna(False).astype(bool)
        sold_out_days = set(prior.loc[sold_out_mask, "service_date"])
        if sold_out_days:
            prior = prior[~prior.service_date.isin(sold_out_days)]
        daily_by_date = {}
        for day, day_rows in prior.groupby("service_date"):
            all_day_rows = day_rows[day_rows.service_period.fillna("").str.strip().str.lower() == "all-day"]
            daily_by_date[day] = (float(all_day_rows.iloc[0].sold_qty)
                                  if not all_day_rows.empty
                                  else float(day_rows.sold_qty.sum()))
        dates_sorted = sorted(daily_by_date, reverse=True)
        daily = [daily_by_date[day] for day in dates_sorted]
        same_weekday = next((daily_by_date[day] for day in dates_sorted
                             if day.weekday() == service_day.weekday()), np.nan)
        rows.append({
            "item_id": record.item_code,
            "item_name": record.item_name,
            "category": record.category,
            "unit": record.unit,
            "day_of_week": service_day.day_name(),
            "weather_condition": (str(record.condition) if pd.notna(record.condition) and str(record.condition).strip() else "Unknown"),
            "day_of_week_num": service_day.weekday(),
            "month": service_day.month,
            "is_weekend": int(service_day.weekday() >= 5),
            "is_holiday": int(pd.notna(record.is_holiday) and bool(record.is_holiday)),
            "is_fasting_day": int(_is_fasting(service_day.date())),
            "temperature_forecast_c": (float(record.temperature_c) if pd.notna(record.temperature_c) else np.nan),
            "precipitation_mm": (float(record.precipitation_mm)
                                 if pd.notna(record.precipitation_mm) else 0.0),
            "lag_1_sales": daily[0] if len(daily) >= 1 else np.nan,
            "lag_7_sales": daily[6] if len(daily) >= 7 else np.nan,
            "same_weekday_last_week": same_weekday,
            "rolling_7_service_avg": float(np.mean(daily[:7])) if daily else np.nan,
            "rolling_14_service_avg": float(np.mean(daily[:14])) if daily else np.nan,
            TARGET: float(record.sold_qty),
            "service_date": service_day,
            "source_record_id": int(record.source_record_id),
            "sold_out_flag": bool(record.sold_out_flag),
        })
    return pd.DataFrame(rows).drop_duplicates("source_record_id")


def build_pipeline():
    prep = ColumnTransformer([
        ("cat", Pipeline([
            ("impute", SimpleImputer(strategy="constant", fill_value="UNKNOWN")),
            ("ohe", OneHotEncoder(handle_unknown="ignore")),
        ]), CAT),
        ("num", Pipeline([
            ("impute", SimpleImputer(strategy="median")),
            ("scale", StandardScaler()),
        ]), NUM),
    ])
    return Pipeline([("prep", prep), ("model", RandomForestRegressor(
        n_estimators=240, max_depth=14, min_samples_leaf=2,
        random_state=42, n_jobs=-1,
    ))])


def _regression_metrics(name: str, y_true, y_pred) -> dict:
    y_true_arr = np.asarray(y_true, dtype=float)
    y_pred_arr = np.clip(np.asarray(y_pred, dtype=float), 0, None)
    mae = float(mean_absolute_error(y_true_arr, y_pred_arr))
    rmse = float(math.sqrt(mean_squared_error(y_true_arr, y_pred_arr)))
    r2 = float(r2_score(y_true_arr, y_pred_arr)) if len(y_true_arr) > 1 and np.var(y_true_arr) > 0 else 0.0
    return {"name": name, "MAE": round(mae, 4), "RMSE": round(rmse, 4), "R2": round(r2, 4)}


def _historical_baseline_eval(train_df: pd.DataFrame, eval_df: pd.DataFrame, label: str) -> dict:
    baseline = train_df.groupby(["item_id", "day_of_week"])[TARGET].mean().reset_index()
    baseline.columns = ["item_id", "day_of_week", "baseline_pred"]
    item_mean = train_df.groupby("item_id")[TARGET].mean().reset_index()
    item_mean.columns = ["item_id", "item_pred"]
    global_mean = float(train_df[TARGET].mean())
    merged = eval_df[["item_id", "day_of_week", TARGET]].merge(
        baseline, on=["item_id", "day_of_week"], how="left"
    ).merge(item_mean, on="item_id", how="left")
    preds = merged["baseline_pred"].fillna(merged["item_pred"]).fillna(global_mean)
    return _regression_metrics(label, merged[TARGET], preds)


def evaluate_combined_chronologically(combined: pd.DataFrame) -> dict:
    """Compute honest chronological validation/test metrics before final full refit."""
    dates = sorted(combined["service_date"].dropna().unique())
    if len(dates) < 10:
        return {}
    train_cut = dates[int(len(dates) * 0.70)]
    val_cut = dates[int(len(dates) * 0.85)]
    train_df = combined[combined["service_date"] < train_cut].copy()
    val_df = combined[(combined["service_date"] >= train_cut) & (combined["service_date"] < val_cut)].copy()
    test_df = combined[combined["service_date"] >= val_cut].copy()
    if train_df.empty or val_df.empty or test_df.empty:
        return {}

    eval_pipe = build_pipeline()
    eval_pipe.fit(train_df[FEATURES], train_df[TARGET].astype(float))

    val_preds = np.clip(eval_pipe.predict(val_df[FEATURES]), 0, None)
    test_preds = np.clip(eval_pipe.predict(test_df[FEATURES]), 0, None)
    y_test = test_df[TARGET].astype(float).to_numpy()
    overall_bias = float(np.mean(test_preds - y_test))

    # Per-item test error analysis
    item_df = test_df.copy()
    item_df["pred"] = test_preds
    item_df["error"] = item_df["pred"] - item_df[TARGET].astype(float)
    label_col = "item_name" if "item_name" in item_df.columns else "item_id"
    per_item = {}
    for item, grp in item_df.groupby(label_col):
        if pd.isna(item):
            continue
        per_item[str(item)] = {
            "MAE": round(float(grp["error"].abs().mean()), 3),
            "RMSE": round(float(np.sqrt(np.mean(grp["error"] ** 2))), 3),
            "Bias": round(float(grp["error"].mean()), 3),
        }

    # Robustness analysis across weekend/holiday/weather
    robustness = {}
    for condition_name, col in [("weekend", "is_weekend"), ("holiday", "is_holiday"), ("weather", "weather_condition")]:
        robustness[condition_name] = {}
        if col not in item_df.columns:
            continue
        valid = item_df[item_df[col].notna()]
        for val, grp in valid.groupby(col):
            key = str(int(val)) if col in ("is_weekend", "is_holiday") else str(val)
            robustness[condition_name][key] = {
                "rows": int(len(grp)),
                "MAE": round(float(grp["error"].abs().mean()), 4),
                "RMSE": round(float(np.sqrt(np.mean(grp["error"] ** 2))), 4),
            }

    # Separate operational subset evaluation inside test set (if present)
    op_mask = item_df.get("training_source") == "verified_actual_sales"
    op_eval = None
    if isinstance(op_mask, pd.Series) and op_mask.any():
        op_df = item_df[op_mask]
        op_eval = _regression_metrics("RandomForest (Operational TEST)", op_df[TARGET], op_df["pred"])
        op_eval["rows"] = int(len(op_df))

    return {
        "split": {
            "train_rows": int(len(train_df)),
            "val_rows": int(len(val_df)),
            "test_rows": int(len(test_df)),
            "train_end_date": str(train_df["service_date"].max().date()),
            "val_start_date": str(val_df["service_date"].min().date()),
            "val_end_date": str(val_df["service_date"].max().date()),
            "test_start_date": str(test_df["service_date"].min().date()),
            "test_end_date": str(test_df["service_date"].max().date()),
        },
        "validation_metrics": _regression_metrics("RandomForest (VAL)", val_df[TARGET], val_preds),
        "test_metrics": _regression_metrics("RandomForest (TEST)", y_test, test_preds),
        "baseline_test_metrics": _historical_baseline_eval(train_df, test_df, "Historical Baseline (TEST)"),
        "overall_test_bias": round(overall_bias, 4),
        "per_item_test_error_analysis": per_item,
        "robustness_analysis": robustness,
        "operational_test_metrics": op_eval,
    }


def main():
    print("Loading the processed Kaggle base dataset...")
    if not DATA.is_file():
        raise FileNotFoundError(f"Kaggle training dataset not found: {DATA}")
    kaggle = pd.read_csv(DATA, parse_dates=["service_date"])
    kaggle[TARGET] = pd.to_numeric(kaggle[TARGET], errors="coerce")
    kaggle = kaggle.dropna(subset=[TARGET, "service_date", "item_id"])
    kaggle = kaggle[kaggle[TARGET] >= 0].copy()
    # Align weekend definition with operational rows and inference (Sat/Sun)
    # without modifying the source Kaggle CSV file on disk.
    kaggle["is_weekend"] = (kaggle["service_date"].dt.weekday >= 5).astype(int)

    actual = operational_rows()
    print(f"Kaggle base rows: {len(kaggle)}")
    print(f"Saved actual-sales rows added: {len(actual)}")
    if actual.empty:
        raise RuntimeError("No verified actual-sales records for completed service dates were found. No model was changed.")

    # Every row in this operational portion is based on actual sold_qty.
    # Prediction links only supply optional date/weather context; unlinked
    # verified actual-sales rows are still valid observed sales and are included.
    # Prediction quantities/recommendations are never copied into the target.
    actual["training_source"] = "verified_actual_sales"
    kaggle["training_source"] = "processed_kaggle"
    combined = pd.concat([kaggle, actual], ignore_index=True, sort=False)
    combined[TARGET] = pd.to_numeric(combined[TARGET], errors="coerce")
    combined = combined[combined[TARGET].notna() & combined[TARGET].ge(0)].copy()
    combined["is_holiday"] = combined["is_holiday"].fillna(0).astype(int) if "is_holiday" in combined.columns else 0
    combined["is_weekend"] = (combined["service_date"].dt.weekday >= 5).astype(int)

    CONTINUOUS_DATA.mkdir(parents=True, exist_ok=True)
    snapshot = CONTINUOUS_DATA / "combined_training_dataset_latest.csv"
    temp_snapshot = snapshot.with_suffix(".tmp")
    combined.to_csv(temp_snapshot, index=False)
    temp_snapshot.replace(snapshot)
    actual.to_csv(CONTINUOUS_DATA / "actual_sales_training_rows_latest.csv", index=False)

    # Evaluate honestly on a chronological holdout BEFORE fitting final model on 100% of data.
    eval_summary = evaluate_combined_chronologically(combined)

    X = combined[FEATURES].copy()
    y = combined[TARGET].astype(float)
    candidate = build_pipeline()
    candidate.fit(X, y)

    ART.mkdir(parents=True, exist_ok=True)
    latest = ART / "latest.json"
    previous = {}
    if latest.exists():
        try:
            previous = json.loads(latest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            previous = {}

    version = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    artifact_name = f"model_{version}.joblib"
    metadata_name = f"model_meta_{version}.json"
    artifact_path = ART / artifact_name
    joblib.dump(candidate, artifact_path)

    metadata = {
        "version": version,
        "algorithm": "RandomForestRegressor (Kaggle + actual sales)",
        "trained_at": datetime.now().isoformat(),
        "dataset_rows": int(len(combined)),
        "dataset_source": "Processed Kaggle Restaurant 3 data plus all verified actual sales",
        "kaggle_rows": int(len(kaggle)),
        "actual_sales_rows": int(len(actual)),
        "features": FEATURES,
        "target": TARGET,
        "training_mode": "full_refit_after_each_actual_sales_save",
        "weekend_definition": "Saturday and Sunday (weekday >= 5)",
        "previous_model_version": previous.get("version"),
        "status": "deployed",
        "artifact_path": artifact_name,
        "training_dataset_snapshot": "ml/data/continuous_learning/combined_training_dataset_latest.csv",
        "actual_sales_snapshot": "ml/data/continuous_learning/actual_sales_training_rows_latest.csv",
        "validation_metrics": eval_summary.get("validation_metrics", {}),
        "test_metrics": eval_summary.get("test_metrics", {}),
        "baseline_test_metrics": eval_summary.get("baseline_test_metrics", {}),
        "operational_test_metrics": eval_summary.get("operational_test_metrics"),
        "overall_test_bias": eval_summary.get("overall_test_bias"),
        "per_item_test_error_analysis": eval_summary.get("per_item_test_error_analysis", {}),
        "robustness_analysis": eval_summary.get("robustness_analysis", {}),
        "evaluation_split": eval_summary.get("split", {}),
        "note": "Actual-sale target is sold_qty. Prediction and recommended quantities are not training targets. Linked and unlinked verified actual-sales rows are included. No minimum-record threshold is used.",
    }
    metadata_path = ART / metadata_name
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    REPORTS.mkdir(parents=True, exist_ok=True)
    report = {
        "run_at": datetime.now().isoformat(),
        "status": "deployed",
        "kaggle_rows_used": int(len(kaggle)),
        "actual_sales_rows_total": int(len(actual)),
        "actual_sales_rows_training": int(len(actual)),
        "training_dataset_rows": int(len(combined)),
        "training_target": "actual sold_qty for operational rows; quantity_sold for Kaggle rows",
        "predicted_values_used_as_targets": False,
        "minimum_actual_sales_threshold": 0,
        "deployed_version": version,
        "candidate_holdout_mae": eval_summary.get("test_metrics", {}).get("MAE"),
        "validation_metrics": eval_summary.get("validation_metrics", {}),
        "test_metrics": eval_summary.get("test_metrics", {}),
        "baseline_test_metrics": eval_summary.get("baseline_test_metrics", {}),
        "operational_test_metrics": eval_summary.get("operational_test_metrics"),
        "overall_test_bias": eval_summary.get("overall_test_bias"),
        "per_item_test_error_analysis": eval_summary.get("per_item_test_error_analysis", {}),
        "robustness_analysis": eval_summary.get("robustness_analysis", {}),
        "evaluation_split": eval_summary.get("split", {}),
        "message": "Model retrained after actual-sales save using all accumulated actual-sales rows.",
        "training_dataset_snapshot": (str(snapshot.relative_to(BASE)) if snapshot.is_relative_to(BASE) else str(snapshot)),
    }
    report_path = REPORTS / f"retraining_{version}.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    # Update the live pointer last. If fitting or any preceding file write fails,
    # the previous deployed model remains the one used by the application.
    pointer_temp = latest.with_suffix(".json.tmp")
    pointer_temp.write_text(
        json.dumps({"version": version, "path": artifact_name, "meta": metadata_name}, indent=2),
        encoding="utf-8",
    )
    pointer_temp.replace(latest)

    print("MODEL TRAINING AND DEPLOYMENT SUCCEEDED")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
