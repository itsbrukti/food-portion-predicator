# Continuous learning from actual restaurant sales

## What is implemented

1. The initial operational model is trained from the processed Kaggle Restaurant 3 CSV using `python -m ml.src.train_pipeline` (the operational feature schema used by the API). The Kaggle-specific experiment trainer remains available at `ml/scripts/kaggle/train_kaggle_sales_model.py`.
2. Actual sold quantities are stored in PostgreSQL `daily_item_records`.
3. `backend/app/api/service_records.py` requires a completed prediction and stores its exact `prediction_item_id` on every service record.
4. Verified, non-sold-out prediction-linked records accumulate in PostgreSQL.
5. `ml/scripts/kaggle/retrain_with_actual_sales.py` combines the original processed Kaggle rows with eligible historical operational sales.
6. Run retraining periodically using Windows Task Scheduler and `ml/scripts/kaggle/run_retraining.ps1`.
7. Candidate and currently deployed model are evaluated on the same chronological holdout of actual restaurant sales.
8. Candidate is deployed only when its MAE is strictly lower. Rejected candidates leave `ml/artifacts/latest.json` unchanged. Every run writes a JSON report under `ml/reports/retraining/`.

## Important safeguards

- At least 20 eligible actual records are required; the latest chronological 20% are held out for evaluation.
- Only verified records linked to a prediction and not marked sold-out are eligible. Sold-out observations are censored demand and are excluded from retraining.
- Existing database records are not deleted or rewritten.
- Retraining does not run on every save. It is an explicit scheduled operation.
- The active model pointer is `ml/artifacts/latest.json`; the API notices pointer changes and reloads the approved artifact.
- Model artifacts and reports are local files, while actual sales and their prediction links remain in PostgreSQL.

## Initial training

From the project root, with `.env` configured and the processed Kaggle CSV present:

```powershell
python -m ml.src.train_pipeline
```

This creates `ml/artifacts/model_<version>.joblib`, matching metadata, and updates `ml/artifacts/latest.json`.

## Run a controlled retraining check

From the project root:

```powershell
python -m ml.scripts.kaggle.retrain_with_actual_sales
```

If there are too few records, it exits without changing the active model. If the candidate does not beat the existing model, the existing model remains active.

## Schedule periodic runs on Windows

Use Task Scheduler to run weekly (or another suitable interval):

- Program: `powershell.exe`
- Arguments: `-NoProfile -ExecutionPolicy Bypass -File "C:\path\to\food_portion_upgrade\ml\scripts\kaggle\run_retraining.ps1"`
- Start in: `C:\path\to\food_portion_upgrade`

Replace the example path with the actual extracted project path. The computer must be on, PostgreSQL running, and the project's `.env` configured.

## Limitations to explain honestly

A model cannot be assumed to improve just because new sales are added. With fewer than 20 eligible actual records, no candidate is deployed. The Kaggle source is synthetic as identified in the dataset metadata, so it is a bootstrap dataset rather than proof of real-world restaurant performance. Meaningful restaurant-specific learning requires enough verified operational history across dates and foods.
