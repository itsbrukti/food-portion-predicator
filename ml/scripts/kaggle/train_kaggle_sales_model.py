
"""
Kaggle Sales Demand Training Pipeline
Smart Food Preparation Prediction System

Trains a separate model using Kaggle sales records stored in PostgreSQL.

IMPORTANT:
- Predicts quantity_sold, NOT quantity_prepared.
- Does not modify the existing operational model.
- Saves artifacts under ml/artifacts/kaggle/.
"""

import sys
import json
import math
from pathlib import Path
from datetime import datetime

import joblib
import numpy as np
import pandas as pd

from sqlalchemy import text

from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer

from sklearn.linear_model import LinearRegression
from sklearn.tree import DecisionTreeRegressor
from sklearn.ensemble import RandomForestRegressor, GradientBoostingRegressor

from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score
)


# --------------------------------------------------
# 1. PROJECT PATHS AND DATABASE
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parents[3]

sys.path.insert(0, str(BASE_DIR))

from backend.app.database import engine

SOURCE_ID = 1

ARTIFACTS_DIR = BASE_DIR / "ml" / "artifacts" / "kaggle"
REPORTS_DIR = BASE_DIR / "ml" / "reports" / "kaggle"

ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

TARGET = "quantity_sold"


# --------------------------------------------------
# 2. FEATURES
# --------------------------------------------------

CATEGORICAL_FEATURES = [
    "item_id",
    "item_name",
    "category",
    "unit",
    "service_period",
    "day_of_week",
    "weather_condition",
    "holiday_name",
    "special_event",
]

NUMERIC_FEATURES = [
    "day_of_week_num",
    "month",
    "is_weekend",
    "is_holiday",
    "is_fasting_day",
    "temperature_forecast_c",
    "precipitation_mm",
    "lag_1_sales",
    "lag_7_sales",
    "same_weekday_last_week",
    "rolling_7_service_avg",
    "rolling_14_service_avg",
]


# --------------------------------------------------
# 3. LOAD DATA FROM POSTGRESQL
# --------------------------------------------------

def load_data():

    print("\nLoading Kaggle records from PostgreSQL...")

    query = text("""
        SELECT
            i.item_code AS item_id,
            i.item_name,
            i.category,
            i.unit,

            r.service_date,
            r.service_period,
            r.day_of_week,
            r.day_of_week_num,
            r.month,

            r.is_weekend,
            r.is_holiday,
            r.holiday_name,
            r.is_fasting_day,
            r.special_event,

            r.temperature_forecast_c,
            r.weather_condition,
            r.precipitation_mm,

            r.quantity_sold,

            r.lag_1_sales,
            r.lag_7_sales,
            r.same_weekday_last_week,
            r.rolling_7_service_avg,
            r.rolling_14_service_avg

        FROM external_dataset_sales_records r

        JOIN external_dataset_items i
            ON r.item_id = i.id

        WHERE r.source_id = :source_id

        ORDER BY r.service_date, i.item_code
    """)

    with engine.connect() as connection:

        df = pd.read_sql(
            query,
            connection,
            params={"source_id": SOURCE_ID}
        )

        source = connection.execute(
            text("""
                SELECT
                    source_name,
                    source_url,
                    license_name,
                    is_synthetic
                FROM external_dataset_sources
                WHERE id = :source_id
            """),
            {"source_id": SOURCE_ID}
        ).mappings().first()

    if df.empty:
        raise ValueError(
            f"No records found for dataset source ID {SOURCE_ID}"
        )

    if source is None:
        raise ValueError("Dataset source metadata was not found.")

    print(f"Records loaded: {len(df)}")
    print(f"Dataset: {source['source_name']}")
    print(f"Synthetic dataset: {source['is_synthetic']}")

    return df, dict(source)


# --------------------------------------------------
# 4. VALIDATE AND PREPARE DATA
# --------------------------------------------------

def prepare_data(df):

    print("\nValidating dataset...")

    df = df.copy()

    df["service_date"] = pd.to_datetime(
        df["service_date"],
        errors="coerce"
    )

    df[TARGET] = pd.to_numeric(
        df[TARGET],
        errors="coerce"
    )

    original_rows = len(df)

    df = df.dropna(
        subset=["service_date", TARGET, "item_id"]
    )

    df = df[df[TARGET] >= 0]

    duplicates = df.duplicated(
        ["item_id", "service_date", "service_period"]
    ).sum()

    if duplicates:
        print(f"Duplicate records removed: {duplicates}")

        df = df.drop_duplicates(
            ["item_id", "service_date", "service_period"],
            keep="first"
        )

    # Convert Boolean features to numeric values.
    for column in [
        "is_weekend",
        "is_holiday",
        "is_fasting_day"
    ]:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    # Exclude numeric features that are entirely missing.
    available_numeric = [
        column
        for column in NUMERIC_FEATURES
        if df[column].notna().any()
    ]

    unavailable_numeric = [
        column
        for column in NUMERIC_FEATURES
        if column not in available_numeric
    ]

    print(f"Original records: {original_rows}")
    print(f"Usable records: {len(df)}")
    print(f"Available numeric features: {available_numeric}")

    if unavailable_numeric:
        print(
            "Entirely missing numeric features excluded:",
            unavailable_numeric
        )

    print(
        "Missing preparation quantities:",
        "Not used as a target; all imported values are NULL."
    )

    return df, available_numeric


# --------------------------------------------------
# 5. CHRONOLOGICAL SPLIT
# --------------------------------------------------

def chronological_split(df):

    dates = sorted(df["service_date"].unique())

    if len(dates) < 10:
        raise ValueError(
            "Not enough unique service dates for a reliable "
            "chronological split."
        )

    train_end = int(len(dates) * 0.70)
    validation_end = int(len(dates) * 0.85)

    train_cut = dates[train_end]
    validation_cut = dates[validation_end]

    train = df[df["service_date"] < train_cut].copy()

    validation = df[
        (df["service_date"] >= train_cut)
        & (df["service_date"] < validation_cut)
    ].copy()

    test = df[
        df["service_date"] >= validation_cut
    ].copy()

    if train.empty or validation.empty or test.empty:
        raise ValueError("Chronological split produced an empty dataset.")

    print("\nChronological split:")
    print(f"Training records: {len(train)}")
    print(f"Validation records: {len(validation)}")
    print(f"Testing records: {len(test)}")

    print(
        "Training dates:",
        train["service_date"].min().date(),
        "to",
        train["service_date"].max().date()
    )

    print(
        "Validation dates:",
        validation["service_date"].min().date(),
        "to",
        validation["service_date"].max().date()
    )

    print(
        "Testing dates:",
        test["service_date"].min().date(),
        "to",
        test["service_date"].max().date()
    )

    return train, validation, test


# --------------------------------------------------
# 6. BUILD PREPROCESSOR
# --------------------------------------------------

def build_preprocessor(numeric_features):

    categorical_pipeline = Pipeline([
        (
            "imputer",
            SimpleImputer(
                strategy="constant",
                fill_value="UNKNOWN"
            )
        ),
        (
            "encoder",
            OneHotEncoder(
                handle_unknown="ignore",
                sparse_output=False
            )
        )
    ])

    numeric_pipeline = Pipeline([
        (
            "imputer",
            SimpleImputer(strategy="median")
        ),
        (
            "scaler",
            StandardScaler()
        )
    ])

    return ColumnTransformer([
        (
            "categorical",
            categorical_pipeline,
            CATEGORICAL_FEATURES
        ),
        (
            "numeric",
            numeric_pipeline,
            numeric_features
        )
    ])


# --------------------------------------------------
# 7. MODEL EVALUATION
# --------------------------------------------------

def evaluate_model(name, model, X, y):

    predictions = np.clip(
        model.predict(X),
        0,
        None
    )

    mae = mean_absolute_error(y, predictions)

    rmse = math.sqrt(
        mean_squared_error(y, predictions)
    )

    r2 = r2_score(y, predictions)

    result = {
        "name": name,
        "MAE": round(float(mae), 4),
        "RMSE": round(float(rmse), 4),
        "R2": round(float(r2), 4)
    }

    print(
        f"{name:25s} "
        f"MAE={mae:.3f} "
        f"RMSE={rmse:.3f} "
        f"R2={r2:.4f}"
    )

    return result


# --------------------------------------------------
# 8. HISTORICAL BASELINE
# --------------------------------------------------


def historical_baseline(train, evaluation):

    item_weekday_average = (
        train.groupby(["item_id", "day_of_week"])[TARGET]
        .mean()
        .reset_index()
    )

    item_weekday_average.columns = [
        "item_id",
        "day_of_week",
        "baseline_prediction"
    ]

    merged = evaluation[
        ["item_id", "day_of_week", TARGET]
    ].merge(
        item_weekday_average,
        on=["item_id", "day_of_week"],
        how="left"
    )

    merged["baseline_prediction"] = (
        merged["baseline_prediction"].fillna(
            train[TARGET].mean()
        )
    )

    actual = merged[TARGET]
    predictions = merged["baseline_prediction"]

    mae = mean_absolute_error(actual, predictions)
    rmse = math.sqrt(mean_squared_error(actual, predictions))
    r2 = r2_score(actual, predictions)

    result = {
        "name": "Historical Baseline",
        "MAE": round(float(mae), 4),
        "RMSE": round(float(rmse), 4),
        "R2": round(float(r2), 4)
    }

    print(
        f"{'Historical Baseline':25s} "
        f"MAE={mae:.3f} "
        f"RMSE={rmse:.3f} "
        f"R2={r2:.4f}"
    )

    return result


   


# --------------------------------------------------
# 9. TRAIN AND COMPARE MODELS
# --------------------------------------------------

def train_models(train, validation, numeric_features):

    features = CATEGORICAL_FEATURES + numeric_features

    X_train = train[features]
    y_train = train[TARGET]

    X_validation = validation[features]
    y_validation = validation[TARGET]

    candidates = {

        "LinearRegression": LinearRegression(),

        "DecisionTree": DecisionTreeRegressor(
            max_depth=4,
            min_samples_leaf=5,
            random_state=42
        ),

        "RandomForest": RandomForestRegressor(
            n_estimators=100,
            max_depth=8,
            min_samples_leaf=3,
            random_state=42,
            n_jobs=-1
        ),

        "GradientBoosting": GradientBoostingRegressor(
            n_estimators=100,
            max_depth=2,
            min_samples_leaf=5,
            learning_rate=0.05,
            random_state=42
        )
    }

    preprocessor = build_preprocessor(numeric_features)

    fitted_models = {}
    validation_results = []

    print("\nValidation model comparison")
    print("-" * 65)

    for name, estimator in candidates.items():

        pipeline = Pipeline([
            ("preprocessor", preprocessor),
            ("model", estimator)
        ])

        pipeline.fit(X_train, y_train)

        metrics = evaluate_model(
            name,
            pipeline,
            X_validation,
            y_validation
        )

        fitted_models[name] = pipeline
        validation_results.append(metrics)

    best_result = min(
        validation_results,
        key=lambda result: result["MAE"]
    )

    best_model = fitted_models[best_result["name"]]

    print("\nSelected model:", best_result["name"])

    return best_model, best_result, validation_results


# --------------------------------------------------
# 10. MAIN TRAINING PIPELINE
# --------------------------------------------------

def main():

    print("=" * 65)
    print("KAGGLE SALES DEMAND TRAINING PIPELINE")
    print("=" * 65)

    df, source = load_data()

    df, numeric_features = prepare_data(df)

    train, validation, test = chronological_split(df)

    best_model, best_validation, validation_results = train_models(
        train,
        validation,
        numeric_features
    )

    # Evaluate the selected model on untouched test data.
    features = CATEGORICAL_FEATURES + numeric_features

    X_test = test[features]
    y_test = test[TARGET]

    print("\nFinal test evaluation")
    print("-" * 65)

    test_metrics = evaluate_model(
        best_validation["name"] + " (TEST)",
        best_model,
        X_test,
        y_test
    )

    # Compare against the historical baseline.
    baseline_test = historical_baseline(train, test)

    # Calculate test prediction bias.
    predictions = np.clip(
        best_model.predict(X_test),
        0,
        None
    )

    bias = float(np.mean(predictions - y_test.to_numpy()))

    # Save separate model artifacts.
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    model_filename = (
        f"kaggle_sales_model_{timestamp}.joblib"
    )

    model_path = ARTIFACTS_DIR / model_filename

    joblib.dump(best_model, model_path)

    report = {

        "project": "Smart Food Preparation Prediction System",

        "model_type": "Kaggle sales-demand regression",

        "prediction_target": TARGET,

        "source": source["source_name"],

        "source_url": source["source_url"],

        "license": source["license_name"],

        "is_synthetic": source["is_synthetic"],

        "source_id": SOURCE_ID,

        "total_records": int(len(df)),

        "unique_dishes": int(df["item_id"].nunique()),

        "total_quantity_sold": float(df[TARGET].sum()),

        "preparation_quantity_available": False,

        "features": {
            "categorical": CATEGORICAL_FEATURES,
            "numeric": numeric_features
        },

        "split": {
            "training_records": int(len(train)),
            "validation_records": int(len(validation)),
            "testing_records": int(len(test))
        },

        "best_model": best_validation["name"],

        "validation_results": validation_results,

        "test_results": {
            "model": test_metrics,
            "historical_baseline": baseline_test,
            "prediction_bias": round(bias, 4)
        },

        "model_file": model_filename,

        "created_at": datetime.now().isoformat()
    }

    report_path = (
        REPORTS_DIR / f"kaggle_sales_report_{timestamp}.json"
    )

    with open(report_path, "w", encoding="utf-8") as file:
        json.dump(report, file, indent=4)

    # Separate latest pointer: never touches ml/artifacts/latest.json.
    latest_path = ARTIFACTS_DIR / "latest_kaggle.json"

    with open(latest_path, "w", encoding="utf-8") as file:
        json.dump({
            "model_file": model_filename,
            "report_file": str(report_path.relative_to(BASE_DIR)),
            "model_type": "sales_demand",
            "created_at": datetime.now().isoformat()
        }, file, indent=4)

    print("\n" + "=" * 65)
    print("KAGGLE TRAINING COMPLETED")
    print("=" * 65)

    print("Selected model:", best_validation["name"])
    print("Test MAE:", test_metrics["MAE"])
    print("Test RMSE:", test_metrics["RMSE"])
    print("Test R2:", test_metrics["R2"])
    print("Test bias:", round(bias, 4))

    print("\nModel saved:", model_path)
    print("Evaluation report saved:", report_path)

    print("\nExisting operational model was not modified.")


if __name__ == "__main__":
    main()
