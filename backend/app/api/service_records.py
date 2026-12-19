
"""
Service records routes.

Records actual sold quantities and links each record
to the exact item in a saved prediction.
"""

from typing import List, Optional
from datetime import date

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
        # 1. Find the saved prediction.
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

        # 2. Ensure the sales date matches the prediction date.
        if prediction.prediction_date != payload.service_date:
            raise HTTPException(
                status_code=400,
                detail="Sales date must match the selected prediction date",
            )

        # This workflow records a whole-day prediction.
        if payload.service_period != "All-day":
            raise HTTPException(
                status_code=400,
                detail="This prediction supports All-day sales recording only",
            )

        # 3. Load the items belonging to this exact prediction.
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

        submitted_by_item = {
            item.item_id: item for item in payload.items
        }

        expected_ids = set(prediction_by_menu_item.keys())
        submitted_ids = set(submitted_by_item.keys())

        # 4. Require a sales result for every predicted food.
        missing_ids = expected_ids - submitted_ids
        unexpected_ids = submitted_ids - expected_ids

        if missing_ids:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Enter actual sold quantities for every food in the "
                    f"prediction. Missing menu item IDs: {sorted(missing_ids)}"
                ),
            )

        if unexpected_ids:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Some submitted foods do not belong to this prediction. "
                    f"Unexpected menu item IDs: {sorted(unexpected_ids)}"
                ),
            )

        # 5. Reject duplicate records. Never overwrite historical sales.
        
        prediction_item_ids = [
            item.id for item in prediction_items
        ]
        existing_records = db.query(DailyItemRecord).filter(
            DailyItemRecord.restaurant_id == restaurant.id,
            DailyItemRecord.prediction_item_id.in_(prediction_item_ids),
        ).all()

        if existing_records:
            raise HTTPException(
                status_code=409,
                detail=(
            "Sales already exist for one or more items in this prediction. "
            "Historical records cannot be overwritten. Select another prediction."
                ),
            )

        # 6. Confirm all menu items still exist in this restaurant.
        menu_items = db.query(MenuItem).filter(
            MenuItem.restaurant_id == restaurant.id,
            MenuItem.id.in_(expected_ids),
        ).all()

        if len(menu_items) != len(expected_ids):
            raise HTTPException(
                status_code=400,
                detail="Some prediction menu items no longer exist",
            )

        # 7. Save all sales records in one transaction.
        saved_records = []

        for item_id, submitted in submitted_by_item.items():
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

        db.commit()
        background_tasks.add_task(automatic_retraining)
        return {
            "status": "ok",
            "message": "Actual sales saved and linked to the selected prediction",
            "prediction_run_id": prediction.id,
            "service_date": payload.service_date,
            "saved_records": len(saved_records),
        }

    except HTTPException:
        db.rollback()
        raise

    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Database error while saving sales. No records were saved.",
        )

    except Exception:
        db.rollback()
        raise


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

        # A leftover cannot be calculated when prepared_qty is unknown.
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
