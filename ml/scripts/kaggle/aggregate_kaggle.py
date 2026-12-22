import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]

INPUT = ROOT / "ml/data/public_kaggle/processed/kaggle_cleaned_record_level.csv"
OUTPUT = ROOT / "ml/data/public_kaggle/processed/kaggle_daily_aggregated.csv"
REPORT = ROOT / "ml/reports/kaggle_preprocessing/kaggle_aggregation_report.json"

df = pd.read_csv(INPUT)

keys = [
    "date",
    "restaurant_id",
    "menu_item_name",
    "meal_type"
]

weather_types = ["Sunny", "Cloudy", "Rainy"]

rows = []

def weighted_price(group, column, total_quantity):
    if total_quantity > 0:
        return float(
            (group[column] * group["quantity_sold"]).sum()
            / total_quantity
        )
    return float(group[column].mean())

for key, group in df.groupby(keys, sort=True, dropna=False):

    first = group.iloc[0]
    total_quantity = int(group["quantity_sold"].sum())
    record_count = len(group)

    row = {
        "date": key[0],
        "restaurant_id": key[1],
        "menu_item_name": key[2],
        "meal_type": key[3],

        "restaurant_type": first["restaurant_type"],
        "key_ingredients_tags": first["key_ingredients_tags"],
        "typical_ingredient_cost": float(first["typical_ingredient_cost"]),

        "quantity_sold": total_quantity,

        "actual_selling_price": weighted_price(
            group, "actual_selling_price", total_quantity
        ),

        "observed_market_price": weighted_price(
            group, "observed_market_price", total_quantity
        ),

        "price_used_unweighted_fallback": total_quantity == 0,
        "source_record_count": record_count,

        "day_of_week": first["day_of_week"],
        "day_of_week_num": int(first["day_of_week_num"]),
        "month": int(first["month"]),
        "year": int(first["year"]),
        "day_of_month": int(first["day_of_month"]),
        "is_weekend": bool(first["is_weekend"]),
        "food_id": int(first["food_id"]),
        "ingredient_tag_count": int(first["ingredient_tag_count"])
    }

    # Preserve the number and proportion of each weather observation.
    for weather in weather_types:
        count = int((group["weather_condition"] == weather).sum())
        row[f"weather_{weather.lower()}_count"] = count
        row[f"weather_{weather.lower()}_share"] = count / record_count

    row["weather_observation_count"] = record_count
    row["weather_distinct_count"] = int(
        group["weather_condition"].nunique()
    )

    # Preserve promotion information.
    promotion_count = int(group["has_promotion"].sum())
    row["promotion_observation_count"] = promotion_count
    row["promotion_share"] = promotion_count / record_count
    row["any_promotion"] = promotion_count > 0

    # Preserve special-event information.
    event_count = int(group["special_event"].sum())
    row["event_observation_count"] = event_count
    row["event_share"] = event_count / record_count
    row["any_special_event"] = event_count > 0

    rows.append(row)

result = pd.DataFrame(rows)

# Recalculate the high-sales flag at the aggregated level.
q1 = result["quantity_sold"].quantile(0.25)
q3 = result["quantity_sold"].quantile(0.75)
upper_limit = q3 + 1.5 * (q3 - q1)

result["high_sales_flag"] = result["quantity_sold"] > upper_limit

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
REPORT.parent.mkdir(parents=True, exist_ok=True)

result.to_csv(OUTPUT, index=False)

report = {
    "input_file": str(INPUT.relative_to(ROOT)),
    "output_file": str(OUTPUT.relative_to(ROOT)),
    "aggregation_keys": keys,
    "original_rows": int(len(df)),
    "aggregated_rows": int(len(result)),
    "groups_reduced": int(len(df) - len(result)),
    "zero_sales_groups": int((result["quantity_sold"] == 0).sum()),
    "positive_sales_groups": int((result["quantity_sold"] > 0).sum()),
    "groups_using_unweighted_price_fallback": int(
        result["price_used_unweighted_fallback"].sum()
    ),
    "high_sales_groups_flagged": int(result["high_sales_flag"].sum()),
    "aggregation_assumption": (
        "Repeated records within the same date, restaurant, menu item "
        "and meal period are treated as separate sales observations. "
        "Their quantities are summed. This assumption requires source "
        "semantics confirmation."
    ),
    "original_cleaned_dataset_modified": False,
    "existing_ethiopian_training_dataset_modified": False,
    "existing_model_integrated": False
}

with open(REPORT, "w", encoding="utf-8") as file:
    json.dump(report, file, indent=4)

print("AGGREGATION COMPLETED")
print("Original rows:", len(df))
print("Aggregated rows:", len(result))
print("Rows combined:", len(df) - len(result))
print("Zero-sales groups:", report["zero_sales_groups"])
print("Groups using unweighted price fallback:",
      report["groups_using_unweighted_price_fallback"])
print("High-sales groups flagged:", report["high_sales_groups_flagged"])

print("\nOUTPUT FILES")
print(OUTPUT)
print(REPORT)
