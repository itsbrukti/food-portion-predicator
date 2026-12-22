# Kaggle Restaurant 3 database integration

## Included files
- `backend/app/models/external_dataset_models.py`: separate SQLAlchemy tables for external dataset source, dishes, and sales rows.
- `backend/app/database.py`: registers the new tables with the existing SQLAlchemy metadata.
- `backend/scripts/import_kaggle_restaurant_3.py`: idempotent importer for the processed 25-column CSV.

## Install
Extract this ZIP into your project root and allow the `backend/app/database.py` file to be replaced.
The importer expects:
`ml/data/public_kaggle/processed/kaggle_restaurant_3_training_25_columns.csv`

## Run
Open PowerShell in the `backend` folder and run:
`python scripts/import_kaggle_restaurant_3.py`

The script uses the existing `.env` / `DATABASE_URL` setting. It creates only the new external dataset tables and upserts the 208 records. It does not insert Kaggle data into operational `daily_item_records`, and does not alter the Ethiopian sales CSV or model.

Kaggle is marked synthetic in the database metadata. Missing preparation, holiday, fasting, and temperature values remain NULL.
