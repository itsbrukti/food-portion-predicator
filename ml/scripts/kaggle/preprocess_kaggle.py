
"""
Kaggle Restaurant Sales Dataset Preprocessing
Smart Food Preparation Prediction System

Source:
Restaurant Sales Report 2024-2025
https://www.kaggle.com/datasets/alexandchen/restaurant-sales-report-2024-2025

This script creates a cleaned record-level dataset.
It does not modify the original CSV or the existing Ethiopian training data.
"""

from pathlib import Path
import json
import pandas as pd


# --------------------------------------------------
# 1. PROJECT PATHS
# --------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[3]

RAW_FILE = (
    PROJECT_ROOT
    / "ml"
    / "data"
    / "public_kaggle"
    / "restaurant_sales_data.csv"
)

OUTPUT_DIR = (
    PROJECT_ROOT
    / "ml"
    / "data"
    / "public_kaggle"
    / "processed"
)

REPORT_DIR = (
    PROJECT_ROOT
    / "ml"
    / "reports"
    / "kaggle_preprocessing"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
REPORT_DIR.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------
# 2. LOAD ORIGINAL DATA
# --------------------------------------------------

print("\nSTEP 1: LOADING ORIGINAL KAGGLE DATA")

if not RAW_FILE.exists():
    raise FileNotFoundError(f"Dataset not found: {RAW_FILE}")

df = pd.read_csv(RAW_FILE)

original_rows = len(df)
original_columns = list(df.columns)

print("Original rows:", original_rows)
print("Original columns:", len(original_columns))


# --------------------------------------------------
# 3. INITIAL DATA QUALITY INSPECTION
# --------------------------------------------------

print("\nSTEP 2: INSPECTING DATA QUALITY")

missing_before = df.isnull().sum().to_dict()
exact_duplicates = int(df.duplicated().sum())

required_columns = [
    "date",
    "restaurant_id",
    "restaurant_type",
    "menu_item_name",
    "meal_type",
    "typical_ingredient_cost",
    "observed_market_price",
    "actual_selling_price",
    "quantity_sold",
    "has_promotion",
    "special_event",
    "weather_condition",
]

missing_columns = [
    column for column in required_columns
    if column not in df.columns
]

if missing_columns:
    raise ValueError(f"Missing required columns: {missing_columns}")


# --------------------------------------------------
# 4. CLEAN AND STANDARDIZE
# --------------------------------------------------

print("\nSTEP 3: CLEANING AND STANDARDIZING")

df["date"] = pd.to_datetime(
    df["date"],
    errors="coerce"
)

numeric_columns = [
    "restaurant_id",
    "typical_ingredient_cost",
    "observed_market_price",
    "actual_selling_price",
    "quantity_sold",
]

for column in numeric_columns:
    df[column] = pd.to_numeric(
        df[column],
        errors="coerce"
    )

text_columns = [
    "restaurant_type",
    "menu_item_name",
    "meal_type",
    "key_ingredients_tags",
    "weather_condition",
]

for column in text_columns:
    if column in df.columns:
        df[column] = (
            df[column]
            .astype("string")
            .str.strip()
        )

for column in ["has_promotion", "special_event"]:
    df[column] = (
        df[column]
        .astype("string")
        .str.strip()
        .str.lower()
        .map({
            "true": True,
            "false": False,
            "1": True,
            "0": False,
        })
    )


# --------------------------------------------------
# 5. VALIDATE VALUES
# --------------------------------------------------

print("\nSTEP 4: VALIDATING VALUES")

invalid_date_rows = int(df["date"].isna().sum())

invalid_numeric_rows = int(
    df[numeric_columns].isna().any(axis=1).sum()
)

negative_sales_rows = int(
    (df["quantity_sold"] < 0).sum()
)

negative_price_rows = int(
    (
        (df["typical_ingredient_cost"] < 0)
        | (df["observed_market_price"] < 0)
        | (df["actual_selling_price"] < 0)
    ).sum()
)

negative_restaurant_ids = int(
    (df["restaurant_id"] <= 0).sum()
)

invalid_boolean_rows = int(
    df[["has_promotion", "special_event"]]
    .isna()
    .any(axis=1)
    .sum()
)

# We preserve zero sales because zero is a valid observation.
zero_sales_rows = int(
    (df["quantity_sold"] == 0).sum()
)


# --------------------------------------------------
# 6. IDENTIFY INVALID RECORDS
# --------------------------------------------------

invalid_mask = (
    df["date"].isna()
    | df[numeric_columns].isna().any(axis=1)
    | (df["quantity_sold"] < 0)
    | (
        (df["typical_ingredient_cost"] < 0)
        | (df["observed_market_price"] < 0)
        | (df["actual_selling_price"] < 0)
    )
    | (df["restaurant_id"] <= 0)
    | df[["has_promotion", "special_event"]].isna().any(axis=1)
    | df[[
        "restaurant_type",
        "menu_item_name",
        "meal_type",
        "weather_condition",
    ]].isna().any(axis=1)
)

invalid_records = df[invalid_mask].copy()

invalid_records.to_csv(
    OUTPUT_DIR / "invalid_records.csv",
    index=False
)

clean = df[~invalid_mask].copy()


# --------------------------------------------------
# 7. FEATURE ENGINEERING
# --------------------------------------------------

print("\nSTEP 5: ENGINEERING FEATURES")

clean["day_of_week"] = clean["date"].dt.day_name()

clean["day_of_week_num"] = clean["date"].dt.dayofweek

clean["month"] = clean["date"].dt.month

clean["year"] = clean["date"].dt.year

clean["day_of_month"] = clean["date"].dt.day

clean["is_weekend"] = (
    clean["day_of_week_num"] >= 5
)

clean["food_id"] = (
    clean["menu_item_name"]
    .astype("category")
    .cat.codes
    + 1
)

# Preserve the original ingredients as source information.
# Do not pretend they are Ethiopian ingredient mappings.

clean["ingredient_tag_count"] = (
    clean["key_ingredients_tags"]
    .fillna("")
    .apply(
        lambda value: (
            len([
                tag for tag in value.split(",")
                if tag.strip()
            ])
        )
    )
)

# Detect records above the IQR upper limit.
# Do not automatically remove these possible high-sales observations.

q1 = clean["quantity_sold"].quantile(0.25)
q3 = clean["quantity_sold"].quantile(0.75)
iqr = q3 - q1

upper_limit = q3 + (1.5 * iqr)

clean["high_sales_flag"] = (
    clean["quantity_sold"] > upper_limit
)


# --------------------------------------------------
# 8. INVESTIGATE REPEATED BUSINESS KEYS
# --------------------------------------------------

print("\nSTEP 6: INVESTIGATING REPEATED RECORDS")

business_keys = [
    "date",
    "restaurant_id",
    "menu_item_name",
    "meal_type",
]

group_sizes = (
    clean.groupby(business_keys, dropna=False)
    .size()
)

repeated_groups = group_sizes[group_sizes > 1]

repeated_rows = clean[
    clean.duplicated(
        subset=business_keys,
        keep=False
    )
].copy()

repeated_rows.to_csv(
    OUTPUT_DIR / "repeated_business_key_records.csv",
    index=False
)


# --------------------------------------------------
# 9. EXPORT CLEANED RECORD-LEVEL DATA
# --------------------------------------------------

print("\nSTEP 7: EXPORTING PROCESSED DATA")

clean.to_csv(
    OUTPUT_DIR / "kaggle_cleaned_record_level.csv",
    index=False
)


# --------------------------------------------------
# 10. GENERATE PREPROCESSING REPORT
# --------------------------------------------------

print("\nSTEP 8: GENERATING QUALITY REPORT")

report = {
    "dataset_name": "Restaurant Sales Report 2024-2025",
    "dataset_source": (
        "https://www.kaggle.com/datasets/"
        "alexandchen/restaurant-sales-report-2024-2025"
    ),
    "dataset_note": (
        "Kaggle dataset tagged synthetic. "
        "Not verified real-world restaurant observations."
    ),
    "original_rows": int(original_rows),
    "processed_rows": int(len(clean)),
    "invalid_rows": int(len(invalid_records)),
    "original_columns": original_columns,
    "exact_duplicate_rows": exact_duplicates,
    "missing_values_before": missing_before,
    "invalid_date_rows": invalid_date_rows,
    "invalid_numeric_rows": invalid_numeric_rows,
    "negative_sales_rows": negative_sales_rows,
    "negative_price_rows": negative_price_rows,
    "invalid_restaurant_id_rows": negative_restaurant_ids,
    "invalid_boolean_rows": invalid_boolean_rows,
    "zero_sales_rows_preserved": zero_sales_rows,
    "repeated_business_key_groups": int(len(repeated_groups)),
    "rows_in_repeated_groups": int(len(repeated_rows)),
    "rows_with_high_sales_flag": int(
        clean["high_sales_flag"].sum()
    ),
    "iqr_upper_sales_limit": float(upper_limit),
    "unique_restaurants": int(
        clean["restaurant_id"].nunique()
    ),
    "unique_food_items": int(
        clean["menu_item_name"].nunique()
    ),
    "unique_meal_types": int(
        clean["meal_type"].nunique()
    ),
    "date_min": str(clean["date"].min().date()),
    "date_max": str(clean["date"].max().date()),
    "aggregation_performed": False,
    "lag_features_created": False,
    "integration_with_existing_model": False,
}

report_path = (
    REPORT_DIR / "kaggle_preprocessing_report.json"
)

with open(report_path, "w", encoding="utf-8") as file:
    json.dump(
        report,
        file,
        indent=4,
        ensure_ascii=False
    )


# --------------------------------------------------
# 11. PRINT SUMMARY
# --------------------------------------------------

print("\n" + "=" * 55)
print("KAGGLE PREPROCESSING COMPLETED")
print("=" * 55)

print("Original rows:", original_rows)
print("Processed rows:", len(clean))
print("Invalid rows:", len(invalid_records))
print("Exact duplicate rows:", exact_duplicates)
print("Repeated business-key groups:", len(repeated_groups))
print("Rows in repeated groups:", len(repeated_rows))
print("Zero sales preserved:", zero_sales_rows)
print("High sales flagged:", int(clean["high_sales_flag"].sum()))

print("\nOUTPUT FILES:")
print(OUTPUT_DIR / "kaggle_cleaned_record_level.csv")
print(OUTPUT_DIR / "invalid_records.csv")
print(OUTPUT_DIR / "repeated_business_key_records.csv")
print(report_path)

print("\nExisting Ethiopian training dataset was not modified.")
