"""Operational model status and continuous-learning history."""

import json
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..database import get_db
from ..models.db_models import User
from ..services.auth_service import get_current_user
from ..services.automatic_retraining import (
    BASE_DIR, get_actual_sales_record_count, read_state,
)

router = APIRouter(prefix="/api/model", tags=["model"])
ARTIFACTS_DIR = BASE_DIR / "ml" / "artifacts"
LATEST_FILE = ARTIFACTS_DIR / "latest.json"
KAGGLE_LATEST_FILE = ARTIFACTS_DIR / "kaggle" / "latest_kaggle.json"
REPORTS_DIR = BASE_DIR / "ml" / "reports" / "retraining"


def read_json_file(path):
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, json.JSONDecodeError, TypeError):
        return {}


def _model_details(pointer):
    if not pointer:
        return {"status": "not_trained"}
    if pointer.get("model_file"):
        kaggle_artifact = ARTIFACTS_DIR / "kaggle" / pointer["model_file"]
        report_path = BASE_DIR / str(pointer.get("report_file", "")).replace("\\", "/")
        report = read_json_file(report_path)
        validation_rows = report.get("validation_results", [])
        best_name = report.get("best_model")
        best_metrics = next((row for row in validation_rows if row.get("name") == best_name), {})
        test_metrics = report.get("test_results", {}).get("model", {})
        return {
            "status": "deployed" if kaggle_artifact.is_file() else "artifact_missing",
            "version": pointer.get("created_at"),
            "algorithm": best_name or "Kaggle experiment",
            "trained_at": pointer.get("created_at"),
            "dataset_rows": report.get("total_records"),
            "validation_metrics": best_metrics,
            "test_metrics": test_metrics,
            "artifact_exists": kaggle_artifact.is_file(),
            "dataset_source": report.get("source"),
            "actual_sales_rows": 0,
            "kaggle_rows": report.get("total_records"),
            "baseline_test_metrics": report.get("test_results", {}).get("historical_baseline", {}),
            "per_item_test_error_analysis": {},
            "robustness_analysis": {},
            "overall_test_bias": None,
        }
    metadata = read_json_file(ARTIFACTS_DIR / str(pointer.get("meta", "")))
    artifact_path = ARTIFACTS_DIR / str(pointer.get("path", ""))
    return {
        "status": "deployed" if artifact_path.is_file() else "artifact_missing",
        "version": pointer.get("version") or metadata.get("version"),
        "algorithm": metadata.get("algorithm"),
        "trained_at": metadata.get("trained_at"),
        "dataset_rows": metadata.get("dataset_rows"),
        "validation_metrics": metadata.get("validation_metrics", {}),
        "test_metrics": metadata.get("test_metrics", {}),
        "artifact_exists": artifact_path.is_file(),
        "dataset_source": metadata.get("dataset_source"),
        "actual_sales_rows": metadata.get("actual_sales_rows", 0),
        "kaggle_rows": metadata.get("kaggle_rows"),
        "baseline_test_metrics": metadata.get("baseline_test_metrics", {}),
        "per_item_test_error_analysis": metadata.get("per_item_test_error_analysis", {}),
        "robustness_analysis": metadata.get("robustness_analysis", {}),
        "overall_test_bias": metadata.get("overall_test_bias"),
    }


def _training_history():
    if not REPORTS_DIR.exists():
        return []
    history = []
    for path in sorted(REPORTS_DIR.glob("retraining_*.json"), reverse=True)[:15]:
        report = read_json_file(path)
        if report:
            history.append({
                "file": path.name,
                "run_at": report.get("run_at"),
                "status": report.get("status", "unknown"),
                "actual_sales_rows": report.get("actual_sales_rows_total", report.get("actual_sales_rows_training", report.get("eligible_actual_sales_rows"))),
                "training_dataset_rows": report.get("training_dataset_rows"),
                "current_model_holdout_mae": report.get("current_model_holdout_mae"),
                "candidate_holdout_mae": report.get("candidate_holdout_mae"),
                "deployed_version": report.get("deployed_version"),
                "message": report.get("message"),
            })
    return history


@router.get("/status")
def get_model_status(
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    actual_sales_count = get_actual_sales_record_count(db)
    sales_summary = db.execute(text("""
        SELECT COUNT(*) AS total_sales_records,
               COUNT(*) FILTER (
                   WHERE d.is_verified = TRUE
                                AND d.sold_qty IS NOT NULL
                     AND d.sold_qty >= 0
                     AND d.service_date <= CURRENT_DATE
                     AND m.restaurant_id = d.restaurant_id
               ) AS actual_sales_training_records
        FROM daily_item_records d
        JOIN menu_items m ON m.id = d.item_id
    """)).mappings().one()
    state = read_state()
    if not state:
        state = {
            "status": "waiting_for_data" if actual_sales_count == 0 else "ready_to_train",
            "message": "Save an actual-sales record to start automatic model training." if actual_sales_count == 0 else "Actual sales are available for training.",
        }
    pointer = read_json_file(LATEST_FILE)
    model = _model_details(pointer)
    validation = model.get("validation_metrics", {})
    testing = model.get("test_metrics", {})
    kaggle_pointer = read_json_file(KAGGLE_LATEST_FILE)
    kaggle_model = _model_details(kaggle_pointer) if kaggle_pointer else {"status": "not_trained"}

    return {
        "status": model.get("status", "not_trained"),
        "version": model.get("version"),
        "algorithm": model.get("algorithm"),
        "trained_at": model.get("trained_at"),
        "dataset_rows": model.get("dataset_rows"),
        "dataset_source": model.get("dataset_source"),
        "actual_sales_rows": model.get("actual_sales_rows", 0),
        "validation_mae": validation.get("MAE"),
        "validation_rmse": validation.get("RMSE"),
        "test_mae": testing.get("MAE"),
        "test_rmse": testing.get("RMSE"),
        "baseline_test_mae": model.get("baseline_test_metrics", {}).get("MAE"),
        "overall_test_bias": model.get("overall_test_bias"),
        "per_item_test_error_analysis": model.get("per_item_test_error_analysis", {}),
        "robustness_analysis": model.get("robustness_analysis", {}),
        "artifact_exists": model.get("artifact_exists", False),
        "sales_record_summary": {
            "total_sales_records": int(sales_summary["total_sales_records"] or 0),
            "actual_sales_training_records": int(sales_summary["actual_sales_training_records"] or 0),
            "predicted_values_used_for_training": False,
            "actual_sales_snapshot": state.get("actual_sales_snapshot", "ml/data/continuous_learning/actual_sales_latest.csv"),
        },
        "training_progress": {
            "actual_sales_records": actual_sales_count,
            "required_records": 0,
            "remaining_records": 0,
            "progress_percent": 100,
            "records_until_next_attempt": 0,
        },
        "automatic_retraining": {
            "status": state.get("status", "waiting_for_data"),
            "message": state.get("message"),
            "actual_sales_records": state.get("actual_sales_records", actual_sales_count),
            "started_at": state.get("started_at"),
            "finished_at": state.get("finished_at"),
            "return_code": state.get("return_code"),
            "stdout": state.get("stdout", ""),
            "stderr": state.get("stderr", ""),
            "training_trigger": "every_successful_actual_sales_save",
        },
        "kaggle_model": kaggle_model,
        "training_history": _training_history(),
    }
