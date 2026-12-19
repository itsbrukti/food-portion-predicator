
"""
Automatic model retraining after enough eligible sales are collected.
"""

import json
import logging
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path

from sqlalchemy import text

from ..database import SessionLocal

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parents[3]

STATE_FILE = (
    BASE_DIR
    / "ml"
    / "artifacts"
    / "automatic_retraining_state.json"
)

MIN_ELIGIBLE_RECORDS = 20
NEW_RECORDS_BEFORE_NEXT_ATTEMPT = 10
RETRAIN_TIMEOUT_SECONDS = 3600

_retraining_lock = threading.Lock()


def get_eligible_record_count(db):
    query = text("""
        SELECT COUNT(*)
        FROM daily_item_records
        WHERE is_verified = TRUE
          AND prediction_item_id IS NOT NULL
          AND sold_out_flag = FALSE
          AND sold_qty IS NOT NULL
          AND sold_qty >= 0
    """)

    return db.execute(query).scalar_one()


def read_state():
    if not STATE_FILE.exists():
        return {}

    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        logger.exception("Could not read automatic retraining state.")
        return {}


def write_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)

    temporary_file = STATE_FILE.with_suffix(".tmp")
    temporary_file.write_text(
        json.dumps(state, indent=2),
        encoding="utf-8",
    )
    temporary_file.replace(STATE_FILE)


def automatic_retraining():
    print(">>> AUTOMATIC RETRAINING TASK STARTED <<<", flush=True)
    """
    Check eligibility and run retraining when the threshold is reached.

    This function is intended to run as a FastAPI background task.
    """

    if not _retraining_lock.acquire(blocking=False):
        logger.info("Retraining is already running. Skipping duplicate trigger.")
        return

    db = SessionLocal()

    try:
        eligible_count = get_eligible_record_count(db)
        print(f">>> ELIGIBLE RECORDS: {eligible_count} <<<", flush=True)

        logger.info(
            "Automatic retraining check: %s eligible records.",
            eligible_count,
        )

        if eligible_count < MIN_ELIGIBLE_RECORDS:
            logger.info(
                "Retraining not started. Need at least %s eligible records.",
                MIN_ELIGIBLE_RECORDS,
            )
            return

        state = read_state()
        last_attempt_count = int(
            state.get("last_attempt_eligible_count", 0)
        )

        if (
            last_attempt_count > 0
            and eligible_count
            < last_attempt_count + NEW_RECORDS_BEFORE_NEXT_ATTEMPT
        ):
            logger.info(
                "Waiting for more records before the next retraining attempt."
            )
            return

        # Save the attempt before starting the process to prevent
        # repeated triggers for the same record count.
        state.update({
            "status": "running",
            "last_attempt_eligible_count": eligible_count,
            "started_at": datetime.now().isoformat(),
        })
        write_state(state)

        logger.info("Starting automatic model retraining.")

        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "ml.scripts.kaggle.retrain_with_actual_sales",
            ],
            cwd=str(BASE_DIR),
            capture_output=True,
            text=True,
            timeout=RETRAIN_TIMEOUT_SECONDS,
            check=False,
        )

        state.update({
            "status": (
                "completed" if result.returncode == 0 else "failed"
            ),
            "finished_at": datetime.now().isoformat(),
            "return_code": result.returncode,
            "stdout": result.stdout[-10000:],
            "stderr": result.stderr[-10000:],
        })
        write_state(state)

        logger.info(
            "Automatic retraining finished with return code %s.",
            result.returncode,
        )

    except subprocess.TimeoutExpired:
        state = read_state()
        state.update({
            "status": "timeout",
            "finished_at": datetime.now().isoformat(),
        })
        write_state(state)
        logger.exception("Automatic retraining timed out.")

    except Exception:
        logger.exception("Automatic retraining failed.")

    finally:
        db.close()
        _retraining_lock.release()
