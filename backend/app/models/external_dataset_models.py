
"""
Separate storage for external ML datasets.
These tables do not alter operational restaurant/menu/service records.
"""

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from .db_models import Base


class ExternalDatasetSource(Base):
    __tablename__ = "external_dataset_sources"

    id = Column(Integer, primary_key=True, index=True)
    source_key = Column(String(120), nullable=False, unique=True, index=True)
    source_name = Column(String(250), nullable=False)
    source_url = Column(Text, nullable=False)
    license_name = Column(String(100))
    is_synthetic = Column(Boolean, nullable=False, default=False)

    metadata_json = Column("source_metadata", JSON)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())

    items = relationship(
        "ExternalDatasetItem",
        back_populates="source",
        cascade="all, delete-orphan",
    )

    records = relationship(
        "ExternalDatasetSalesRecord",
        back_populates="source",
        cascade="all, delete-orphan",
    )


class ExternalDatasetItem(Base):
    __tablename__ = "external_dataset_items"

    id = Column(Integer, primary_key=True, index=True)

    source_id = Column(
        Integer,
        ForeignKey("external_dataset_sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    restaurant_source_id = Column(Integer)

    item_code = Column(String(40), nullable=False)
    item_name = Column(String(200), nullable=False)
    category = Column(String(100), nullable=False)
    unit = Column(String(30), nullable=False)

    source = relationship("ExternalDatasetSource", back_populates="items")
    records = relationship(
        "ExternalDatasetSalesRecord",
        back_populates="item",
    )

    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "item_code",
            name="uq_external_source_item_code",
        ),
    )


class ExternalDatasetSalesRecord(Base):
    __tablename__ = "external_dataset_sales_records"

    id = Column(Integer, primary_key=True, index=True)

    source_id = Column(
        Integer,
        ForeignKey("external_dataset_sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    item_id = Column(
        Integer,
        ForeignKey("external_dataset_items.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    restaurant_source_id = Column(Integer, nullable=False)

    service_date = Column(Date, nullable=False, index=True)
    service_period = Column(String(20), nullable=False)
    day_of_week = Column(String(15), nullable=False)
    day_of_week_num = Column(Integer, nullable=False)
    month = Column(Integer, nullable=False)
    is_weekend = Column(Boolean, nullable=False)

    is_holiday = Column(Boolean)
    holiday_name = Column(String(200))
    is_fasting_day = Column(Boolean)
    special_event = Column(String(200))

    temperature_forecast_c = Column(Float)
    weather_condition = Column(String(50), nullable=False)
    precipitation_mm = Column(Float)

    prepared_qty = Column("quantity_prepared", Numeric(12, 2))
    sold_qty = Column("quantity_sold", Numeric(12, 2), nullable=False)

    sold_out_flag = Column(Boolean)

    lag_1_sales = Column(Float)
    lag_7_sales = Column(Float)
    same_weekday_last_week = Column(Float)
    rolling_7_service_avg = Column(Float)
    rolling_14_service_avg = Column(Float)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())

    source = relationship("ExternalDatasetSource", back_populates="records")
    item = relationship("ExternalDatasetItem", back_populates="records")

    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "restaurant_source_id",
            "item_id",
            "service_date",
            "service_period",
            name="uq_external_sales_business_key",
        ),
    )
