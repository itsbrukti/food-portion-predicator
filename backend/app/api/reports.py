
"""
Reports and analytics routes.

Supports both historical records with prepared quantities
and new prediction-linked sales-only records.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from typing import Optional
from datetime import date
import json
import os

from ..database import get_db
from ..models.db_models import (
    DailyItemRecord,
    MenuItem,
    MenuCategory,
    PredictionRun,
    PredictionItem,
    Restaurant,
    User,
)
from ..models.schemas import ReportSummary, ModelStatusResponse
from ..services.auth_service import get_current_user


router = APIRouter(prefix="/api", tags=["reports"])

ML_ARTIFACTS = os.path.join(
    os.path.dirname(__file__), "..", "..", "..", "ml", "artifacts"
)


@router.get("/reports/summary", response_model=ReportSummary)
def get_summary(
    db: Session = Depends(get_db),
    _u: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).first()

    if not restaurant:
        return ReportSummary(
            total_active_items=0,
            total_records=0,
            date_range_start=None,
            date_range_end=None,
            total_leftovers_today=None,
            total_shortages_today=0,
            model_version=None,
            model_mae=None,
        )

    total_active = db.query(func.count(MenuItem.id)).filter(
        MenuItem.restaurant_id == restaurant.id,
        MenuItem.is_active == True,
    ).scalar() or 0

    total_records = db.query(func.count(DailyItemRecord.id)).filter(
        DailyItemRecord.restaurant_id == restaurant.id
    ).scalar() or 0

    date_range = db.query(
        func.min(DailyItemRecord.service_date),
        func.max(DailyItemRecord.service_date),
    ).filter(
        DailyItemRecord.restaurant_id == restaurant.id
    ).first()

    today = date.today()

    today_records = db.query(DailyItemRecord).filter(
        DailyItemRecord.restaurant_id == restaurant.id,
        DailyItemRecord.service_date == today,
    ).all()

    # Only records with a known prepared quantity can contribute
    # to a verified preparation-based leftover calculation.
    records_with_prepared = [
        record for record in today_records
        if record.prepared_qty is not None
    ]

    total_leftovers = (
        sum(
            max(
                float(record.prepared_qty) - float(record.sold_qty),
                0,
            )
            for record in records_with_prepared
        )
        if records_with_prepared
        else None
    )

    total_shortages = sum(
        1 for record in today_records if record.shortage_suspected
    )

    model_version = None
    model_mae = None

    latest_path = os.path.join(ML_ARTIFACTS, "latest.json")

    if os.path.exists(latest_path):
        with open(latest_path, encoding="utf-8") as file:
            ref = json.load(file)

        model_version = ref.get("version")
        meta_path = ref.get("meta")

        if meta_path and os.path.exists(meta_path):
            with open(meta_path, encoding="utf-8") as file:
                meta = json.load(file)

            validation_metrics = meta.get("validation_metrics", {})
            model_mae = validation_metrics.get("MAE")

    return ReportSummary(
        total_active_items=total_active,
        total_records=total_records,
        date_range_start=date_range[0] if date_range else None,
        date_range_end=date_range[1] if date_range else None,
        total_leftovers_today=total_leftovers,
        total_shortages_today=total_shortages,
        model_version=model_version,
        model_mae=model_mae,
    )


@router.get("/reports/demand-trends")
def get_demand_trends(
    item_id: Optional[int] = None,
    days: int = 30,
    db: Session = Depends(get_db),
    _u: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).first()

    if not restaurant:
        return []

    days = max(1, min(days, 365))

    query = db.query(
        DailyItemRecord.service_date,
        DailyItemRecord.item_id,
        MenuItem.name.label("item_name"),
        MenuCategory.name.label("category"),
        func.sum(DailyItemRecord.sold_qty).label("total_sold"),
        func.sum(DailyItemRecord.prepared_qty).label("total_prepared"),
        func.count(DailyItemRecord.prepared_qty).label("prepared_record_count"),
        func.count(DailyItemRecord.id).label("record_count"),
    ).join(
        MenuItem,
        MenuItem.id == DailyItemRecord.item_id,
    ).join(
        MenuCategory,
        MenuCategory.id == MenuItem.category_id,
    ).filter(
        DailyItemRecord.restaurant_id == restaurant.id
    )

    if item_id:
        query = query.filter(DailyItemRecord.item_id == item_id)

    results = (
        query.group_by(
            DailyItemRecord.service_date,
            DailyItemRecord.item_id,
            MenuItem.name,
            MenuCategory.name,
        )
        .order_by(DailyItemRecord.service_date.desc())
        .limit(days * 10)
        .all()
    )

    response = []

    for record in results:
        total_sold = float(record.total_sold or 0)

        # SQL SUM ignores NULL prepared quantities.
        # A partial prepared total is not necessarily complete.
        all_have_prepared = (
            record.prepared_record_count == record.record_count
        )

        total_prepared = (
            float(record.total_prepared)
            if all_have_prepared and record.total_prepared is not None
            else None
        )

        leftover = (
            max(total_prepared - total_sold, 0)
            if total_prepared is not None
            else None
        )

        response.append({
            "date": record.service_date.isoformat(),
            "item_id": record.item_id,
            "item_name": record.item_name,
            "category": record.category,
            "total_sold": total_sold,
            "total_prepared": total_prepared,
            "leftover": leftover,
        })

    return response


@router.get("/reports/prediction-accuracy")
def get_prediction_accuracy(
    days: int = 30,
    db: Session = Depends(get_db),
    _u: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).first()

    if not restaurant:
        return []

    days = max(1, min(days, 365))

    runs = (
        db.query(PredictionRun)
        .filter(
            PredictionRun.restaurant_id == restaurant.id,
            PredictionRun.status == "completed",
        )
        .order_by(
            PredictionRun.prediction_date.desc(),
            PredictionRun.created_at.desc(),
        )
        .limit(days)
        .all()
    )

    results = []

    for run in runs:
        for prediction_item in run.prediction_items:

            # Match only the actual record linked to this exact
            # prediction item. Do not match unrelated records by date.
            actual = db.query(DailyItemRecord).filter(
                DailyItemRecord.prediction_item_id == prediction_item.id,
                DailyItemRecord.restaurant_id == restaurant.id,
            ).first()

            if not actual:
                continue

            # Sold-out observations are lower bounds, not confirmed
            # complete demand. Exclude them from ordinary accuracy.
            if actual.sold_out_flag:
                results.append({
                    "date": run.prediction_date.isoformat(),
                    "item_id": prediction_item.item_id,
                    "item_name": (
                        prediction_item.menu_item.name
                        if prediction_item.menu_item
                        else "Unknown"
                    ),
                    "predicted": prediction_item.predicted_demand,
                    "recommended": prediction_item.recommended_qty,
                    "actual": float(actual.sold_qty),
                    "sold_out": True,
                    "accuracy_evaluable": False,
                    "error": None,
                    "absolute_error": None,
                    "prepared": (
                        float(actual.prepared_qty)
                        if actual.prepared_qty is not None
                        else None
                    ),
                    "leftover": None,
                })
                continue

            predicted = float(prediction_item.predicted_demand)
            actual_sold = float(actual.sold_qty)

            error = predicted - actual_sold

            prepared = (
                float(actual.prepared_qty)
                if actual.prepared_qty is not None
                else None
            )

            leftover = (
                max(prepared - actual_sold, 0)
                if prepared is not None
                else None
            )

            results.append({
                "date": run.prediction_date.isoformat(),
                "item_id": prediction_item.item_id,
                "item_name": (
                    prediction_item.menu_item.name
                    if prediction_item.menu_item
                    else "Unknown"
                ),
                "predicted": predicted,
                "recommended": prediction_item.recommended_qty,
                "actual": actual_sold,
                "sold_out": False,
                "accuracy_evaluable": True,
                "error": round(error, 2),
                "absolute_error": round(abs(error), 2),
                "prepared": prepared,
                "leftover": leftover,
            })

    return results


@router.get("/model/status", response_model=ModelStatusResponse)
def get_model_status(
    _u: User = Depends(get_current_user),
):
    latest_path = os.path.join(ML_ARTIFACTS, "latest.json")

    if not os.path.exists(latest_path):
        return ModelStatusResponse(
            version=None,
            algorithm=None,
            trained_at=None,
            dataset_rows=None,
            validation_mae=None,
            validation_rmse=None,
            test_mae=None,
            status="not_trained",
            artifact_path=None,
        )

    with open(latest_path, encoding="utf-8") as file:
        ref = json.load(file)

    meta_path = ref.get("meta")

    if not meta_path or not os.path.exists(meta_path):
        return ModelStatusResponse(
            version=ref.get("version"),
            algorithm=None,
            trained_at=None,
            dataset_rows=None,
            validation_mae=None,
            validation_rmse=None,
            test_mae=None,
            status="metadata_missing",
            artifact_path=ref.get("path"),
        )

    with open(meta_path, encoding="utf-8") as file:
        meta = json.load(file)

    validation_metrics = meta.get("validation_metrics", {})
    test_metrics = meta.get("test_metrics", {})

    return ModelStatusResponse(
        version=meta.get("version"),
        algorithm=meta.get("algorithm"),
        trained_at=meta.get("trained_at"),
        dataset_rows=meta.get("dataset_rows"),
        validation_mae=validation_metrics.get("MAE"),
        validation_rmse=validation_metrics.get("RMSE"),
        test_mae=test_metrics.get("MAE"),
        status="deployed",
        artifact_path=meta.get("artifact_path"),
    )
