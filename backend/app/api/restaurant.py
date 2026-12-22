"""
Restaurant configuration routes
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..database import get_db
from ..models.db_models import Restaurant, User
from ..models.schemas import RestaurantCreate, RestaurantUpdate, RestaurantResponse
from ..services.auth_service import get_current_user

router = APIRouter(prefix="/api/restaurant", tags=["restaurant"])


@router.get("", response_model=RestaurantResponse)
def get_restaurant(db: Session = Depends(get_db), _user: User = Depends(get_current_user)):
    restaurant = db.query(Restaurant).first()
    if not restaurant:
        raise HTTPException(404, "Restaurant not configured yet")
    return restaurant


@router.post("", response_model=RestaurantResponse, status_code=201)
def create_restaurant(
    payload: RestaurantCreate,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    if db.query(Restaurant).count() > 0:
        raise HTTPException(400, "Restaurant already configured. Use PUT to update.")
    r = Restaurant(**payload.model_dump())
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


@router.put("", response_model=RestaurantResponse)
def update_restaurant(
    payload: RestaurantUpdate,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).first()
    if not restaurant:
        raise HTTPException(404, "Restaurant not found")
    for k, v in payload.model_dump().items():
        setattr(restaurant, k, v)
    db.commit()
    db.refresh(restaurant)
    return restaurant
