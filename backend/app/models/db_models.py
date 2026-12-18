
"""
Database models for Smart Food Preparation Prediction System
Using SQLAlchemy ORM with PostgreSQL
"""

from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Date,
    ForeignKey, Text, JSON, Numeric, UniqueConstraint, Index
)
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import func

Base = declarative_base()


class Restaurant(Base):
    __tablename__ = "restaurants"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    address = Column(Text)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    timezone = Column(String(50), default="Africa/Addis_Ababa")
    safety_margin = Column(Float, default=1.05)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    menu_categories = relationship("MenuCategory", back_populates="restaurant")
    menu_items = relationship("MenuItem", back_populates="restaurant")
    daily_records = relationship("DailyItemRecord", back_populates="restaurant")
    weather_records = relationship("WeatherRecord", back_populates="restaurant")
    prediction_runs = relationship("PredictionRun", back_populates="restaurant")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(200), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="staff")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class MenuCategory(Base):
    __tablename__ = "menu_categories"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    name = Column(String(100), nullable=False)
    description = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    restaurant = relationship("Restaurant", back_populates="menu_categories")
    menu_items = relationship("MenuItem", back_populates="category")

    __table_args__ = (
        UniqueConstraint("restaurant_id", "name", name="uq_restaurant_category"),
    )


class MenuItem(Base):
    __tablename__ = "menu_items"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    category_id = Column(Integer, ForeignKey("menu_categories.id"), nullable=False)
    item_code = Column(String(20), nullable=False)
    name = Column(String(200), nullable=False)
    unit = Column(String(30), nullable=False)
    is_active = Column(Boolean, default=True)
    description = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    restaurant = relationship("Restaurant", back_populates="menu_items")
    category = relationship("MenuCategory", back_populates="menu_items")
    daily_records = relationship("DailyItemRecord", back_populates="menu_item")
    prediction_items = relationship("PredictionItem", back_populates="menu_item")

    __table_args__ = (
        UniqueConstraint("restaurant_id", "item_code", name="uq_restaurant_item"),
    )


class DailyItemRecord(Base):
    __tablename__ = "daily_item_records"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    item_id = Column(Integer, ForeignKey("menu_items.id"), nullable=False)

    # Nullable for historical records and new records without an actual preparation measurement.
    prepared_qty = Column(Numeric(10, 2), nullable=True)

    # Link to the exact prediction item used for this service.
    prediction_item_id = Column(
        Integer,
        ForeignKey("prediction_items.id"),
        nullable=True,
    )

    service_date = Column(Date, nullable=False)
    service_period = Column(String(20), default="All-day")
    sold_qty = Column(Numeric(10, 2), nullable=False)
    sold_out_flag = Column(Boolean, default=False)
    shortage_suspected = Column(Boolean, default=False)
    record_source = Column(String(20), default="manual")
    notes = Column(Text)
    is_verified = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    restaurant = relationship("Restaurant", back_populates="daily_records")
    menu_item = relationship("MenuItem", back_populates="daily_records")
    prediction_item = relationship(
        "PredictionItem",
        back_populates="service_records",
    )

    __table_args__ = (
        UniqueConstraint(
            "restaurant_id",
            "item_id",
            "service_date",
            "service_period",
            name="uq_service_record",
        ),
        Index("ix_daily_item_records_prediction_item_id", "prediction_item_id"),
    )


class WeatherRecord(Base):
    __tablename__ = "weather_records"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    forecast_for = Column(Date, nullable=False)
    retrieved_at = Column(DateTime(timezone=True), server_default=func.now())
    temperature_c = Column(Float)
    condition = Column(String(50))
    precipitation_mm = Column(Float, default=0.0)
    provider = Column(String(50), default="Open-Meteo")
    raw_response = Column(JSON)

    restaurant = relationship("Restaurant", back_populates="weather_records")
    prediction_runs = relationship("PredictionRun", back_populates="weather_record")

    __table_args__ = (
        UniqueConstraint(
            "restaurant_id",
            "forecast_for",
            name="uq_restaurant_weather_date",
        ),
    )


class PredictionRun(Base):
    __tablename__ = "prediction_runs"

    id = Column(Integer, primary_key=True, index=True)
    restaurant_id = Column(Integer, ForeignKey("restaurants.id"), nullable=False)
    prediction_date = Column(Date, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    model_version = Column(String(50))
    weather_record_id = Column(Integer, ForeignKey("weather_records.id"), nullable=True)
    safety_margin = Column(Float, default=1.05)
    is_holiday = Column(Boolean, default=False)
    holiday_name = Column(String(200))
    special_event = Column(String(200))
    status = Column(String(20), default="completed")

    restaurant = relationship("Restaurant", back_populates="prediction_runs")
    weather_record = relationship("WeatherRecord", back_populates="prediction_runs")
    prediction_items = relationship(
    "PredictionItem",
    back_populates="prediction_run",
)


class PredictionItem(Base):
    __tablename__ = "prediction_items"

    id = Column(Integer, primary_key=True, index=True)
    prediction_run_id = Column(Integer, ForeignKey("prediction_runs.id"), nullable=False)
    item_id = Column(Integer, ForeignKey("menu_items.id"), nullable=False)
    predicted_demand = Column(Float, nullable=False)
    recommended_qty = Column(Integer, nullable=False)
    unit = Column(String(30))
    has_history = Column(Boolean, default=True)
    warning = Column(Text)

    prediction_run = relationship("PredictionRun", back_populates="prediction_items")
    menu_item = relationship("MenuItem", back_populates="prediction_items")
    service_records = relationship(
        "DailyItemRecord",
        back_populates="prediction_item",
    )
