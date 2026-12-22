# Continuous-learning behavior update

- Removed the former 20-record initial threshold and 10-record retraining interval.
- Every successful save of new actual-sales rows queues automatic retraining.
- Each retraining run combines the processed Kaggle dataset with all verified actual-sales rows.
- The operational target is exclusively the actual `daily_item_records.sold_qty`; predicted demand and recommended quantities are never used as training targets.
- The model is refitted using the complete combined dataset after every successful actual-sales save.
- Versioned model artifacts are written before `ml/artifacts/latest.json` is atomically updated. The previous model remains active if training fails.
- Service-record entry now supports saving only the foods the user has entered, instead of forcing every predicted food into one submission.
- Duplicate submissions do not overwrite existing sold quantities. Older unlinked actual-sales rows can be linked to their matching prediction without changing the sold quantity.
- Future-dated predictions are disabled in the actual-sales UI; sales can be recorded only after the service date arrives.
- Saved actual-sale records remain in PostgreSQL and are exported to the separate actual-sales training CSV and the combined Kaggle-plus-actual training snapshot.
