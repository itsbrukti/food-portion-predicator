# Continuous learning from actual restaurant sales

## End-to-end workflow

1. The administrator selects a completed prediction and enters actual quantities sold. Preparation quantities are not required.
2. The backend stores each new actual-sale row in PostgreSQL `daily_item_records`, with `sold_qty` as the observed value and a link to the corresponding `prediction_item_id`.
3. Existing sales are never overwritten. A repeated submission is safe; if an older saved sale has no prediction link, the backend can add the link without changing its actual sold quantity.
4. After at least one new actual-sale row is committed (or an older verified row is linked), the backend queues automatic retraining.
5. The training process loads the processed Kaggle Restaurant 3 dataset and appends every verified actual-sale row. Operational target values come only from `daily_item_records.sold_qty`. Predicted demand and recommended preparation quantities are never used as training targets.
6. The model is fitted on the full combined dataset after every successful actual-sales save. There is no 20-record threshold or 10-record waiting interval.
7. The complete combined training dataset is saved to `ml/data/continuous_learning/combined_training_dataset_latest.csv`; operational actual-sale rows are also saved separately to `ml/data/continuous_learning/actual_sales_training_rows_latest.csv`.
8. A new versioned model artifact and metadata are written. The active model pointer `ml/artifacts/latest.json` is updated only after fitting and writing the artifact succeed. If training fails, the previous model pointer remains active.
9. A JSON training report is written under `ml/reports/retraining/`, and the ML Model dashboard displays the latest status and training history.

## What is and is not training data

- **Included:** processed Kaggle training rows and saved verified actual-sales rows.
- **Operational target:** actual `sold_qty` entered by the administrator.
- **Not used as target:** model `predicted_demand`, `recommended_qty`, or any other generated prediction.
- **Preparation quantity:** remains `NULL` for this actual-sales-only workflow because the administrator records sales, not prepared portions.
- **Sold-out flag:** retained with the actual-sales row. The saved actual sold quantity remains the target value.
- **Duplicate save:** does not overwrite an existing actual sold quantity or create duplicate records.

## Run and verify

Start the backend from the project root:

```powershell
python -m uvicorn backend.app.main:app --reload
```

Start the frontend in a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

After the service date has arrived, open **Record Actual Sales**, select its saved prediction, enter actual sold quantities for one or more foods, and save. The page should confirm how many new rows were saved and that training was queued. The ML Model page should change to `Running` and then `New model deployed` or `Failed`.

After successful training, check these files:

- `ml/data/continuous_learning/actual_sales_training_rows_latest.csv`
- `ml/data/continuous_learning/combined_training_dataset_latest.csv`
- `ml/artifacts/latest.json`
- `ml/reports/retraining/retraining_*.json`

The report includes `predicted_values_used_as_targets: false`. The combined CSV should contain the original Kaggle rows plus the accumulated actual-sales rows.

## Important limitations

The model is refitted after each successful save, but training a model does not guarantee that its predictions are accurate. The Kaggle source is synthetic and should be treated as bootstrap data. Model performance must continue to be evaluated against representative restaurant sales as they accumulate. The application retains the previous deployed model if a training run fails.
