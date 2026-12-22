# Stabilization update notes

## Actual-sales recording and automatic training

- Actual sales are saved in PostgreSQL `daily_item_records`; `sold_qty` is the operational training target and `prepared_qty` remains `NULL`.
- Every newly committed actual-sale row for a completed service date triggers automatic retraining. Future-dated entries are rejected by the API and excluded from training. There is no minimum-record threshold or delayed 10-record interval.
- Each training run uses the processed Kaggle dataset plus all verified actual-sales rows. Prediction outputs and recommended quantities are never used as training targets.
- The actual-sales training rows are saved separately to `ml/data/continuous_learning/actual_sales_training_rows_latest.csv`; the full combined training set is saved to `ml/data/continuous_learning/combined_training_dataset_latest.csv`.
- Model artifacts are versioned. The active pointer is updated only after model fitting and artifact writing succeed; failed training leaves the previous model active.
- Service-record submissions can be partial. Existing actual sold quantities are never overwritten; repeated submissions are idempotent. Older unlinked rows can be linked to the matching prediction without changing their sold quantity.
- Future prediction dates are disabled in the actual-sales page and rejected by the API until the service date arrives.
- Weekend features use Saturday and Sunday (`weekday >= 5`).

## Verification performed for this package

- Python source compilation completed successfully (`python -m compileall -q backend ml`).
- Frontend JavaScript/JSX files passed TypeScript parser syntax checks. A full Vite production build could not be run because npm dependency installation timed out in this environment.
- A single-actual-sale training test fitted and deployed a model from 208 Kaggle rows plus one actual-sale row (209 combined rows), confirming there is no 20-row threshold.
- A service-record API test confirmed partial save, preservation of existing sold quantities, backfilling a missing prediction link, and safe duplicate submission behavior.
- ZIP integrity is checked after packaging.
- Live PostgreSQL integration and the full browser workflow could not be verified here because the user's database instance and credentials are not available in this environment.

## Configuration

Copy `.env.example` to `.env` and set the existing PostgreSQL connection string and administrator bootstrap settings. Do not overwrite or recreate the existing PostgreSQL database. The `.env` file is intentionally excluded from this archive.
