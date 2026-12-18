"""
Menu management routes (categories + items)
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List, Optional
from ..database import get_db
from ..models.db_models import MenuItem, MenuCategory, Restaurant, User
from ..models.schemas import (
    MenuItemCreate, MenuItemUpdate, MenuItemStatusUpdate, MenuItemResponse,
    MenuCategoryCreate, MenuCategoryResponse,
)
from ..services.auth_service import get_current_user

router = APIRouter(prefix="/api", tags=["menu"])


# ─── Categories ───────────────────────────────────────────────────────────────
@router.get("/categories", response_model=List[MenuCategoryResponse])
def list_categories(db: Session = Depends(get_db), _u: User = Depends(get_current_user)):
    restaurant = db.query(Restaurant).first()
    if not restaurant:
        return []
    return db.query(MenuCategory).filter(MenuCategory.restaurant_id == restaurant.id).all()


@router.post("/categories", response_model=MenuCategoryResponse, status_code=201)
def create_category(
    payload: MenuCategoryCreate,
    db: Session = Depends(get_db),
    _u: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).first()
    if not restaurant:
        raise HTTPException(400, "Configure restaurant first")
    cat = MenuCategory(restaurant_id=restaurant.id, **payload.model_dump())
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


# ─── Menu items ───────────────────────────────────────────────────────────────
@router.get("/menu", response_model=List[MenuItemResponse])
def list_menu_items(
    active_only: Optional[bool] = None,
    category: Optional[str] = None,
    db: Session = Depends(get_db),
    _u: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).first()
    if not restaurant:
        return []
    q = db.query(MenuItem).filter(MenuItem.restaurant_id == restaurant.id)
    if active_only is not None:
        q = q.filter(MenuItem.is_active == active_only)
    if category:
        cat = db.query(MenuCategory).filter(
            MenuCategory.restaurant_id == restaurant.id,
            MenuCategory.name == category,
        ).first()
        if cat:
            q = q.filter(MenuItem.category_id == cat.id)
    items = q.all()
    result = []
    for item in items:
        r = MenuItemResponse(
            id=item.id,
            restaurant_id=item.restaurant_id,
            category_id=item.category_id,
            item_code=item.item_code,
            name=item.name,
            unit=item.unit,
            is_active=item.is_active,
            description=item.description,
            category_name=item.category.name if item.category else None,
            created_at=item.created_at,
        )
        result.append(r)
    return result


@router.post("/menu", response_model=MenuItemResponse, status_code=201)
def create_menu_item(
    payload: MenuItemCreate,
    db: Session = Depends(get_db),
    _u: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).first()
    if not restaurant:
        raise HTTPException(400, "Configure restaurant first")
    # Check category belongs to this restaurant
    cat = db.query(MenuCategory).filter(
        MenuCategory.id == payload.category_id,
        MenuCategory.restaurant_id == restaurant.id,
    ).first()
    if not cat:
        raise HTTPException(404, "Category not found")
    item = MenuItem(restaurant_id=restaurant.id, **payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return MenuItemResponse(
        id=item.id, restaurant_id=item.restaurant_id, category_id=item.category_id,
        item_code=item.item_code, name=item.name, unit=item.unit, is_active=item.is_active,
        description=item.description, category_name=cat.name, created_at=item.created_at,
    )


@router.put("/menu/{item_id}", response_model=MenuItemResponse)
def update_menu_item(
    item_id: int,
    payload: MenuItemUpdate,
    db: Session = Depends(get_db),
    _u: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).first()
    item = db.query(MenuItem).filter(
        MenuItem.id == item_id, MenuItem.restaurant_id == restaurant.id
    ).first()
    if not item:
        raise HTTPException(404, "Menu item not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(item, k, v)
    db.commit()
    db.refresh(item)
    return MenuItemResponse(
        id=item.id, restaurant_id=item.restaurant_id, category_id=item.category_id,
        item_code=item.item_code, name=item.name, unit=item.unit, is_active=item.is_active,
        description=item.description,
        category_name=item.category.name if item.category else None,
        created_at=item.created_at,
    )


@router.patch("/menu/{item_id}/status", response_model=MenuItemResponse)
def update_item_status(
    item_id: int,
    payload: MenuItemStatusUpdate,
    db: Session = Depends(get_db),
    _u: User = Depends(get_current_user),
):
    restaurant = db.query(Restaurant).first()
    item = db.query(MenuItem).filter(
        MenuItem.id == item_id, MenuItem.restaurant_id == restaurant.id
    ).first()
    if not item:
        raise HTTPException(404, "Menu item not found")
    item.is_active = payload.is_active
    db.commit()
    db.refresh(item)
    return MenuItemResponse(
        id=item.id, restaurant_id=item.restaurant_id, category_id=item.category_id,
        item_code=item.item_code, name=item.name, unit=item.unit, is_active=item.is_active,
        description=item.description,
        category_name=item.category.name if item.category else None,
        created_at=item.created_at,
    )
