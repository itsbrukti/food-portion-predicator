"""
Prediction routes
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, selectinload
from typing import List
from datetime import date, datetime
from ..database import get_db
from ..models.db_models import (
    MenuItem, Restaurant, PredictionRun, PredictionItem,
    WeatherRecord, User
)
from ..models.schemas import (
    PredictionRequest, PredictionResponse, PredictionItemResult, WeatherInfo
)
from ..services.auth_service import get_current_user
from ..services.weather_service import (
    WeatherUnavailableError, get_or_fetch_weather
)
from ..services.prediction_service import generate_predictions, load_model
from ..models.db_models import DailyItemRecord

router = APIRouter(prefix="/api/predictions", tags=["predictions"])


@router.post("", response_model=PredictionResponse, status_code=201)
async def create_prediction(
    payload: PredictionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).first()
    if not restaurant:
        raise HTTPException(400, "Restaurant not configured")

    # Category is mandatory and must be one of this restaurant's configured categories.
    from ..models.db_models import MenuCategory
    category_name = (payload.category_filter or "").strip()
    if not category_name:
        raise HTTPException(status_code=422, detail="Please select a menu category")
    category = db.query(MenuCategory).filter(
        MenuCategory.restaurant_id == restaurant.id,
        MenuCategory.name == category_name,
    ).first()
    if not category:
        raise HTTPException(status_code=422, detail="Selected menu category is not valid")

    # Fetch weather
    try:
        weather_record = await get_or_fetch_weather(
            db, restaurant, payload.prediction_date
        )
    except WeatherUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    # Build weather info for response
    if weather_record:
        weather_info = WeatherInfo(
            temperature_c=weather_record.temperature_c,
            condition=weather_record.condition,
            precipitation_mm=weather_record.precipitation_mm,
            provider=weather_record.provider,
            available=True,
        )
    else:
        weather_info = WeatherInfo(
            temperature_c=None,
            condition=None,
            precipitation_mm=None,
            provider="Unavailable",
            available=False,
        )

    # Get active menu items (filtered if requested)
    q = db.query(MenuItem).filter(
        MenuItem.restaurant_id == restaurant.id,
        MenuItem.is_active == True,
    )
    q = q.filter(MenuItem.category_id == category.id)
    if payload.item_ids:
        q = q.filter(MenuItem.id.in_(payload.item_ids))

    items = q.all()
    if not items:
        raise HTTPException(404, "No active menu items found")

    # Load model version
    _, meta = load_model()
    model_version = meta.get("version") if meta else None

    # Run predictions
    pred_results = generate_predictions(
        db=db,
        restaurant=restaurant,
        pred_date=payload.prediction_date,
        is_holiday=payload.is_holiday,
        holiday_name=payload.holiday_name,
        special_event=payload.special_event,
        weather_record=weather_record,
        safety_margin=restaurant.safety_margin,
        items=items,
        model_version=model_version,
    )

    # Save prediction run
    run = PredictionRun(
        restaurant_id=restaurant.id,
        prediction_date=payload.prediction_date,
        model_version=model_version,
        weather_record_id=weather_record.id if weather_record else None,
        safety_margin=restaurant.safety_margin,
        is_holiday=payload.is_holiday,
        holiday_name=payload.holiday_name,
        special_event=payload.special_event,
        status="completed",
    )
    db.add(run)
    db.flush()

    for r in pred_results:
        pi = PredictionItem(
            prediction_run_id=run.id,
            item_id=r["item_id"],
            predicted_demand=r["predicted_demand"],
            recommended_qty=r["recommended_qty"],
            unit=r["unit"],
            has_history=r["has_history"],
            warning=r.get("warning"),
        )
        db.add(pi)
    db.commit()
    db.refresh(run)

    return PredictionResponse(
        prediction_run_id=run.id,
        prediction_date=payload.prediction_date,
        model_version=model_version,
        safety_margin=restaurant.safety_margin,
        is_holiday=payload.is_holiday,
        holiday_name=payload.holiday_name,
        special_event=payload.special_event,
        weather=weather_info,
        items=[
            PredictionItemResult(
                item_id=r["item_id"],
                item_name=r["item_name"],
                category=r.get("category", ""),
                unit=r["unit"],
                predicted_demand=r["predicted_demand"],
                recommended_qty=r["recommended_qty"],
                has_history=r["has_history"],
                warning=r.get("warning"),
            )
            for r in pred_results
        ],
        created_at=run.created_at,
    )

@router.get("")
def list_predictions(
    db: Session = Depends(get_db),
    _u: User = Depends(get_current_user),
):
    """
    List saved predictions for the current restaurant.
    Includes food items and whether actual sales were recorded.
    Uses bulk loading to avoid the N+1 query problem.
    """

    restaurant = db.query(Restaurant).first()

    if not restaurant:
        return []

    # 1. Load prediction runs and their related food/menu data efficiently.
    runs = (
        db.query(PredictionRun)
        .options(
            selectinload(PredictionRun.prediction_items)
            .joinedload(PredictionItem.menu_item)
            .joinedload(MenuItem.category)
        )
        .filter(PredictionRun.restaurant_id == restaurant.id)
        .order_by(
            PredictionRun.prediction_date.desc(),
            PredictionRun.created_at.desc(),
        )
        .limit(100)
        .all()
    )

    if not runs:
        return []

    # 2. Collect all prediction item IDs.
    prediction_item_ids = [
        item.id
        for run in runs
        for item in run.prediction_items
    ]

    # 3. Load all linked sales records in one query.
    sales_by_prediction_item = {}

    if prediction_item_ids:
        sales_records = (
            db.query(DailyItemRecord)
            .filter(
                DailyItemRecord.prediction_item_id.in_(
                    prediction_item_ids
                )
            )
            .all()
        )

        for record in sales_records:
            sales_by_prediction_item.setdefault(
                record.prediction_item_id,
                record,
            )

    # 4. Build the response using the same fields as before.
    results = []

    for run in runs:
        items = []

        for prediction_item in run.prediction_items:

            sales_record = sales_by_prediction_item.get(
                prediction_item.id
            )

            menu_item = prediction_item.menu_item

            items.append({
                "prediction_item_id": prediction_item.id,
                "item_id": prediction_item.item_id,
                "item_name": (
                    menu_item.name if menu_item else "Unknown"
                ),
                "category": (
                    menu_item.category.name
                    if menu_item and menu_item.category
                    else ""
                ),
                "unit": prediction_item.unit,
                "predicted_demand": prediction_item.predicted_demand,
                "recommended_qty": prediction_item.recommended_qty,
                "has_history": prediction_item.has_history,
                "warning": prediction_item.warning,
                "sales_recorded": sales_record is not None,
                "actual_sold_qty": (
                    float(sales_record.sold_qty)
                    if sales_record
                    else None
                ),
                "sold_out_flag": (
                    sales_record.sold_out_flag
                    if sales_record
                    else None
                ),
            })

        results.append({
            "prediction_run_id": run.id,
            "prediction_date": run.prediction_date,
            "created_at": run.created_at,
            "model_version": run.model_version,
            "status": run.status,
            "is_holiday": run.is_holiday,
            "holiday_name": run.holiday_name,
            "special_event": run.special_event,
            "item_count": len(items),
            "sales_recorded": (
                bool(items)
                and all(item["sales_recorded"] for item in items)
            ),
            "items": items,
        })

    return results


@router.get("/{prediction_id}", response_model=PredictionResponse)
def get_prediction(
    prediction_id: int,
    db: Session = Depends(get_db),
    _u: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).first()

    if not restaurant:
        raise HTTPException(400, "Restaurant not configured")

    run = db.query(PredictionRun).filter(
       PredictionRun.id == prediction_id,
        PredictionRun.restaurant_id == restaurant.id,
    ).first()
    if not run:
        raise HTTPException(404, "Prediction not found")

    weather_record = run.weather_record
    weather_info = WeatherInfo(
        temperature_c=weather_record.temperature_c if weather_record else None,
        condition=weather_record.condition if weather_record else None,
        precipitation_mm=weather_record.precipitation_mm if weather_record else None,
        provider=weather_record.provider if weather_record else "N/A",
        available=weather_record is not None,
    )

    items = []
    for pi in run.prediction_items:
        items.append(PredictionItemResult(
            item_id=pi.item_id,
            item_name=pi.menu_item.name if pi.menu_item else "Unknown",
            category=pi.menu_item.category.name if pi.menu_item and pi.menu_item.category else "",
            unit=pi.unit or "",
            predicted_demand=pi.predicted_demand,
            recommended_qty=pi.recommended_qty,
            has_history=pi.has_history,
            warning=pi.warning,
        ))

    return PredictionResponse(
        prediction_run_id=run.id,
        prediction_date=run.prediction_date,
        model_version=run.model_version,
        safety_margin=run.safety_margin,
        is_holiday=run.is_holiday,
        holiday_name=run.holiday_name,
        special_event=run.special_event,
        weather=weather_info,
        items=items,
        created_at=run.created_at,
    )
