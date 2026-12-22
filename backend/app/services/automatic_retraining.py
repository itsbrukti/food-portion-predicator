"""Train the operational model after every successful actual-sales save."""

import json
import logging
import subprocess
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text

from ..database import SessionLocal

logger = logging.getLogger(__name__)
BASE_DIR = Path(__file__).resolve().parents[3]
STATE_FILE = BASE_DIR / "ml" / "artifacts" / "automatic_retraining_state.json"
ACTUAL_SALES_FILE = BASE_DIR / "ml" / "data" / "continuous_learning" / "actual_sales_latest.csv"
RETRAIN_TIMEOUT_SECONDS = 3600
_retraining_lock = threading.Lock()
_retraining_requested = threading.Event()


def get_actual_sales_record_count(db):
    query = text("""
        SELECT COUNT(*)
        FROM daily_item_records d
        JOIN menu_items m ON m.id = d.item_id
        WHERE d.is_verified = TRUE
          AND d.sold_qty IS NOT NULL
          AND d.sold_qty >= 0
          AND d.service_date <= CURRENT_DATE
          AND m.restaurant_id = d.restaurant_id
    """)
    return int(db.execute(query).scalar_one() or 0)


def export_actual_sales_snapshot(db):
    """Export only recorded actual sales; prediction quantities are never targets."""
    query = text("""
        SELECT d.id AS source_record_id, d.restaurant_id, d.item_id,
               m.item_code, m.name AS item_name, c.name AS category, m.unit,
               d.service_date, d.service_period, d.sold_qty, d.sold_out_flag,
               d.is_verified, d.prediction_item_id
        FROM daily_item_records d
        JOIN menu_items m ON m.id = d.item_id
        JOIN menu_categories c ON c.id = m.category_id
        WHERE d.is_verified = TRUE
          AND d.sold_qty IS NOT NULL
          AND d.sold_qty >= 0
          AND d.service_date <= CURRENT_DATE
          AND m.restaurant_id = d.restaurant_id
        ORDER BY d.service_date, d.id
    """)
    rows = db.execute(query).mappings().all()
    ACTUAL_SALES_FILE.parent.mkdir(parents=True, exist_ok=True)
    import csv
    fields = ["source_record_id", "restaurant_id", "item_id", "item_code", "item_name",
              "category", "unit", "service_date", "service_period", "sold_qty",
              "sold_out_flag", "is_verified", "prediction_item_id"]
    temp = ACTUAL_SALES_FILE.with_suffix(".tmp")
    with temp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fields})
    temp.replace(ACTUAL_SALES_FILE)
    return len(rows)


def read_state():
    try:
        value = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {}
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        logger.exception("Could not read automatic retraining state")
        return {}


def write_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    temp = STATE_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    temp.replace(STATE_FILE)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _run_one_training_pass():
    db = None
    state = read_state()
    try:
        db = SessionLocal()
        actual_count = get_actual_sales_record_count(db)
        snapshot_count = export_actual_sales_snapshot(db)
        state.update({
            "status": "running",
            "message": "Training with the Kaggle dataset plus all saved actual sales. Predicted quantities are not training targets.",
            "actual_sales_records": actual_count,
            "snapshot_rows": snapshot_count,
            "actual_sales_snapshot": str(ACTUAL_SALES_FILE.relative_to(BASE_DIR)),
            "started_at": _now(),
            "finished_at": None,
            "return_code": None,
            "stdout": "",
            "stderr": "",
        })
        write_state(state)
    finally:
        if db is not None:
            db.close()

    result = subprocess.run(
        [sys.executable, "-m", "ml.scripts.kaggle.retrain_with_actual_sales"],
        cwd=str(BASE_DIR), capture_output=True, text=True,
        timeout=RETRAIN_TIMEOUT_SECONDS, check=False,
    )
    stdout = (result.stdout or "")[-12000:]
    stderr = (result.stderr or "")[-12000:]
    deployed = result.returncode == 0 and "MODEL TRAINING AND DEPLOYMENT SUCCEEDED" in stdout
    state.update({
        "status": "deployed" if deployed else "failed",
        "message": (
            "Model retrained and deployed using the Kaggle dataset and all saved actual-sales records."
            if deployed else
            "Actual sales were saved, but automatic model training failed. The previous model remains available."
        ),
        "finished_at": _now(),
        "return_code": result.returncode,
        "stdout": stdout,
        "stderr": stderr,
    })
    write_state(state)
    if not deployed:
        logger.error("Automatic model training failed: %s\n%s", stdout, stderr)


def automatic_retraining():
    """Retrain after every successful save, including saves arriving mid-training."""
    _retraining_requested.set()
    if not _retraining_lock.acquire(blocking=False):
        logger.info("Training is already running; queued another pass for the newly saved actual sales.")
        return

    try:
        while _retraining_requested.is_set():
            _retraining_requested.clear()
            try:
                _run_one_training_pass()
            except subprocess.TimeoutExpired as exc:
                state = read_state()
                state.update({"status": "failed", "message": "Training timed out; previous model remains active.",
                              "finished_at": _now(), "stderr": str(exc)})
                write_state(state)
                logger.exception("Automatic model training timed out")
            except Exception as exc:
                state = read_state()
                state.update({"status": "failed", "message": "Automatic model training failed; previous model remains active.",
                              "finished_at": _now(), "stderr": str(exc)})
                try:
                    write_state(state)
                except Exception:
                    logger.exception("Could not persist training failure state")
                logger.exception("Automatic model training failed")
    finally:
        _retraining_lock.release()
