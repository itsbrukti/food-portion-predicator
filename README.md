# Smart Food Preparation Prediction System

A React + FastAPI + PostgreSQL application for forecasting demand for the nine operational menu items mapped from the processed Kaggle Restaurant Sales Report 2024–2025 dataset.

## Dataset and model provenance

- Model training input: `ml/data/public_kaggle/processed/kaggle_restaurant_3_training_25_columns.csv`.
- This processed training file contains 208 records and nine mapped item IDs (`KAG_BREK_001`, `KAG_DRNK_001`, `KAG_DRNK_002`, `KAG_MODN_001`–`003`, `KAG_TRAD_001`–`003`).
- `ml/src/train_pipeline.py` now trains directly from that Kaggle-derived file. It validates the input, removes rows without the required lag feature, uses chronological train/validation/test splits, evaluates candidate regressors, and exports a model and metrics.
- The Kaggle source is tagged synthetic and is not actual sales from the user's restaurant. Its results are benchmark/model-development evidence, not proof of operational accuracy. The application learns from verified service records entered after predictions.
- The old simulated Ethiopian training CSV, generator, obsolete pipeline backups, local SQLite demo database, and stale frontend build were removed from this package. The processed Kaggle source/mapping files are retained for reproducibility.

## Operational menu

The application initializes exactly four categories and these nine active menu items: Kaya Toast Set (Breakfast), Iced Lemon Tea and Teh Tarik (Drinks), Chicken Chop, Mushroom Soup and Spaghetti Carbonara (Modern), Beef Rendang, Cendol and Nasi Lemak (Traditional). Old operational menu items are deactivated rather than physically deleted so existing prediction and sales history is not broken.

## Requirements

- Python 3.10+
- PostgreSQL 14+
- Node.js 18+ and npm

## 1. Configure environment

From the project root in PowerShell:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set:

- `DATABASE_URL` to your PostgreSQL connection string and password.
- `SECRET_KEY` to a unique random string of at least 32 characters.
- `ADMIN_USERNAME`, `ADMIN_EMAIL`, and `ADMIN_PASSWORD` to the initial admin account values. Use a unique password of at least 12 characters.

The first administrator is created only if no admin exists and all three `ADMIN_*` settings are present. The password is hashed before it is stored in PostgreSQL. These values are bootstrap configuration, not source-code credentials. After first creation, change the username/password through Settings. Do not upload `.env`.

Create the PostgreSQL database using `backend/postgres_init.sql` if it does not already exist.

## 2. Backend

From the project root:

```powershell
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Check `http://127.0.0.1:8000/health`. The API docs are at `http://127.0.0.1:8000/docs`. The backend loads the root `.env` regardless of the working directory.

## 3. Frontend

Open a second PowerShell terminal from the project root:

```powershell
cd frontend
npm install
npm run dev
```

Open the local URL printed by Vite (usually `http://localhost:3000`). Sign in using the administrator credentials configured in `.env`.

## 4. Train the Kaggle-based model

From the project root:

```powershell
cd ml/src
python train_pipeline.py
```

The script writes the newest model, metadata, and evaluation report to `ml/artifacts` and `ml/reports`. `latest.json` uses relative artifact names so the project can be moved to another computer. Restart the backend after replacing the model artifact.

## Main application workflow

1. **Forecast:** choose a service date and one required menu category. The backend validates the category and forecasts only active menu items in that category. Weather is fetched from Open-Meteo for the restaurant's saved coordinates and requested date. A weather outage is reported instead of silently claiming weather was included.
2. **Service records:** after the service, select the saved prediction and enter the actual sold quantity for every predicted item. Enter zero when none sold and mark sold-out items accurately. Records are linked to the exact prediction item.
3. **Reports:** compare saved predictions with matching verified sales records, inspect trends and accuracy, and export available report data. Accuracy is meaningful only when real service records have been entered.
4. **Menu:** manage active menu items. Historical inactive menu items are retained to protect old records.
5. **Settings:** update restaurant coordinates/timezone/safety margin and, for the admin, change username and password after confirming the current password.

## Weather notes

The weather service uses Open-Meteo and caches weather by restaurant and forecast date. The restaurant's coordinates and timezone are configured in Settings. The app requires internet access to fetch uncached weather data. A successful local code check does not prove live network availability; verify this from the running application.

## Security and data safety

- Passwords are stored as hashes, never plaintext.
- No default admin password is embedded in Python or frontend source.
- `DATABASE_URL` and `SECRET_KEY` must be configured in `.env`.
- Do not commit `.env`, database dumps, or real credentials.
- Existing historical PostgreSQL records are not deleted by the menu initialization.
