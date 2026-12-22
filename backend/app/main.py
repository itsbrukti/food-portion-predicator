"""
FastAPI main application entry point
Smart Food Preparation Prediction System
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import os

from .database import create_tables, SessionLocal
from .models.db_models import User, Restaurant, MenuCategory, MenuItem
from .services.auth_service import hash_password
from .api import auth, restaurant, menu, predictions, service_records, reports, model


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create missing tables and initialize the operational menu.
    create_tables()
    seed_initial_data()
    yield


app = FastAPI(
    title="Smart Food Preparation Prediction System",
    description="ML-powered demand forecasting for restaurant menus",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(restaurant.router)
app.include_router(menu.router)
app.include_router(predictions.router)
app.include_router(service_records.router)
app.include_router(reports.router)
app.include_router(model.router)


@app.get("/")
def root():
    return {"message": "Smart Food Preparation Prediction System API v1.0"}


@app.get("/health")
def health():
    return {"status": "healthy"}


def seed_initial_data():
    """Initialize the admin, restaurant, categories, and nine Kaggle menu items."""

    db = SessionLocal()

    try:
        # Never embed an administrator password in source code. On a fresh
        # database, create the first admin only from explicit environment values.
        admin = db.query(User).filter(User.role == "admin").first()
        if not admin:
            bootstrap_username = os.getenv("ADMIN_USERNAME", "").strip()
            bootstrap_password = os.getenv("ADMIN_PASSWORD", "")
            bootstrap_email = os.getenv("ADMIN_EMAIL", "").strip()
            if bootstrap_username and bootstrap_password and bootstrap_email:
                if len(bootstrap_password) < 12:
                    raise RuntimeError("ADMIN_PASSWORD must contain at least 12 characters.")
                db.add(User(
                    username=bootstrap_username,
                    email=bootstrap_email,
                    password_hash=hash_password(bootstrap_password),
                    role="admin",
                ))
                db.flush()
                print("Initial administrator created from environment configuration.")
            else:
                print("No administrator exists. Set ADMIN_USERNAME, ADMIN_EMAIL, and ADMIN_PASSWORD in .env before logging in.")

        # Get or create the restaurant.
        restaurant = db.query(Restaurant).filter(
            Restaurant.name == "Addis Ethiopian Restaurant"
        ).first()

        if not restaurant:
            restaurant = Restaurant(
                name="Addis Ethiopian Restaurant",
                address="Bole Road, Addis Ababa, Ethiopia",
                latitude=9.0107,
                longitude=38.7612,
                timezone="Africa/Addis_Ababa",
                safety_margin=1.05,
            )
            db.add(restaurant)
            db.flush()
            print(f"Default restaurant created: id={restaurant.id}")

        # The four operational categories.
        categories = ["Traditional", "Modern", "Breakfast", "Drinks"]

        category_map = {
            category.name: category.id
            for category in db.query(MenuCategory).filter(
                MenuCategory.restaurant_id == restaurant.id
            ).all()
        }

        for category_name in categories:
            if category_name not in category_map:
                category = MenuCategory(
                    restaurant_id=restaurant.id,
                    name=category_name,
                )
                db.add(category)
                db.flush()
                category_map[category_name] = category.id

        # Nine operational dishes from the processed Kaggle dataset.
        kaggle_menu = [
            ("KAG_BREK_001", "Kaya Toast Set", "Breakfast", "portion"),
            ("KAG_DRNK_001", "Iced Lemon Tea", "Drinks", "glass"),
            ("KAG_DRNK_002", "Teh Tarik", "Drinks", "glass"),
            ("KAG_MODN_001", "Chicken Chop", "Modern", "portion"),
            ("KAG_MODN_002", "Mushroom Soup", "Modern", "portion"),
            ("KAG_MODN_003", "Spaghetti Carbonara", "Modern", "portion"),
            ("KAG_TRAD_001", "Beef Rendang", "Traditional", "portion"),
            ("KAG_TRAD_002", "Cendol", "Traditional", "glass"),
            ("KAG_TRAD_003", "Nasi Lemak", "Traditional", "portion"),
        ]

        valid_codes = {item[0] for item in kaggle_menu}

        # Deactivate old example foods without deleting their records.
        existing_items = db.query(MenuItem).filter(
            MenuItem.restaurant_id == restaurant.id
        ).all()

        for item in existing_items:
            if item.item_code not in valid_codes:
                item.is_active = False

        # Create or update the nine operational menu items.
        for code, name, category_name, unit in kaggle_menu:
            item = db.query(MenuItem).filter(
                MenuItem.restaurant_id == restaurant.id,
                MenuItem.item_code == code,
            ).first()

            if item:
                item.name = name
                item.category_id = category_map[category_name]
                item.unit = unit
                item.is_active = True
            else:
                db.add(MenuItem(
                    restaurant_id=restaurant.id,
                    category_id=category_map[category_name],
                    item_code=code,
                    name=name,
                    unit=unit,
                    is_active=True,
                ))

        db.commit()

        print("Operational menu initialized.")
        print(f"Active Kaggle dishes: {len(kaggle_menu)}")
        print(f"Categories: {len(categories)}")

    except Exception as error:
        db.rollback()
        print(f"Seed error: {error}")
        raise

    finally:
        db.close()