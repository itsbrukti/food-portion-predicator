
"""
Import processed Kaggle Restaurant 3 data into PostgreSQL.

This importer creates separate external dataset tables.
It does NOT modify the operational restaurant/menu/service tables.
"""

import csv
import json
import os
from pathlib import Path
from datetime import date

from dotenv import load_dotenv
from sqlalchemy import create_engine, text


# --------------------------------------------------
# PROJECT PATHS AND DATABASE CONFIGURATION
# --------------------------------------------------

ROOT = Path(__file__).resolve().parents[2]

CSV_PATH = (
    ROOT
    / "ml"
    / "data"
    / "public_kaggle"
    / "processed"
    / "kaggle_restaurant_3_training_25_columns.csv"
)

load_dotenv(ROOT / ".env")
load_dotenv(ROOT / "backend" / ".env")

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing from the project-root .env file")

SOURCE_KEY = "kaggle_restaurant_sales_report_2024_2025_restaurant_3"

SOURCE_URL = (
    "https://www.kaggle.com/datasets/"
    "alexandchen/restaurant-sales-report-2024-2025"
)


# --------------------------------------------------
# CONVERSION FUNCTIONS
# --------------------------------------------------

def to_bool(value):
    if value is None or value.strip() == "":
        return None
    return value.strip().lower() in ("true", "1", "yes")


def to_int(value):
    if value is None or value.strip() == "":
        return None
    return int(float(value))


def to_float(value):
    if value is None or value.strip() == "":
        return None
    return float(value)


def to_date(value):
    return date.fromisoformat(value)


# --------------------------------------------------
# CREATE EXTERNAL DATASET TABLES
# --------------------------------------------------

def create_external_tables(conn):

    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS external_dataset_sources (
            id BIGSERIAL PRIMARY KEY,
            source_key VARCHAR(160) UNIQUE NOT NULL,
            source_name VARCHAR(250) NOT NULL,
            source_url TEXT,
            license_name VARCHAR(100),
            is_synthetic BOOLEAN NOT NULL DEFAULT TRUE,
            source_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW()
        )
    """))

    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS external_dataset_items (
            id BIGSERIAL PRIMARY KEY,
            source_id BIGINT NOT NULL
                REFERENCES external_dataset_sources(id) ON DELETE CASCADE,
            restaurant_source_id INTEGER NOT NULL,
            item_code VARCHAR(40) NOT NULL,
            item_name VARCHAR(200) NOT NULL,
            category VARCHAR(80) NOT NULL,
            unit VARCHAR(30) NOT NULL,
            UNIQUE (source_id, restaurant_source_id, item_code)
        )
    """))

    conn.execute(text("""
        CREATE TABLE IF NOT EXISTS external_dataset_sales_records (
            id BIGSERIAL PRIMARY KEY,
            source_id BIGINT NOT NULL
                REFERENCES external_dataset_sources(id) ON DELETE CASCADE,
            restaurant_source_id INTEGER NOT NULL,
            item_id BIGINT NOT NULL
                REFERENCES external_dataset_items(id) ON DELETE CASCADE,

            service_date DATE NOT NULL,
            service_period VARCHAR(30) NOT NULL,

            day_of_week VARCHAR(15),
            day_of_week_num SMALLINT,
            month SMALLINT,
            is_weekend BOOLEAN,
            is_holiday BOOLEAN,
            holiday_name VARCHAR(150),
            is_fasting_day BOOLEAN,
            special_event VARCHAR(200),

            temperature_forecast_c DOUBLE PRECISION,
            weather_condition VARCHAR(50),
            precipitation_mm DOUBLE PRECISION,

            quantity_prepared DOUBLE PRECISION,
            quantity_sold DOUBLE PRECISION NOT NULL,
            sold_out_flag BOOLEAN,

            lag_1_sales DOUBLE PRECISION,
            lag_7_sales DOUBLE PRECISION,
            same_weekday_last_week DOUBLE PRECISION,
            rolling_7_service_avg DOUBLE PRECISION,
            rolling_14_service_avg DOUBLE PRECISION,

            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW(),

            UNIQUE (
                source_id,
                restaurant_source_id,
                item_id,
                service_date,
                service_period
            )
        )
    """))


# --------------------------------------------------
# MAIN IMPORT PROCESS
# --------------------------------------------------

def main():

    print("=" * 60)
    print("KAGGLE DATASET POSTGRESQL IMPORT")
    print("=" * 60)

    if not CSV_PATH.exists():
        raise FileNotFoundError(
            f"Processed Kaggle CSV not found:\n{CSV_PATH}"
        )

    with CSV_PATH.open(
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as file:

        reader = csv.DictReader(file)
        rows = list(reader)

    print(f"CSV records found: {len(rows)}")

    if len(rows) != 208:
        raise ValueError(
            f"Expected 208 records, but found {len(rows)}"
        )

    unique_items = {
        row["item_id"]: row
        for row in rows
    }

    if len(unique_items) != 9:
        raise ValueError(
            f"Expected 9 dishes, found {len(unique_items)}"
        )

    total_sales = sum(
        to_float(row["quantity_sold"])
        for row in rows
    )

    engine = create_engine(
        DATABASE_URL,
        pool_pre_ping=True
    )

    try:

        with engine.begin() as conn:

            # Create only the external dataset tables.
            create_external_tables(conn)

            # Register dataset source.
            source_id = conn.execute(text("""
                INSERT INTO external_dataset_sources (
                    source_key,
                    source_name,
                    source_url,
                    license_name,
                    is_synthetic,
                    source_metadata
                )
                VALUES (
                    :source_key,
                    :source_name,
                    :source_url,
                    'CC BY-SA 4.0',
                    TRUE,
                    CAST(:metadata AS JSONB)
                )
                ON CONFLICT (source_key)
                DO UPDATE SET
                    source_name = EXCLUDED.source_name,
                    source_url = EXCLUDED.source_url,
                    source_metadata = EXCLUDED.source_metadata,
                    updated_at = NOW()
                RETURNING id
            """), {
                "source_key": SOURCE_KEY,
                "source_name": "Restaurant Sales Report 2024-2025",
                "source_url": SOURCE_URL,
                "metadata": json.dumps({
                    "source_restaurant_id": 3,
                    "records": 208,
                    "unique_dishes": 9,
                    "total_quantity_sold": total_sales,
                    "is_synthetic": True,
                    "date_range": [
                        "2024-01-01",
                        "2025-01-01"
                    ],
                    "preprocessing_file": str(
                        CSV_PATH.relative_to(ROOT)
                    )
                })
            }).scalar_one()

            print(f"Dataset source ID: {source_id}")

            # Insert or update the nine mapped dishes.
            item_ids = {}

            for code, row in unique_items.items():

                item_id = conn.execute(text("""
                    INSERT INTO external_dataset_items (
                        source_id,
                        restaurant_source_id,
                        item_code,
                        item_name,
                        category,
                        unit
                    )
                    VALUES (
                        :source_id,
                        3,
                        :code,
                        :name,
                        :category,
                        :unit
                    )
                    ON CONFLICT (
                        source_id,
                        restaurant_source_id,
                        item_code
                    )
                    DO UPDATE SET
                        item_name = EXCLUDED.item_name,
                        category = EXCLUDED.category,
                        unit = EXCLUDED.unit
                    RETURNING id
                """), {
                    "source_id": source_id,
                    "code": code,
                    "name": row["item_name"],
                    "category": row["category"],
                    "unit": row["unit"]
                }).scalar_one()

                item_ids[code] = item_id

            # Insert or update sales records.
            sales_sql = text("""
                INSERT INTO external_dataset_sales_records (
                    source_id,
                    restaurant_source_id,
                    item_id,
                    service_date,
                    service_period,
                    day_of_week,
                    day_of_week_num,
                    month,
                    is_weekend,
                    is_holiday,
                    holiday_name,
                    is_fasting_day,
                    special_event,
                    temperature_forecast_c,
                    weather_condition,
                    precipitation_mm,
                    quantity_prepared,
                    quantity_sold,
                    sold_out_flag,
                    lag_1_sales,
                    lag_7_sales,
                    same_weekday_last_week,
                    rolling_7_service_avg,
                    rolling_14_service_avg
                )
                VALUES (
                    :source_id,
                    3,
                    :item_id,
                    :service_date,
                    :service_period,
                    :day_of_week,
                    :day_of_week_num,
                    :month,
                    :is_weekend,
                    :is_holiday,
                    :holiday_name,
                    :is_fasting_day,
                    :special_event,
                    :temperature_forecast_c,
                    :weather_condition,
                    :precipitation_mm,
                    :quantity_prepared,
                    :quantity_sold,
                    :sold_out_flag,
                    :lag_1_sales,
                    :lag_7_sales,
                    :same_weekday_last_week,
                    :rolling_7_service_avg,
                    :rolling_14_service_avg
                )
                ON CONFLICT (
                    source_id,
                    restaurant_source_id,
                    item_id,
                    service_date,
                    service_period
                )
                DO UPDATE SET
                    day_of_week = EXCLUDED.day_of_week,
                    day_of_week_num = EXCLUDED.day_of_week_num,
                    month = EXCLUDED.month,
                    is_weekend = EXCLUDED.is_weekend,
                    is_holiday = EXCLUDED.is_holiday,
                    holiday_name = EXCLUDED.holiday_name,
                    is_fasting_day = EXCLUDED.is_fasting_day,
                    special_event = EXCLUDED.special_event,
                    temperature_forecast_c = EXCLUDED.temperature_forecast_c,
                    weather_condition = EXCLUDED.weather_condition,
                    precipitation_mm = EXCLUDED.precipitation_mm,
                    quantity_prepared = EXCLUDED.quantity_prepared,
                    quantity_sold = EXCLUDED.quantity_sold,
                    sold_out_flag = EXCLUDED.sold_out_flag,
                    lag_1_sales = EXCLUDED.lag_1_sales,
                    lag_7_sales = EXCLUDED.lag_7_sales,
                    same_weekday_last_week = EXCLUDED.same_weekday_last_week,
                    rolling_7_service_avg = EXCLUDED.rolling_7_service_avg,
                    rolling_14_service_avg = EXCLUDED.rolling_14_service_avg,
                    updated_at = NOW()
            """)

            for row in rows:

                conn.execute(sales_sql, {
                    "source_id": source_id,
                    "item_id": item_ids[row["item_id"]],
                    "service_date": to_date(row["service_date"]),
                    "service_period": row["service_period"],
                    "day_of_week": row["day_of_week"] or None,
                    "day_of_week_num": to_int(row["day_of_week_num"]),
                    "month": to_int(row["month"]),
                    "is_weekend": to_bool(row["is_weekend"]),
                    "is_holiday": to_bool(row["is_holiday"]),
                    "holiday_name": row["holiday_name"] or None,
                    "is_fasting_day": to_bool(row["is_fasting_day"]),
                    "special_event": row["special_event"] or None,
                    "temperature_forecast_c": to_float(
                        row["temperature_forecast_c"]
                    ),
                    "weather_condition": row["weather_condition"] or None,
                    "precipitation_mm": to_float(
                        row["precipitation_mm"]
                    ),
                    "quantity_prepared": to_float(
                        row["quantity_prepared"]
                    ),
                    "quantity_sold": to_float(row["quantity_sold"]),
                    "sold_out_flag": to_bool(row["sold_out_flag"]),
                    "lag_1_sales": to_float(row["lag_1_sales"]),
                    "lag_7_sales": to_float(row["lag_7_sales"]),
                    "same_weekday_last_week": to_float(
                        row["same_weekday_last_week"]
                    ),
                    "rolling_7_service_avg": to_float(
                        row["rolling_7_service_avg"]
                    ),
                    "rolling_14_service_avg": to_float(
                        row["rolling_14_service_avg"]
                    )
                })

            imported_count = conn.execute(text("""
                SELECT COUNT(*)
                FROM external_dataset_sales_records
                WHERE source_id = :source_id
            """), {
                "source_id": source_id
            }).scalar_one()

        print("\nIMPORT COMPLETED SUCCESSFULLY")
        print("-" * 40)
        print(f"Dataset source ID: {source_id}")
        print(f"Unique dishes: {len(item_ids)}")
        print(f"Imported CSV records: {len(rows)}")
        print(f"Records in PostgreSQL: {imported_count}")
        print(f"Total quantity sold: {total_sales:.0f}")
        print("\nOriginal operational tables were not modified.")
        print("Missing values were preserved as NULL.")

    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
