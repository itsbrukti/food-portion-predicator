
"""
Service records routes.

Records actual sold quantities and links each record
to the exact item in a saved prediction.
"""

from typing import List, Optional
from datetime import date
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from ..database import get_db
from ..models.db_models import (
    DailyItemRecord,
    MenuItem,
    Restaurant,
    User,
    PredictionRun,
    PredictionItem,
)
from ..models.schemas import (
    ServiceRecordCreate,
    ServiceRecordResponse,
)
from ..services.auth_service import get_current_user
from ..services.automatic_retraining import automatic_retraining


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/service-records",
    tags=["service-records"],
)


@router.post("", status_code=201)
def save_service_records(
    payload: ServiceRecordCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _u: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).first()

    if not restaurant:
        raise HTTPException(
            status_code=400,
            detail="Restaurant not configured",
        )

    try:
        # 1. Find the selected completed prediction.
        prediction = db.query(PredictionRun).filter(
            PredictionRun.id == payload.prediction_run_id,
            PredictionRun.restaurant_id == restaurant.id,
            PredictionRun.status == "completed",
        ).first()

        if not prediction:
            raise HTTPException(
                status_code=404,
                detail="Completed prediction not found",
            )

        # 2. Validate the date and service period.
        if prediction.prediction_date != payload.service_date:
            raise HTTPException(
                status_code=400,
                detail="Sales date must match the selected prediction date",
            )

        if payload.service_date > date.today():
            raise HTTPException(
                status_code=400,
                detail=(
                    "Actual sales cannot be recorded for a future service date. "
                    "Record verified sales after that service date has occurred."
                ),
            )

        if payload.service_period != "All-day":
            raise HTTPException(
                status_code=400,
                detail="This prediction supports All-day sales recording only",
            )

        # 3. Load all items from the selected prediction.
        prediction_items = db.query(PredictionItem).filter(
            PredictionItem.prediction_run_id == prediction.id
        ).all()

        if not prediction_items:
            raise HTTPException(
                status_code=400,
                detail="The selected prediction has no food items",
            )

        prediction_by_menu_item = {
            item.item_id: item for item in prediction_items
        }

        # 4. Validate the submitted foods.
        submitted_by_item = {
            item.item_id: item for item in payload.items
        }

        if not submitted_by_item:
            raise HTTPException(
                status_code=400,
                detail="Enter actual sales for at least one food item",
            )

        if len(submitted_by_item) != len(payload.items):
            raise HTTPException(
                status_code=400,
                detail="Duplicate food items were submitted",
            )

        expected_ids = set(prediction_by_menu_item.keys())
        submitted_ids = set(submitted_by_item.keys())

        unexpected_ids = submitted_ids - expected_ids

        if unexpected_ids:
            raise HTTPException(
                status_code=400,
                detail=f"Unexpected food IDs: {sorted(unexpected_ids)}",
            )

        # 5. Confirm submitted menu items exist.
        menu_items = db.query(MenuItem).filter(
            MenuItem.restaurant_id == restaurant.id,
            MenuItem.id.in_(submitted_ids),
        ).all()

        if len(menu_items) != len(submitted_ids):
            raise HTTPException(
                status_code=400,
                detail="Some submitted menu items no longer exist",
            )

        # 6. Load existing rows. Never overwrite a previously saved actual sale.
        existing_records = db.query(DailyItemRecord).filter(
            DailyItemRecord.restaurant_id == restaurant.id,
            DailyItemRecord.item_id.in_(submitted_ids),
            DailyItemRecord.service_date == payload.service_date,
            DailyItemRecord.service_period == "All-day",
        ).all()
        existing_by_item = {record.item_id: record for record in existing_records}

        # 7. Preserve existing sold quantities. If an older actual-sales row
        # predates prediction linking, connect it to this exact prediction item
        # without changing its actual sold value.
        linked_existing_records = 0
        for item_id, record in existing_by_item.items():
            if record.prediction_item_id is None:
                record.prediction_item_id = prediction_by_menu_item[item_id].id
                linked_existing_records += 1

        # 8. Save only new actual-sales observations.
        saved_records = []
        for item_id, submitted in submitted_by_item.items():
            if item_id in existing_by_item:
                continue

            predicted_item = prediction_by_menu_item[item_id]
            record = DailyItemRecord(
                restaurant_id=restaurant.id,
                item_id=item_id,
                prediction_item_id=predicted_item.id,
                service_date=payload.service_date,
                service_period="All-day",
                prepared_qty=None,
                sold_qty=submitted.sold_qty,
                sold_out_flag=submitted.sold_out_flag,
                shortage_suspected=submitted.sold_out_flag,
                record_source="manual",
                notes=submitted.notes,
                is_verified=True,
            )
            db.add(record)
            saved_records.append(record)

        # A duplicate submission is idempotent: it does not overwrite sales.
        training_triggered = bool(saved_records or linked_existing_records)
        if training_triggered:
            db.commit()
            background_tasks.add_task(automatic_retraining)
        else:
            db.rollback()

        if saved_records and linked_existing_records:
            message = (
                f"{len(saved_records)} new actual sales saved, "
                f"{linked_existing_records} older records linked, and automatic model training started."
            )
        elif saved_records:
            message = "Actual sales saved and automatic model training started."
        elif linked_existing_records:
            message = (
                f"{linked_existing_records} existing actual-sales record(s) linked to the prediction "
                "without changing sold quantities; automatic model training started."
            )
        else:
            message = "These actual sales were already saved. Existing sold quantities were preserved."

        return {
            "status": "ok",
            "message": message,
            "prediction_run_id": prediction.id,
            "service_date": payload.service_date,
            "saved_records": len(saved_records),
            "already_saved_records": len(existing_by_item),
            "linked_existing_records": linked_existing_records,
            "training_triggered": training_triggered,
        }

    except HTTPException:
        db.rollback()
        raise

    except SQLAlchemyError:
        logger.exception("Database error while saving sales")
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail=(
                "A database error occurred while saving sales. "
                "No partial submission was saved."
            ),
        )

    except Exception:
        logger.exception("Unexpected error while saving sales")
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred while saving sales.",
        )


@router.get("", response_model=List[ServiceRecordResponse])
def list_service_records(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    item_id: Optional[int] = None,
    prediction_run_id: Optional[int] = None,
    db: Session = Depends(get_db),
    _u: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).first()

    if not restaurant:
        return []

    query = db.query(DailyItemRecord).filter(
        DailyItemRecord.restaurant_id == restaurant.id
    )

    if start_date:
        query = query.filter(
            DailyItemRecord.service_date >= start_date
        )

    if end_date:
        query = query.filter(
            DailyItemRecord.service_date <= end_date
        )

    if item_id:
        query = query.filter(
            DailyItemRecord.item_id == item_id
        )

    if prediction_run_id:
        query = query.join(
            PredictionItem,
            DailyItemRecord.prediction_item_id == PredictionItem.id,
        ).filter(
            PredictionItem.prediction_run_id == prediction_run_id
        )

    records = query.order_by(
        DailyItemRecord.service_date.desc(),
        DailyItemRecord.id.desc(),
    ).limit(500).all()

    result = []

    for record in records:
        prediction_item = record.prediction_item

        prepared_qty = (
            float(record.prepared_qty)
            if record.prepared_qty is not None
            else None
        )

        sold_qty = float(record.sold_qty)

        leftover = (
            max(prepared_qty - sold_qty, 0)
            if prepared_qty is not None
            else None
        )

        result.append(
            ServiceRecordResponse(
                id=record.id,
                prediction_run_id=(
                    prediction_item.prediction_run_id
                    if prediction_item else None
                ),
                prediction_item_id=record.prediction_item_id,
                item_id=record.item_id,
                item_name=(
                    record.menu_item.name
                    if record.menu_item else "Unknown"
                ),
                service_date=record.service_date,
                service_period=record.service_period,
                predicted_qty=(
                    float(prediction_item.recommended_qty)
                    if prediction_item else None
                ),
                prepared_qty=prepared_qty,
                sold_qty=sold_qty,
                leftover=leftover,
                sold_out_flag=bool(record.sold_out_flag),
                shortage_suspected=bool(record.shortage_suspected),
                notes=record.notes,
                created_at=record.created_at,
            )
        )

    return result
