"""
Pydantic schemas for request/response validation
Smart Food Preparation Prediction System
"""

from pydantic import BaseModel, EmailStr, field_validator, model_validator
from typing import Optional, List
from datetime import date, datetime
from decimal import Decimal


# ─── Auth ─────────────────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_role: str


# ─── Restaurant ───────────────────────────────────────────────────────────────
class RestaurantBase(BaseModel):
    name: str
    address: Optional[str] = None
    latitude: float
    longitude: float
    timezone: str = "Africa/Addis_Ababa"
    safety_margin: float = 1.05

    @field_validator("latitude")
    @classmethod
    def validate_lat(cls, v):
        if not (-90 <= v <= 90):
            raise ValueError("Latitude must be between -90 and 90")
        return v

    @field_validator("longitude")
    @classmethod
    def validate_lon(cls, v):
        if not (-180 <= v <= 180):
            raise ValueError("Longitude must be between -180 and 180")
        return v

    @field_validator("safety_margin")
    @classmethod
    def validate_margin(cls, v):
        if not (1.0 <= v <= 2.0):
            raise ValueError("Safety margin must be between 1.0 and 2.0")
        return v


class RestaurantCreate(RestaurantBase):
    pass


class RestaurantUpdate(RestaurantBase):
    pass


class RestaurantResponse(RestaurantBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


# ─── Menu Category ────────────────────────────────────────────────────────────
class MenuCategoryCreate(BaseModel):
    name: str
    description: Optional[str] = None


class MenuCategoryResponse(MenuCategoryCreate):
    id: int
    restaurant_id: int

    class Config:
        from_attributes = True


# ─── Menu Item ────────────────────────────────────────────────────────────────
class MenuItemCreate(BaseModel):
    category_id: int
    item_code: str
    name: str
    unit: str
    description: Optional[str] = None
    is_active: bool = True


class MenuItemUpdate(BaseModel):
    name: Optional[str] = None
    unit: Optional[str] = None
    description: Optional[str] = None
    category_id: Optional[int] = None


class MenuItemStatusUpdate(BaseModel):
    is_active: bool


class MenuItemResponse(BaseModel):
    id: int
    restaurant_id: int
    category_id: int
    item_code: str
    name: str
    unit: str
    is_active: bool
    description: Optional[str]
    category_name: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


# ─── Prediction ───────────────────────────────────────────────────────────────
class PredictionRequest(BaseModel):
    prediction_date: date
    is_holiday: bool = False
    holiday_name: Optional[str] = None
    special_event: Optional[str] = None
    category_filter: str  # required menu category
    item_ids: Optional[List[int]] = None   # filter by specific item IDs


class PredictionItemResult(BaseModel):
    item_id: int
    item_name: str
    category: str
    unit: str
    predicted_demand: float
    recommended_qty: int
    has_history: bool
    warning: Optional[str] = None


class WeatherInfo(BaseModel):
    temperature_c: Optional[float]
    condition: Optional[str]
    precipitation_mm: Optional[float]
    provider: str
    available: bool


class PredictionResponse(BaseModel):
    prediction_run_id: int
    prediction_date: date
    model_version: Optional[str]
    safety_margin: float
    is_holiday: bool
    holiday_name: Optional[str]
    special_event: Optional[str]
    weather: WeatherInfo
    items: List[PredictionItemResult]
    created_at: datetime



# ─── Service Records ──────────────────────────────────────────────────────────

class ServiceRecordItem(BaseModel):
    item_id: int
    sold_qty: float
    sold_out_flag: bool = False
    notes: Optional[str] = None

    @field_validator("sold_qty")
    @classmethod
    def validate_sold_qty(cls, value):
        if value < 0:
            raise ValueError("Sold quantity must be zero or positive")
        return value


class ServiceRecordCreate(BaseModel):
    prediction_run_id: int
    service_date: date
    service_period: str = "All-day"
    items: List[ServiceRecordItem]

    @field_validator("service_period")
    @classmethod
    def validate_service_period(cls, value):
        if value != "All-day":
            raise ValueError(
                "Prediction-linked sales records must use All-day. "
                "Lunch and Dinner require period-specific predictions."
            )
        return value

    @model_validator(mode="after")
    def validate_items(self):
        if not self.items:
            raise ValueError("At least one service record is required")

        item_ids = [item.item_id for item in self.items]

        if len(item_ids) != len(set(item_ids)):
            raise ValueError("Duplicate menu items are not allowed")

        return self


class ServiceRecordResponse(BaseModel):
    id: int
    prediction_run_id: Optional[int] = None
    prediction_item_id: Optional[int] = None
    item_id: int
    item_name: str
    service_date: date
    service_period: str
    predicted_qty: Optional[float] = None
    prepared_qty: Optional[float] = None
    sold_qty: float
    leftover: Optional[float] = None
    sold_out_flag: bool
    shortage_suspected: bool
    notes: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True



# ─── Reports ──────────────────────────────────────────────────────────────────
class ReportSummary(BaseModel):
    total_active_items: int
    total_records: int
    date_range_start: Optional[date]
    date_range_end: Optional[date]
    total_leftovers_today: Optional[float]
    total_shortages_today: int
    model_version: Optional[str]
    model_mae: Optional[float]


class ModelStatusResponse(BaseModel):
    version: Optional[str]
    algorithm: Optional[str]
    trained_at: Optional[datetime]
    dataset_rows: Optional[int]
    validation_mae: Optional[float]
    validation_rmse: Optional[float]
    test_mae: Optional[float]
    status: Optional[str]
    artifact_path: Optional[str]


# ─── User management ─────────────────────────────────────────────────────────
class UserCreate(BaseModel):
    username: str
    email: EmailStr
    password: str
    role: str = "staff"


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    role: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class AccountUpdate(BaseModel):
    username: str
    current_password: str
    new_password: Optional[str] = None

    @field_validator("username")
    @classmethod
    def validate_username(cls, value):
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Username must contain at least 3 characters")
        return value

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value):
        if value is not None and len(value) < 12:
            raise ValueError("New password must contain at least 12 characters")
        return value
