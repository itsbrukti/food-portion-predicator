from pathlib import Path
import pandas as pd
import numpy as np
import json

ROOT = Path("ml")
INPUT = ROOT / "data/public_kaggle/processed/kaggle_restaurant_3_mapped.csv"
OUTPUT = ROOT / "data/public_kaggle/processed"
REPORTS = ROOT / "reports/kaggle_preprocessing"

OUTPUT.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)

# Exact column order from the existing project dataset
COLUMNS = [
    "service_date", "service_period", "item_id", "item_name",
    "category", "unit", "day_of_week", "day_of_week_num",
    "month", "is_weekend", "is_holiday", "holiday_name",
    "is_fasting_day", "special_event", "temperature_forecast_c",
    "weather_condition", "precipitation_mm", "quantity_prepared",
    "quantity_sold", "sold_out_flag", "lag_1_sales", "lag_7_sales",
    "same_weekday_last_week", "rolling_7_service_avg",
    "rolling_14_service_avg"
]

df = pd.read_csv(INPUT)

required = [
    "date", "restaurant_id", "menu_item_name", "meal_type",
    "item_id", "category", "unit", "quantity_sold",
    "weather_sunny_count", "weather_cloudy_count",
    "weather_rainy_count"
]

missing_columns = [c for c in required if c not in df.columns]
if missing_columns:
    raise ValueError(f"Missing required input columns: {missing_columns}")

if set(df["restaurant_id"].unique()) != {3}:
    raise ValueError("Input must contain only Restaurant 3.")

df["date"] = pd.to_datetime(df["date"])
df["quantity_sold"] = pd.to_numeric(df["quantity_sold"], errors="raise")

# Convert source fields into the project's names
df = df.rename(columns={
    "date": "service_date",
    "meal_type": "service_period",
    "menu_item_name": "item_name"
})

df["day_of_week"] = df["service_date"].dt.day_name()
df["day_of_week_num"] = df["service_date"].dt.weekday
df["month"] = df["service_date"].dt.month

# Match the existing generator: Friday, Saturday, Sunday
df["is_weekend"] = df["day_of_week_num"] >= 4

# Kaggle does not provide these facts.
df["is_holiday"] = pd.Series(pd.NA, index=df.index, dtype="boolean")
df["holiday_name"] = pd.NA
df["is_fasting_day"] = pd.Series(pd.NA, index=df.index, dtype="boolean")
df["temperature_forecast_c"] = np.nan
df["precipitation_mm"] = np.nan
df["quantity_prepared"] = np.nan
df["sold_out_flag"] = pd.Series(pd.NA, index=df.index, dtype="boolean")

# Preserve the existence of special events, without inventing event names.
df["special_event"] = np.where(
    df["any_special_event"].fillna(False).astype(bool),
    "Special Event",
    None
)

# Select the most frequently observed weather condition.
# Rainy is retained as Rainy; its intensity is not available.
weather_columns = {
    "Sunny": "weather_sunny_count",
    "Cloudy": "weather_cloudy_count",
    "Rainy": "weather_rainy_count"
}

weather_counts = pd.DataFrame({
    name: df[column].fillna(0)
    for name, column in weather_columns.items()
})

df["weather_condition"] = weather_counts.idxmax(axis=1)
no_weather = weather_counts.sum(axis=1) == 0
df.loc[no_weather, "weather_condition"] = pd.NA

# Sort by date and separate each dish's meal-period history.
df = df.sort_values(
    ["item_id", "service_period", "service_date"]
).reset_index(drop=True)

series_keys = ["item_id", "service_period"]
groups = df.groupby(series_keys, sort=False)["quantity_sold"]

# Match the original project's previous-record calculations.
df["lag_1_sales"] = groups.shift(1)
df["lag_7_sales"] = groups.shift(7)

# The source is sparse, so match the exact calendar date 7 days earlier.
# This avoids treating a record from several weeks earlier as last week's sales.
history = {
    (row.item_id, row.service_period, row.service_date): row.quantity_sold
    for row in df[
        ["item_id", "service_period", "service_date", "quantity_sold"]
    ].itertuples(index=False)
}

df["same_weekday_last_week"] = [
    history.get(
        (item_id, period, service_date - pd.Timedelta(days=7)),
        np.nan
    )
    for item_id, period, service_date in zip(
        df["item_id"], df["service_period"], df["service_date"]
    )
]

# Match original shift(1).rolling(window, min_periods=1) logic.
df["rolling_7_service_avg"] = (
    df.groupby(series_keys, sort=False)["quantity_sold"]
    .transform(lambda x: x.shift(1).rolling(7, min_periods=1).mean())
)

df["rolling_14_service_avg"] = (
    df.groupby(series_keys, sort=False)["quantity_sold"]
    .transform(lambda x: x.shift(1).rolling(14, min_periods=1).mean())
)

# Format the date as YYYY-MM-DD and retain exactly 25 columns.
df["service_date"] = df["service_date"].dt.strftime("%Y-%m-%d")
final_df = df[COLUMNS].copy()

# Validation
assert len(final_df) == 208
assert len(final_df.columns) == 25
assert final_df.columns.tolist() == COLUMNS
assert final_df["item_id"].nunique() == 9
assert final_df["quantity_sold"].notna().all()
assert not final_df.duplicated(
    ["service_date", "item_id", "service_period"]
).any()

output_file = OUTPUT / "kaggle_restaurant_3_training_25_columns.csv"
final_df.to_csv(output_file, index=False)

# Feature availability evidence
feature_columns = [
    "lag_1_sales", "lag_7_sales", "same_weekday_last_week",
    "rolling_7_service_avg", "rolling_14_service_avg"
]

availability = {}
for column in feature_columns:
    availability[column] = {
        "available": int(final_df[column].notna().sum()),
        "missing": int(final_df[column].isna().sum())
    }

report = {
    "restaurant_id": 3,
    "source_records": 208,
    "final_records": len(final_df),
    "unique_dishes": int(final_df["item_id"].nunique()),
    "columns": len(final_df.columns),
    "column_order_matches_project": True,
    "quantity_sold_total": int(final_df["quantity_sold"].sum()),
    "historical_feature_availability": availability,
    "missing_source_information": [
        "holiday information",
        "holiday names",
        "fasting-day information",
        "temperature",
        "precipitation",
        "prepared quantities",
        "sold-out status"
    ],
    "weather_mapping": "Dominant observed Sunny, Cloudy, or Rainy",
    "historical_feature_grouping": "item_id and service_period",
    "same_weekday_last_week": "Exact calendar date match, seven days earlier",
    "rolling_features": "Previous observed service records, excluding current record",
    "original_project_dataset_modified": False
}

report_file = REPORTS / "restaurant_3_final_transformation_report.json"
report_file.write_text(json.dumps(report, indent=4), encoding="utf-8")

print("FINAL KAGGLE DATASET CREATED")
print("--------------------------------")
print("Restaurant ID: 3")
print("Records:", len(final_df))
print("Columns:", len(final_df.columns))
print("Unique dishes:", final_df["item_id"].nunique())
print("Total quantity sold:", final_df["quantity_sold"].sum())

print("\nHISTORICAL FEATURE AVAILABILITY")
for name, values in availability.items():
    print(
        f"{name}: {values['available']} available, "
        f"{values['missing']} missing"
    )

print("\nVALIDATION: PASSED")
print("Exact 25-column structure: PASSED")
print("Original dataset modified: NO")

print("\nOUTPUT FILES")
print(output_file)
print(report_file)
