"""
Prediction service: load ML model and generate demand forecasts
"""

import os
import sys
import json
import math
from datetime import date, timedelta
from typing import Optional
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session
from ..models.db_models import (
    MenuItem, DailyItemRecord, PredictionRun, PredictionItem,
    WeatherRecord, Restaurant
)

# ML module path
ML_SRC = os.path.join(os.path.dirname(__file__), "..", "..", "..", "ml", "src")
ML_ART = os.path.join(os.path.dirname(__file__), "..", "..", "..", "ml", "artifacts")

CATEGORICAL_FEATURES = ["item_id", "category", "unit", "day_of_week", "weather_condition"]
NUMERIC_FEATURES = [
    "day_of_week_num", "month", "is_weekend", "is_holiday", "is_fasting_day",
    "temperature_forecast_c", "precipitation_mm",
    "lag_1_sales", "lag_7_sales", "same_weekday_last_week",
    "rolling_7_service_avg", "rolling_14_service_avg",
]

FASTING_PERIODS = [
    (date(2024, 3, 11), date(2024, 4, 19)),
    (date(2025, 3, 3), date(2025, 4, 11)),
    (date(2026, 2, 23), date(2026, 4, 3)),
]


def _is_fasting(d: date) -> bool:
    if d.weekday() in (2, 4):
        return True
    for s, e in FASTING_PERIODS:
        if s <= d <= e:
            return True
    return False


_model_cache = None
_model_meta_cache = None
_model_pointer_sig = None


def load_model():
    """Load the active operational model and notice safely deployed versions.

    The pointer is checked on each call; the artifact itself is only loaded again
    when latest.json changes. This lets a running API process adopt an approved
    model after controlled retraining without requiring a server restart.
    """
    global _model_cache, _model_meta_cache, _model_pointer_sig
    latest_path = os.path.join(ML_ART, "latest.json")
    if not os.path.exists(latest_path):
        return None, None
    stat = os.stat(latest_path)
    pointer_sig = (stat.st_mtime_ns, stat.st_size)
    if _model_cache is not None and _model_pointer_sig == pointer_sig:
        return _model_cache, _model_meta_cache

    import joblib
    with open(latest_path, encoding="utf-8") as f:
        ref = json.load(f)
    model_path = ref["path"]
    meta_path = ref["meta"]
    if not os.path.isabs(model_path):
        model_path = os.path.join(ML_ART, model_path)
    if not os.path.isabs(meta_path):
        meta_path = os.path.join(ML_ART, meta_path)
    _model_cache = joblib.load(model_path)
    with open(meta_path, encoding="utf-8") as f:
        _model_meta_cache = json.load(f)
    _model_pointer_sig = pointer_sig
    return _model_cache, _model_meta_cache





def _get_lag_features(
    db: Session,
    item_db_id: int,
    item_code: str,
    pred_date: date,
) -> dict:
    """Compute daily sales features from complete, verified historical days."""

    cutoff = pred_date - timedelta(days=30)

    records = (
        db.query(DailyItemRecord)
        .filter(
            DailyItemRecord.item_id == item_db_id,
            DailyItemRecord.service_date < pred_date,
            DailyItemRecord.service_date >= cutoff,
            DailyItemRecord.is_verified == True,
        )
        .order_by(DailyItemRecord.service_date.desc())
        .all()
    )

    if not records:
        return {
            "lag_1_sales": None,
            "lag_7_sales": None,
            "same_weekday_last_week": None,
            "rolling_7_service_avg": None,
            "rolling_14_service_avg": None,
        }

    # Group records by date.
    records_by_day = {}

    for record in records:
        records_by_day.setdefault(record.service_date, []).append(record)

    daily_sales = {}

    for day, day_records in records_by_day.items():

        # A sold-out record means the actual demand may be higher
        # than the quantity sold. Exclude the entire day.
        if any(record.sold_out_flag for record in day_records):
            continue

        # Prefer an All-day record if one exists.
        all_day_record = next(
            (
                record for record in day_records
                if (record.service_period or "").strip().lower() == "all-day"
            ),
            None,
        )

        if all_day_record:
            daily_sales[day] = float(all_day_record.sold_qty)
        else:
            # For historical Lunch/Dinner records, sum the periods.
            daily_sales[day] = sum(
                float(record.sold_qty) for record in day_records
            )

    if not daily_sales:
        return {
            "lag_1_sales": None,
            "lag_7_sales": None,
            "same_weekday_last_week": None,
            "rolling_7_service_avg": None,
            "rolling_14_service_avg": None,
        }

    dates_sorted = sorted(daily_sales.keys(), reverse=True)
    sales_sorted = [daily_sales[day] for day in dates_sorted]

    lag_1 = sales_sorted[0]
    lag_7 = sales_sorted[6] if len(sales_sorted) >= 7 else None

    target_weekday = pred_date.weekday()
    same_weekday = None

    for day in dates_sorted:
        if day.weekday() == target_weekday:
            same_weekday = daily_sales[day]
            break

    rolling_7 = round(float(np.mean(sales_sorted[:7])), 2)
    rolling_14 = round(float(np.mean(sales_sorted[:14])), 2)

    return {
        "lag_1_sales": lag_1,
        "lag_7_sales": lag_7,
        "same_weekday_last_week": same_weekday,
        "rolling_7_service_avg": rolling_7,
        "rolling_14_service_avg": rolling_14,
    }



def generate_predictions(
    db: Session,
    restaurant: Restaurant,
    pred_date: date,
    is_holiday: bool,
    holiday_name: Optional[str],
    special_event: Optional[str],
    weather_record: Optional[WeatherRecord],
    safety_margin: float,
    items: list[MenuItem],
    model_version: Optional[str],
) -> list[dict]:
    """Core prediction logic."""
    model, meta = load_model()

    weekday_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    weekday_num = pred_date.weekday()
    is_weekend = weekday_num >= 5
    is_fasting = _is_fasting(pred_date)

    temp_c = weather_record.temperature_c if weather_record else None
    condition = weather_record.condition if weather_record else "Unknown"
    precip = weather_record.precipitation_mm if weather_record else 0.0

    rows = []
    for item in items:
        lags = _get_lag_features(db, item.id, item.item_code, pred_date)
        rows.append({
            "item_id": item.item_code,
            "category": item.category.name if item.category else "Unknown",
            "unit": item.unit,
            "day_of_week": weekday_names[weekday_num],
            "weather_condition": condition if condition else "Unknown",
            "day_of_week_num": weekday_num,
            "month": pred_date.month,
            "is_weekend": int(is_weekend),
            "is_holiday": int(is_holiday),
            "is_fasting_day": int(is_fasting),
            "temperature_forecast_c": temp_c,
            "precipitation_mm": precip,
            "lag_1_sales": lags["lag_1_sales"],
            "lag_7_sales": lags["lag_7_sales"],
            "same_weekday_last_week": lags["same_weekday_last_week"],
            "rolling_7_service_avg": lags["rolling_7_service_avg"],
            "rolling_14_service_avg": lags["rolling_14_service_avg"],
            "_item_db_id": item.id,
            "_item_name": item.name,
            "_has_history": lags["lag_1_sales"] is not None,
        })

    df = pd.DataFrame(rows)

    if model is None:
        # A historical fallback is transparent; an item with no history needs staff review.
        results = []
        for _, row in df.iterrows():
            fallback = row["rolling_7_service_avg"]
            has_history = bool(row["_has_history"])
            if not has_history or pd.isna(fallback):
                results.append({
                    "item_id": int(row["_item_db_id"]),
                    "item_name": str(row["_item_name"]),
                    "unit": str(row["unit"]),
                    "predicted_demand": 0.0,
                    "recommended_qty": 0,
                    "has_history": False,
                    "warning": "No trained model or sales history — enter a staff estimate before preparation",
                })
                continue
            recommended = math.ceil(fallback * safety_margin)
            results.append({
                "item_id": int(row["_item_db_id"]),
                "item_name": str(row["_item_name"]),
                "unit": str(row["unit"]),
                "predicted_demand": round(float(fallback), 2),
                "recommended_qty": recommended,
                "has_history": has_history,
                "warning": "Model unavailable — using recent verified historical average",
            })
        return results

    X = df[CATEGORICAL_FEATURES + NUMERIC_FEATURES]
    preds = np.clip(model.predict(X), 0, None)

    results = []
    for i, (_, row) in enumerate(df.iterrows()):
        predicted = float(preds[i])
        recommended = math.ceil(predicted * safety_margin)
        has_hist = bool(row["_has_history"])
        if not has_hist:
            warning = (
                "No verified restaurant sales history for this food; the estimate "
                "uses the Kaggle-trained model. Record actual service quantities "
                "to personalize future forecasts."
            )
        else:
            warning = None
        results.append({
            "item_id": int(row["_item_db_id"]),
            "item_name": str(row["_item_name"]),
            "unit": str(row["unit"]),
            "category": str(row["category"]),
            "predicted_demand": round(predicted, 2),
            "recommended_qty": recommended,
            "has_history": has_hist,
            "warning": warning,
        })
    return results
