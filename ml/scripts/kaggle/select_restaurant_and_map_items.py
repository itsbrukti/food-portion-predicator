from pathlib import Path
import pandas as pd
import json

INPUT = Path("ml/data/public_kaggle/processed/kaggle_daily_aggregated.csv")
OUTPUT = Path("ml/data/public_kaggle/processed")
REPORTS = Path("ml/reports/kaggle_preprocessing")

OUTPUT.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)

# Approved mapping for Restaurant 3
food_mapping = {
    "Beef Rendang": ("Traditional", "portion", "KAG_TRAD_001"),
    "Cendol": ("Traditional", "glass", "KAG_TRAD_002"),
    "Nasi Lemak": ("Traditional", "portion", "KAG_TRAD_003"),
    "Chicken Chop": ("Modern", "portion", "KAG_MODN_001"),
    "Mushroom Soup": ("Modern", "portion", "KAG_MODN_002"),
    "Spaghetti Carbonara": ("Modern", "portion", "KAG_MODN_003"),
    "Iced Lemon Tea": ("Drinks", "glass", "KAG_DRNK_001"),
    "Teh Tarik": ("Drinks", "glass", "KAG_DRNK_002"),
    "Kaya Toast Set": ("Breakfast", "portion", "KAG_BREK_001"),
}

df = pd.read_csv(INPUT)

# Select only Restaurant 3
selected = df[df["restaurant_id"] == 3].copy()

if selected.empty:
    raise ValueError("Restaurant 3 was not found.")

unmapped = set(selected["menu_item_name"]) - set(food_mapping)

if unmapped:
    raise ValueError(f"Unmapped dishes: {unmapped}")

# Add item IDs, categories, and units
selected["category"] = selected["menu_item_name"].map(
    lambda x: food_mapping[x][0]
)
selected["unit"] = selected["menu_item_name"].map(
    lambda x: food_mapping[x][1]
)
selected["item_id"] = selected["menu_item_name"].map(
    lambda x: food_mapping[x][2]
)

# Create mapping table
mapping = pd.DataFrame([
    {
        "item_id": item_id,
        "item_name": dish,
        "category": category,
        "unit": unit,
        "restaurant_id": 3
    }
    for dish, (category, unit, item_id) in food_mapping.items()
    if dish in selected["menu_item_name"].values
])

# Sort records
selected = selected.sort_values(
    ["date", "menu_item_name", "meal_type"]
).reset_index(drop=True)

# Validate
assert len(selected) == 208, f"Expected 208 records, got {len(selected)}"
assert selected["menu_item_name"].nunique() == 9
assert selected["item_id"].nunique() == 9
assert selected.groupby("menu_item_name")["item_id"].nunique().max() == 1

# Save files
selected.to_csv(OUTPUT / "kaggle_restaurant_3_mapped.csv", index=False)
mapping.to_csv(OUTPUT / "kaggle_item_id_mapping.csv", index=False)

report = {
    "restaurant_id": 3,
    "records": len(selected),
    "unique_dishes": int(selected["menu_item_name"].nunique()),
    "unique_item_ids": int(selected["item_id"].nunique()),
    "validation": "PASSED",
    "original_dataset_modified": False
}

(REPORTS / "restaurant_3_mapping_report.json").write_text(
    json.dumps(report, indent=4),
    encoding="utf-8"
)

print("RESTAURANT 3 MAPPING COMPLETED")
print("Total records:", len(selected))
print("Unique dishes:", selected["menu_item_name"].nunique())
print("Unique IDs:", selected["item_id"].nunique())
print("\nITEM MAPPING:")
print(mapping.to_string(index=False))
print("\nVALIDATION: PASSED")
print("\nOUTPUT FILES:")
print(OUTPUT / "kaggle_restaurant_3_mapped.csv")
print(OUTPUT / "kaggle_item_id_mapping.csv")
print(REPORTS / "restaurant_3_mapping_report.json")
