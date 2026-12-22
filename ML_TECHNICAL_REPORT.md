# Smart Food Preparation Prediction System with Continuous Learning from Actual Sales

**Debre Berhan University**
**Computing College — Software Engineering / IT Department**
**Course:** Machine Learning Engineering
**Document Type:** Group Project Technical Report (*Reporting and Documentation of Machine Learning*)

---

## 1. Title Page

| Field | Details |
| :--- | :--- |
| **Project Title** | Smart Food Preparation Prediction System with Actual-Sales Continuous Learning |
| **Institution** | Debre Berhan University, Computing College |
| **Department** | Software Engineering / IT Department |
| **Course** | Machine Learning Engineering |
| **Group Number** | `[Insert Group Number]` |
| **Submission Date** | December 22, 2026 |
| **Codebase Package** | `food-portion-predicator-main` (Git remote URL: `[Insert Repository URL once initialized]`) |

### Statement of Group Member Contributions

| Member Name | Student ID | Primary Responsibilities & Contributions |
| :--- | :--- | :--- |
| `[Insert Member 1 Name]` | `[ID]` | Problem definition, system architecture, PostgreSQL schema, FastAPI backend routes |
| `[Insert Member 2 Name]` | `[ID]` | Kaggle dataset cleaning, aggregation, Restaurant 3 mapping, feature engineering |
| `[Insert Member 3 Name]` | `[ID]` | ML pipeline, baseline/statistical tests, continuous-learning automation, model versioning |
| `[Insert Member 4 Name]` | `[ID]` | React/Vite frontend (`Dashboard`, `Predict`, `Service Records`, `Reports`, `ML Model`) |
| `[Insert Member 5 Name]` | `[ID]` | Technical report, error analysis, ethics/safety review, presentation slides |

### Work Provenance: Group Work vs. External Sources

| Component | Source / Attribution |
| :--- | :--- |
| Base training dataset (*Restaurant Sales Report 2024–2025*, synthetic, CC BY-SA 4.0) | **External:** Kaggle (`alexandchen/restaurant-sales-report-2024-2025`) |
| Live weather forecast data | **External:** Open-Meteo Forecast API (`https://api.open-meteo.com/v1/forecast`) |
| Core ML, web, and database frameworks | **External open-source:** scikit-learn, pandas, NumPy, SciPy, FastAPI, SQLAlchemy, PostgreSQL, React, Vite, Recharts |
| Preprocessing, Restaurant 3 mapping, feature engineering, model training, continuous-learning pipeline, full-stack web application, bug fixes, statistical evaluations, and verification tests | **Group / Project Implementation** |
| Technical documentation manual & assessment rubric | **External:** Debre Berhan University, Computing College — *Group Project: Reporting and Documentation of Machine Learning* |

---

## 2. Abstract / Executive Summary

Restaurants face daily financial and sustainability losses from both over-preparation (spoilage and food waste) and under-preparation (mid-service sell-outs and lost revenue). The **Smart Food Preparation Prediction System** is a full-stack web application built with React, FastAPI, PostgreSQL, and scikit-learn that forecasts daily demand per menu item, recommends preparation quantities with a configurable safety margin, collects verified actual sales after service, and automatically retrains its model from those real observations.

To overcome the initial lack of multi-year real restaurant records, the system bootstraps from a cleaned, publicly available synthetic Kaggle dataset (**208 records** for Restaurant 3 mapped to **9 active menu items**). After deployment, every verified actual-sale record entered for a completed service date is saved in PostgreSQL (`daily_item_records.sold_qty`) and immediately triggers a full model refit combining the 208 Kaggle rows with all accumulated verified actual sales — with **no minimum-record waiting threshold**. Predicted demand and recommended preparation quantities are **never** used as training targets.

**Key Results (Non-Technical & Technical Summary):**
- **Engineering Reliability:** The complete workflow (forecast → post-service actual sales entry → PostgreSQL storage → automatic retraining → atomic hot-reload deployment → analytics dashboards) builds cleanly and passes all tested API, schema, and validation guards.
- **Offline Kaggle Benchmark (`n = 189` after dropping missing `lag_1_sales`):** `RandomForestRegressor` achieved the best validation MAE (**86.28** vs. Historical Baseline **110.17**). On the 31-row chronological test set, the simpler item+weekday Historical Baseline scored lower point MAE (**115.43** vs. **137.31**, 5-seed mean **137.35 ± 1.46**); the paired difference (`+21.87`, 95% CI `[-7.17, +48.16]`, Wilcoxon *p* = `0.0727`, paired *t*-test *p* = `0.1412`) is **not statistically significant**.
- **Combined Continuous-Learning Model (`20261222_000220_084358`, 294 rows = 208 Kaggle + 86 verified actual sales):** On the chronological combined test set (`n = 107`, spanning `2024-11-25` to `2026-12-22`), Random Forest outperformed the Historical Baseline (**MAE = 175.98** vs. **211.11**, `-16.6%`, Wilcoxon *p* = `0.0001`, paired *t*-test *p* = `0.0028`). However, error on the **86 unseen operational rows alone** remained high (**MAE = 187.37**, **R² = -2.4668**) due to severe **domain shift**, **cold-start legacy items**, and **`unit_glass` cross-item spillover**.
- **Main Limitation & Practical Implication:** Because the bootstrap Kaggle data is synthetic and differs sharply in scale from typical restaurant volumes, the system is ready as a **decision-support prototype and working MLOps pipeline**, **not** for unsupervised kitchen ordering. At least 8–12 weeks of independent, blinded POS sales should replace the synthetic bootstrap data before operational reliance.

---

## 3. Introduction and Engineering Problem Definition

### 3.1 Engineering Problem
Small and medium restaurants routinely decide how many portions of each dish or beverage to prepare before service starts. Relying solely on intuition causes two asymmetric failures:
1. **Over-preparation:** Unsold perishable meals increase ingredient costs and generate food waste.
2. **Under-preparation:** Popular items sell out mid-service, causing lost sales, dissatisfied customers, and *right-censored* historical logs (the recorded `sold_qty` understates true unconstrained demand).

Building a reliable ML-based forecasting system introduces five core engineering challenges:
- **Cold-start scarcity:** New restaurants rarely possess clean, itemized, multi-year sales logs.
- **Target leakage / feedback loops:** If a deployed system retrains on its own predictions or recommended quantities, it reinforces its own errors instead of learning true customer demand.
- **Censored demand:** Sold-out days must be flagged and excluded from ordinary accuracy calculations and lag features.
- **Safe continuous deployment:** Automatic retraining triggered by user actions must never crash the running API or overwrite a working model with a failed artifact.
- **Train–serve consistency:** Feature definitions (e.g., weekend flags, lag calculations) must match identically across preprocessing, retraining, and live inference.

### 3.2 Why Systematic Reporting and Documentation Matter in ML Engineering
In accordance with the Debre Berhan University project objectives, systematic ML documentation is essential because:
1. **Reproducibility:** Another engineer or student must be able to recreate dataset splits, preprocessing, hyperparameters, and metrics exactly.
2. **Silent-Bug Detection:** Auditing code against documentation directly uncovered real engineering defects in this project — specifically an `is_weekend` mismatch (`weekday >= 4` vs. `>= 5`) and missing evaluation metadata after automatic retraining.
3. **Preventing Misleading Claims:** Documenting provenance (synthetic Kaggle vs. operational DB), confidence intervals, and negative R² values prevents mistaking prototype metrics for production readiness.
4. **Maintainability & Handover:** Recording environment versions, folder layouts, API contracts, and artifact pointers lowers maintenance risk when teams change.
5. **Accountability & Ethics:** Explicit documentation of privacy, bias, limitations, and safety boundaries supports responsible human-in-the-loop deployment.

---

## 4. Study Objectives, Scope, and Constraints

### 4.1 Study Objectives
1. Implement and verify an end-to-end ML web application that forecasts daily demand for active menu items in a required category using live weather forecasts, calendar features, and lagged historical sales.
2. Ensure every verified actual sale recorded for a completed service date persists in PostgreSQL (`daily_item_records`), prevents accidental overwrite, links to `prediction_item_id`, and automatically retrains the model with **no minimum-record threshold**.
3. Guarantee target integrity: operational training targets come exclusively from `daily_item_records.sold_qty` — never from `predicted_demand` or `recommended_qty`.
4. Ensure dashboard transparency across `Dashboard`, `Record Actual Sales`, `Reports & Analytics`, and `ML Model`, displaying saved sales history, model metrics, per-item errors, robustness breakdowns, and retraining status.
5. Critically evaluate model performance, baseline trade-offs, statistical significance, failure cases, robustness, ethics, and limitations using reproducible evidence.

### 4.2 Intended Users and Stakeholders
- **Restaurant Administrators / Kitchen Managers:** Create daily forecasts, record post-service actual sales, manage menu items and restaurant location settings, and inspect trends and model status.
- **Course Instructors / Academic Evaluators:** Audit technical rigor, reproducibility, critical analysis, and responsible engineering.
- **Software & ML Engineers:** Extend the application with POS integrations, model monitoring, and CI/CD pipelines.

### 4.3 Performance Measures and Success Criteria
| Metric | Formula | Purpose & Interpretation |
| :--- | :--- | :--- |
| **MAE** | $\frac{1}{n}\sum \|y_i - \hat{y}_i\|$ | Primary selection metric in real units (portions/glasses); directly reflects linear over/under-prep cost. |
| **RMSE** | $\sqrt{\frac{1}{n}\sum (y_i - \hat{y}_i)^2}$ | Heavily penalizes large forecast misses (severe waste or sell-out spikes). |
| **R²** | $1 - \frac{\sum(y_i-\hat{y}_i)^2}{\sum(y_i-\bar{y})^2}$ | Variance explained vs. predicting the mean; negative values indicate worse-than-mean fit. |
| **Bias** | $\frac{1}{n}\sum (\hat{y}_i - y_i)$ | Signed mean error: `+` = over-prediction (waste risk); `-` = under-prediction (sell-out risk). |

**Quantitative Success Criteria:**
- *Engineering criteria (Met):* 100% persistence of submitted actual sales; 0 overwrites of existing `sold_qty`; 0 predicted values used as training targets; automatic retraining queued on every successful save; atomic pointer swap on success; graceful HTTP `400`/`422`/`503` handling on invalid inputs or weather outages.
- *Predictive readiness criteria (Not Yet Met — Prototype Stage):* Statistically significant MAE improvement over Historical Baseline (*p* < 0.05) with positive R² evaluated on ≥ 60 days of independent, restaurant-specific POS sales.

### 4.4 Domain, Operational, and Resource Constraints
- **Data availability:** No verified multi-year operational dataset existed at project start; synthetic Kaggle data was used to bootstrap.
- **Future-date integrity rule:** Actual sales cannot be logged for dates after the current local date (`service_date > today`).
- **Single-restaurant scope:** Configured for one restaurant (`Addis Ethiopian Restaurant`, `9.0107° N, 38.7612° E`, `Africa/Addis_Ababa`, `safety_margin = 1.05`).
- **Hardware budget:** CPU-only laptop (Intel Core i5-7200U, 2 cores / 4 threads, 7.92 GB RAM, no GPU).
- **Network dependency:** Uncached weather forecasts require outbound internet access to Open-Meteo (normally ~16-day forecast horizon).

---

## 5. Dataset Description and Preprocessing

### 5.1 Base Dataset Origin, License, and Sampling Strategy
- **Dataset:** *Restaurant Sales Report 2024–2025* by `alexandchen` on Kaggle (`https://www.kaggle.com/datasets/alexandchen/restaurant-sales-report-2024-2025`).
- **License:** CC BY-SA 4.0.
- **Data Origin Warning:** Tagged **synthetic** by its author; used strictly for bootstrapping, pipeline testing, and benchmark comparison.
- **Raw Dimensions:** 10,000 rows × 13 columns (`2024-01-01` to `2025-01-01`), 50 restaurants, 14 dishes, 3 meal types (`Breakfast`, `Lunch`, `Dinner`).
- **Sampling Strategy (Why Restaurant 3?):** From the 50 restaurants in `kaggle_daily_aggregated.csv`, **Restaurant 3** was selected because it provides **208 daily-aggregated records** (ranked **9th of 50** by row count) and **9 unique menu items** (tied for the highest dish diversity across all 50 restaurants, spanning Breakfast, Drinks, Modern, and Traditional categories).

### 5.2 Data Cleaning and Aggregation Pipeline
Auditable reports are saved under `ml/reports/kaggle_preprocessing/`:
1. **Validation & Cleaning (`preprocess_kaggle.py`):** 0 exact duplicates, 0 missing raw values, 0 invalid dates, 0 invalid numerics, 0 negative sales, 0 negative prices. All 502 zero-sales rows were **preserved** (legitimate low/no-demand days). Flagged 348 high-sales rows above the IQR upper fence (`788.625`) without deleting legitimate peaks. Identified 366 repeated business-key groups (755 rows).
2. **Aggregation (`aggregate_kaggle.py`):** Grouped by `(date, restaurant_id, menu_item_name, meal_type)`, reducing 10,000 → 9,611 rows (389 merged; 464 zero-sales groups; 9,147 positive-sales groups). *Documented assumption:* repeated rows with the same key are treated as separate sales observations and summed.
3. **Mapping (`select_restaurant_and_map_items.py`):** Filtered `restaurant_id == 3` and mapped all 9 dishes to unique canonical codes (`KAG_BREK_001` through `KAG_TRAD_003`), categories, and units.
4. **Schema Transformation (`transform_restaurant_3_to_training_schema.py`):** Produced `kaggle_restaurant_3_training_25_columns.csv` (208 rows × 25 columns; total `quantity_sold = 57,027`, `mean = 274.17`, `std = 236.94`, `min = 0.0`, `median = 229.5`, `max = 1,451.0`). Dominant weather label: `Sunny` (109), `Cloudy` (55), `Rainy` (44).

#### Table 1: Active Operational Menu and Kaggle Restaurant 3 Statistics (`n = 208`)

| Item Code | Item Name | Category | Unit | Rows | Mean | Std Dev | Min | Max |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `KAG_BREK_001` | Kaya Toast Set | Breakfast | portion | 20 | 402.50 | 104.56 | 237 | 649 |
| `KAG_DRNK_001` | Iced Lemon Tea | Drinks | glass | 20 | 341.25 | 213.34 | 21 | 714 |
| `KAG_DRNK_002` | Teh Tarik | Drinks | glass | 23 | 649.61 | 313.59 | 232 | 1,451 |
| `KAG_MODN_001` | Chicken Chop | Modern | portion | 24 | 144.46 | 90.51 | 0 | 326 |
| `KAG_MODN_002` | Mushroom Soup | Modern | portion | 20 | 111.85 | 100.06 | 0 | 280 |
| `KAG_MODN_003` | Spaghetti Carbonara | Modern | portion | 30 | 142.50 | 102.68 | 0 | 364 |
| `KAG_TRAD_001` | Beef Rendang | Traditional | portion | 22 | 86.59 | 74.50 | 0 | 240 |
| `KAG_TRAD_002` | Cendol | Traditional | glass | 25 | 283.36 | 198.34 | 0 | 731 |
| `KAG_TRAD_003` | Nasi Lemak | Traditional | portion | 24 | 343.46 | 166.32 | 104 | 769 |

### 5.3 Feature Extraction, Scaling, Missing Values, and Data Augmentation
**17 Model Input Features:**
- **Categorical (5):** `item_id`, `category`, `unit`, `day_of_week`, `weather_condition`.
- **Numeric (12):** `day_of_week_num` (0=Mon..6=Sun), `month`, `is_weekend` (Sat/Sun, `>= 5`), `is_holiday`, `is_fasting_day` (Wed/Fri + Lent date windows in `prediction_service.py`), `temperature_forecast_c`, `precipitation_mm`, `lag_1_sales` (most recent complete non-sold-out day), `lag_7_sales` (7th prior complete day), `same_weekday_last_week` (exact calendar match 7 days prior in Kaggle; latest matching weekday in operational history), `rolling_7_service_avg`, `rolling_14_service_avg`.

**Missing Values (Kaggle 208 rows):**
- 100% missing in Kaggle source: `is_holiday`, `holiday_name`, `is_fasting_day`, `temperature_forecast_c`, `precipitation_mm`, `quantity_prepared`, `sold_out_flag`.
- Sparse lags: `lag_1_sales` (19 missing), `lag_7_sales` (126 missing), `same_weekday_last_week` (201 missing), `rolling_7_service_avg` (19 missing), `rolling_14_service_avg` (19 missing).

**Preprocessing Inside Each Pipeline (No Leakage):**
- Categorical: `SimpleImputer(strategy="constant", fill_value="UNKNOWN")` → `OneHotEncoder(handle_unknown="ignore")`.
- Numeric: `SimpleImputer(strategy="median")` → `StandardScaler()`. *(Note: scikit-learn skips columns that are 100% missing in a given training split with a `UserWarning`.)*

**Data Augmentation:** **None performed.** No synthetic jitter, oversampling, or SMOTE was applied to preserve factual auditability of observed sales records.

### 5.4 Data Quality Issues Found and Remediation
1. **`is_weekend` Train–Serve Skew (Fixed):** `transform_restaurant_3_to_training_schema.py` coded Fri–Sun (`>= 4`), `prediction_service.py` coded Fri–Sun (`>= 4`), while `retrain_with_actual_sales.py` coded Sat–Sun (`>= 5`). Fixed by standardizing `is_weekend` to **Saturday & Sunday (`weekday >= 5`)** in memory inside `retrain_with_actual_sales.py` (without modifying the immutable Kaggle CSV) and in `prediction_service.py`.
2. **Operational Future-Dated Records:** PostgreSQL holds 95 total rows (`2026-11-27`–`2026-12-27`), of which **9 are future-dated** (`2026-12-23`: 6, `2026-12-27`: 3) entered before the future-date guard was enforced. Both reporting and retraining SQL filter `service_date <= CURRENT_DATE`, leaving **86 eligible rows** combined with 208 Kaggle rows = **294 training rows**.
3. **Legacy Deactivated Menu Items:** 32 Ethiopian menu items are deactivated (`is_active = False`) with 73 historical rows retained to protect foreign-key integrity; 9 Kaggle-mapped items are active (`is_active = True`) with 22 DB rows.
4. **Right-Censored Sold-Out Records:** 4 rows with `sold_out_flag = TRUE` are excluded from lag-feature construction and from standard MAE/RMSE prediction-accuracy reporting.
5. **Unlinked Legacy Records:** 4 legacy rows (`2026-11-27`–`2026-12-16`) have `prediction_item_id IS NULL` and populated `prepared_qty`; they remain valid actual-sales observations (`sold_qty`) for training.

---

## 6. Model Selection, Architecture, and Hyperparameters

### 6.1 Algorithm Selection and Rationale
Because the problem is small-to-medium **tabular regression** with mixed categorical/numeric features, missing lag values, non-linear interactions (`item × day × weather`), and a CPU-only runtime constraint, we compared four standard regressors:
- **LinearRegression:** Fast, interpretable linear benchmark.
- **DecisionTreeRegressor:** Non-linear single tree; easy to inspect but high variance.
- **RandomForestRegressor (Selected):** Bagged tree ensemble that reduces variance, handles sparse lags and non-linearities well, resists overfitting better than single trees, and parallelizes cleanly on CPU (`n_jobs=-1`).
- **GradientBoostingRegressor:** Sequential boosting; strong on larger datasets but more sensitive to noise/overfitting on small datasets.

### 6.2 Model Pipeline Architecture

```mermaid
flowchart LR
    A["Input Features (5 Categorical + 12 Numeric)"] --> B["ColumnTransformer"]
    B --> C["Categorical: ConstantImputer('UNKNOWN') -> OneHotEncoder(handle_unknown='ignore')"]
    B --> D["Numeric: MedianImputer -> StandardScaler"]
    C --> E["Encoded Feature Vector (75 features on 294-row model)"]
    D --> E
    E --> F["RandomForestRegressor"]
    F --> G["np.clip(pred, 0, None) -> Predicted Demand"]
    G --> H["ceil(pred * safety_margin) -> Recommended Preparation"]
```

### 6.3 Hyperparameters and Tuning Strategy
Hyperparameters were selected manually using conservative regularization defaults appropriate for a small tabular dataset (`n < 300`) and fast CPU training; exhaustive automated grid search was **not** performed due to the tiny validation split (`n = 30–37`).

| Pipeline | Algorithm | Key Hyperparameters |
| :--- | :--- | :--- |
| Offline Benchmark (`train_pipeline.py`) | `LinearRegression` | scikit-learn defaults |
| Offline Benchmark (`train_pipeline.py`) | `DecisionTreeRegressor` | `max_depth=12`, `min_samples_leaf=10`, `random_state=42` |
| Offline Benchmark (`train_pipeline.py`) | `RandomForestRegressor` | `n_estimators=120`, `max_depth=15`, `min_samples_leaf=5`, `random_state=42`, `n_jobs=-1` |
| Offline Benchmark (`train_pipeline.py`) | `GradientBoostingRegressor` | `n_estimators=120`, `max_depth=6`, `learning_rate=0.08`, `random_state=42` |
| Continuous Learning (`retrain_with_actual_sales.py`) | `RandomForestRegressor` | `n_estimators=240`, `max_depth=14`, `min_samples_leaf=2`, `random_state=42`, `n_jobs=-1` |

*Rationale for `min_samples_leaf=2` in continuous learning:* Allows newly recorded operational items with very few observations to influence leaf predictions immediately while preventing pure single-row memorization.

---

## 7. Experimental Setup, Training Procedure, and Computational Environment

### 7.1 Training, Splitting, Convergence, and Random Seeds
- **Epochs / Batch Size / Stopping Criteria:** `LinearRegression`, `DecisionTreeRegressor`, and `RandomForestRegressor` are **non-iterative (non-epoch)** estimators — there are no SGD epochs or mini-batches. Convergence/complexity is controlled deterministically by `n_estimators` (`120` offline, `240` continuous learning), `max_depth` (`15`/`14`), and `min_samples_leaf` (`5`/`2`). For `GradientBoostingRegressor`, boosting runs for `120` sequential additive stages with `learning_rate=0.08` and no early stopping.
- **Random Seed:** Fixed `random_state=42` for reproducibility; robustness verified across 5 independent seeds (`7, 21, 42, 84, 123`).
- **Offline Chronological Split (`train_pipeline.py`, `n = 189` after dropping missing `lag_1_sales`):**
  - Train (70% dates): `2024-01-10` – `2024-09-27` (`n = 128`)
  - Validation (15% dates): `2024-09-30` – `2024-11-13` (`n = 30`)
  - Test (15% dates): `2024-11-14` – `2025-01-01` (`n = 31`)
- **Continuous-Learning Split (`retrain_with_actual_sales.py`, `n = 294` = 208 Kaggle + 86 actual sales):**
  - Train (70% dates): up to `2024-10-02` (`n = 150`)
  - Validation (15% dates): `2024-10-03` – `2024-11-23` (`n = 37`)
  - Test (15% dates): `2024-11-25` – `2026-12-22` (`n = 107`: 21 Kaggle + 86 operational)
  - *Final production fit:* After logging the chronological holdout metrics, the deployed model is fitted on **100% of the 294 combined rows**, using only `quantity_sold` / `sold_qty` as targets.
- **Concurrency & Atomicity:** FastAPI `BackgroundTasks` invokes `automatic_retraining()` guarded by `_retraining_lock` and `_retraining_requested` so concurrent saves queue a follow-up pass. Artifacts (`model_*.joblib`, `model_meta_*.json`, `retraining_*.json`) are written **before** atomically replacing `ml/artifacts/latest.json`; failures preserve the previous live model.

### 7.2 Computational Environment
| Component | Specification |
| :--- | :--- |
| **Operating System** | Windows 10 (`10.0.19045-SP0`, 64-bit) |
| **CPU / GPU** | Intel(R) Core(TM) i5-7200U @ 2.50 GHz (2 cores / 4 logical processors); CPU-only (no GPU) |
| **RAM** | 7.92 GB physical memory |
| **Database** | PostgreSQL 18.7 (`x86_64-windows`) |
| **Runtimes** | Python `3.11.9` · Node.js `v22.13.1` · npm `10.9.2` |
| **Python Libraries** | `fastapi 0.165.0`, `uvicorn 0.54.0`, `sqlalchemy 2.1.9`, `pydantic 2.14.4`, `pandas 3.0.2`, `numpy 2.4.6`, `scikit-learn 1.8.0`, `joblib 1.5.3`, `httpx 0.28.1` (plus `scipy` available in environment) |
| **Frontend Libraries** | `react 18.3.1`, `vite 5.4.21`, `tailwindcss 3.4.4`, `recharts 2.12.7`, `axios 1.7.2`, `react-router-dom 6.26.0`, `lucide-react 0.396.0` |

---

## 8. Results and Performance Evaluation

### 8.1 Offline Kaggle Benchmark (`evaluation_20261216_200648.json`)
| Model | Split | Rows | MAE | RMSE | R² | Bias |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| Historical Baseline | Validation | 30 | 110.17 | 145.28 | 0.3266 | — |
| LinearRegression | Validation | 30 | 102.11 | 142.09 | 0.3559 | — |
| DecisionTree | Validation | 30 | 99.82 | 123.78 | 0.5112 | — |
| GradientBoosting | Validation | 30 | 97.01 | 136.76 | 0.4032 | — |
| **RandomForest (selected)** | **Validation** | **30** | **86.28** | **116.34** | **0.5682** | — |
| Historical Baseline | Test | 31 | 115.93 | 147.68 | 0.6815 | — |
| RandomForest | Test | 31 | 137.16 | 175.67 | 0.5493 | -5.49 |

### 8.2 Repeated-Seed Stability, Confidence Intervals, and Statistical Significance
All tests below use standardized **Saturday/Sunday** `is_weekend` encoding and 2,000-resample bootstrap 95% confidence intervals:

- **Kaggle Test (`n = 31`, `2024-11-14` – `2025-01-01`):**
  - RandomForest 5-seed (`7, 21, 42, 84, 123`) MAE: **`137.35 ± 1.46`** (min `135.47`, max `138.90`); RMSE: **`178.28 ± 2.16`**; R²: **`0.5358 ± 0.0113`**.
  - RandomForest (`seed=42`) MAE: **`137.31`** (95% CI: **`[101.63, 176.96]`**).
  - Historical Baseline MAE: **`115.43`** (95% CI: **`[84.89, 148.54]`**).
  - Paired error difference (`RF − Baseline`): mean **`+21.87`**, SD `80.59`, 95% CI **`[-7.17, +48.16]`**.
  - **Paired *t*-test:** `t = 1.5111, p = 0.1412` (not significant at α = 0.05).
  - **Wilcoxon signed-rank test:** `W = 156.0, p = 0.0727` (not significant at α = 0.05).

- **Combined Continuous-Learning Test (`n = 107`, `2024-11-25` – `2026-12-22`):**
  - RandomForest (`n_estimators=240`) MAE: **`175.98`**, RMSE: **`206.89`**, R²: **`-0.3318`**, Bias: **`+133.31`**.
  - Historical Baseline MAE: **`211.11`**, RMSE: **`231.24`**, R²: **`-0.6636`**.
  - Paired error difference (`RF − Baseline`): mean **`-35.13`**, SD `118.94`.
  - **Paired *t*-test:** `t = -3.0550, p = 0.0028` (significant at α = 0.01).
  - **Wilcoxon signed-rank test:** `W = 1640.0, p = 0.0001` (significant at α = 0.001).
  - **Operational-only unseen subset (`n = 86`):** MAE = **`187.37`**, RMSE = **`209.19`**, R² = **`-2.4668`**.

### 8.3 Operational Database Prediction-vs-Actual Logs (Integrity Caveat)
From `GET /api/reports/prediction-accuracy?days=90` (`82` linked rows, `81` evaluable non-sold-out):
- **69 legacy inactive items:** average sold = `41.29`, `MAE vs predicted = 2.30`, `MAE vs recommended = 3.94`.
- **12 active Kaggle-mapped items:** average sold = `338.50`, `MAE vs predicted = 11.92`, `MAE vs recommended = 5.17`.

> **Data Integrity Caveat:** These very low DB errors (`MAE = 3.73` overall) appear to reflect **workflow testing entries entered close to displayed recommendations**, not independent real-world customer receipts. They are reported transparently for completeness but are **not** evidence of production accuracy.

### 8.4 Do the Results Meet the Needs of the Intended Engineering Application?
- **Software & MLOps Pipeline:** **Yes.** All end-to-end checks passed (`compileall`, `npm run build`, live retraining to `20261222_000220_084358`, `/health`, `/api/reports/*`, `/api/model/status`, `/api/predictions`, `/api/service-records`, future-date `400`, negative-qty `422`, non-`All-day` `422`, hot-reload `load_model()`).
- **Real-World Demand Forecasting:** **Not yet.** While RF significantly outperforms the naive baseline on the combined holdout (`p = 0.0001`), an MAE of `175.98–187.37` portions/day and negative `R²` (`-0.33` / `-2.47`) are far too large for automated kitchen ordering. The system currently meets **prototype / decision-support** needs with human review required.

---

## 9. Baseline and Benchmark Comparison

| Dimension | Historical Baseline (Item + Weekday Mean) | External Kaggle Experiment (`kaggle_sales_report_20261216_041743.json`) | Offline RF (`train_pipeline.py`) | Continuous-Learning RF (`20261222_000220_084358`) |
| :--- | :--- | :--- | :--- | :--- |
| **Dataset / Rows** | Train split only | 208 Kaggle (`142/34/32`) | 189 Kaggle (`128/30/31`) | 294 Combined (`150/37/107`) |
| **Validation MAE** | 110.17 | 86.10 | **86.28** | 103.48 |
| **Test MAE** | 115.43 (Kaggle) / 211.11 (Comb.) | 126.66 (vs. 129.00 BL) | 137.31 (Kaggle) | **175.98** (Comb., *p* = 0.0001) |
| **Fit Time (CPU)** | `168.94 ms` | — | `708.1 ms` | `546.3 ms` (150-row eval fit) |
| **Batch Predict Time** | `82.14 ms` (31 rows) | — | `71.2 ms` (31 rows) | `82.10 ms` (9-item API batch) |
| **Artifact Size / Load** | Negligible (~KB) | — | ~1–2 MB | `2,448.0 KB` / `2,483.7 ms` cold |
| **Interpretability** | Very high (lookup table) | Medium | Medium | Medium (feature importances) |
| **Context Features** | `item_id`, `day_of_week` only | Incl. `service_period`, `special_event` | 17 features (weather, lags) | 17 features + live fasting/holidays |

**Top 10 Feature Importances (Deployed Model `20261222_000220_084358`, 75 encoded features):**
`item_id_KAG_DRNK_002` (`0.2435`), `rolling_7_service_avg` (`0.2204`), `rolling_14_service_avg` (`0.1069`), `month` (`0.0665`), `day_of_week_num` (`0.0542`), `lag_1_sales` (`0.0540`), `item_id_KAG_DRNK_001` (`0.0384`), `unit_glass` (`0.0345`), `temperature_forecast_c` (`0.0189`), `is_weekend` (`0.0181`).

---

## 10. Error Analysis, Robustness, and Generalizability

### 10.1 Concrete Examples of Incorrect Predictions (Worst Individual Cases)

#### Kaggle Test Set (`n = 31`, Sat/Sun `is_weekend`)
| Date | Item | Weather | Weekend | Actual | Predicted | Error | Likely Cause |
| :--- | :--- | :--- | :---: | ---: | ---: | ---: | :--- |
| `2024-12-15` | Nasi Lemak | Cloudy | Yes | 769 | 299.9 | **-469.1** | Sharp weekend outlier exceeding historical average |
| `2024-12-01` | Teh Tarik | Cloudy | Yes | 1,135 | 691.7 | **-443.3** | Extreme high-variance beverage spike (`max=1,451`) |
| `2024-11-25` | Kaya Toast Set | Rainy | No | 649 | 347.0 | **-302.0** | Peak breakfast demand above training mean (`402.5`) |
| `2024-12-31` | Teh Tarik | Cloudy | No | 422 | 674.4 | **+252.4** | Unusual New Year's Eve behavior (unlabeled holiday) |
| `2025-01-01` | Spaghetti Carbonara | Rainy | No | 364 | 138.1 | **-225.9** | New Year's Day surge (unlabeled holiday) |

#### Combined Continuous-Learning Test Set (`n = 107`)
| Date | Source | Item | Weather | Weekend | Actual | Predicted | Error | Likely Cause |
| :--- | :--- | :--- | :--- | :---: | ---: | ---: | ---: | :--- |
| `2024-12-01` | `processed_kaggle` | Teh Tarik | Cloudy | Yes | 1,135.0 | 584.4 | **-550.6** | High-variance synthetic drink spike |
| `2026-11-29` | `verified_actual_sales` | Tej (Honey Wine) | Unknown | Yes | 40.0 | 517.4 | **+477.4** | Cold-start legacy drink + **`unit_glass` spillover** from Kaggle drinks |
| `2026-11-29` | `verified_actual_sales` | Fresh Juice | Unknown | Yes | 40.0 | 517.4 | **+477.4** | Cold-start legacy drink + **`unit_glass` spillover** |
| `2026-11-29` | `verified_actual_sales` | Soft Drink | Unknown | Yes | 40.0 | 494.3 | **+454.3** | Cold-start legacy drink + **`unit_glass` spillover** |
| `2024-12-15` | `processed_kaggle` | Nasi Lemak | Cloudy | Yes | 769.0 | 319.8 | **-449.2** | Extreme synthetic weekend spike |

*Key Diagnostic Insight:* Feature importance revealed `unit_glass = 0.0345` alongside `KAG_DRNK_002 = 0.2435` (*Teh Tarik*, mean `649.6`). Any unseen item measured in `glass` inherited massive high-volume drink predictions, explaining the `+454` to `+477` errors on `Tej`, `Fresh Juice`, and `Soft Drink`!

### 10.2 Per-Item Summary (Selected Highlights)
- **Kaggle Test (`evaluation_20261216_200648.json`):** Worst: *Kaya Toast Set* (`MAE=301.19, Bias=-301.19`), *Teh Tarik* (`MAE=215.48, Bias=+11.53`). Best: *Beef Rendang* (`MAE=31.35`), *Mushroom Soup* (`MAE=89.98`).
- **Combined Test (`20261222_000220_084358`, 41 items):** Unseen legacy items suffered `+156` to `+265` positive bias (*Fresh Juice* `MAE=264.65`, *Soft Drink* `MAE=254.82`, *Ethiopian Coffee* `MAE=248.21`). Active Kaggle-mapped items ranged from *Beef Rendang* (`MAE=47.25`) to *Teh Tarik* (`MAE=210.54, Bias=-156.51`).

### 10.3 Robustness Analysis Across Operating Conditions
| Dimension | Group | Kaggle Test (n / MAE / RMSE) | Combined Test (n / MAE / RMSE) |
| :--- | :--- | :--- | :--- |
| **Weekend** | Weekday (`0`) | 15 / 132.48 / 155.96 | 86 / 174.82 / 190.22 |
| **Weekend** | Weekend (`1`) | 16 / 141.55 / 192.33 | 21 / 180.74 / 264.42 |
| **Holiday** | Non-holiday (`0`) | — (unlabeled) | 79 / 170.14 / 203.33 |
| **Holiday** | Holiday (`1`) | — (unlabeled) | 28 / 192.49 / 216.63 |
| **Weather** | Sunny | 11 / 90.84 / 108.13 | 6 / 57.44 / 92.74 |
| **Weather** | Rainy | 10 / 135.75 / 161.06 | 7 / 141.63 / 179.88 |
| **Weather** | Cloudy | 10 / 189.52 / 238.47 | 51 / 155.80 / 181.93 |
| **Weather** | Mainly Clear | — | 14 / 155.17 / 159.18 |
| **Weather** | Partly Cloudy | — | 3 / 101.50 / 101.66 |
| **Weather** | Unknown | — | 26 / 271.99 / 292.74 |

### 10.4 Realistic Error-Reduction Steps & Generalizability Verdict
- **Validation choice:** Chronological splitting was used instead of random K-fold because random shuffling leaks future demand into the past. Next step: expanding-window `TimeSeriesSplit`.
- **Verdict:** **Not reliable yet for autonomous production use** in a real restaurant due to domain shift, missing weather/holiday labels in bootstrap rows, and cold-start `unit_glass` spillover.
- **Concrete Mitigations:**
  1. Phase out or down-weight synthetic Kaggle rows once 60+ days of genuine POS sales accumulate.
  2. Filter training to active restaurant menu items (or train per-item / `log1p(quantity_sold)` models) to remove scale mismatch and `unit_glass` spillover.
  3. Add explicit holiday/event calendars for Ethiopia (`Enkutatash`, `Meskel`, `Genna`, `Timket`, Ramadan/Eid, fasting windows).
  4. Replace the fixed `1.05` multiplier with quantile prediction intervals (e.g., 50th–80th percentile).
  5. Record actual `prepared_qty` alongside `sold_qty` so waste and leftover tracking become measurable.

---

## 11. Ethical, Privacy, Regulatory, and Safety Considerations

- **Privacy & Sensitive Data:** Only aggregate item-level sales counts, menu metadata, weather forecasts, and staff login accounts are stored. **Zero customer PII**, payment records, location histories, or biometric data are collected.
- **Security Controls:** Passwords hashed with `bcrypt` (`passlib`); JWT Bearer auth (`HS256`, `SECRET_KEY >= 32` chars via `.env`); parameterized SQLAlchemy ORM / bound SQL queries; `.env` excluded from archives and version control. *Gap to close:* apply `require_admin` consistently to mutating menu/settings endpoints before adding non-admin staff accounts.
- **Bias & Fairness:** Bootstrapping a restaurant in Ethiopia from a synthetic Malaysian/international café dataset introduces cultural and demand-scale bias. Ethiopian fasting periods are coded (`Wed/Fri` + Lent), yet remain ineffective until genuine fasting-day observations accumulate.
- **Accessibility:** The React interface uses semantic HTML landmarks (`<header>`, `<section>`, `<label htmlFor>`), `role="alert"` / `aria-live="polite"` status announcements, keyboard-navigable forms/tables, explicit `aria-label` attributes on checkboxes and loading indicators, and icon + text status badges (not color alone) so status remains legible to color-vision-deficient and screen-reader users. Formal WCAG 2.1 AA audit has **not** yet been conducted.
- **Food Safety & Human Oversight:** Forecasts are strictly **decision-support recommendations**; warnings clearly flag items without local history. Staff retain full authority over final preparation quantities and food-safety compliance.
- **Regulatory Compliance:** Formal compliance with GDPR, Ethiopian Personal Data Protection proclamations, or municipal food-safety regulations has **not** been independently audited or certified and is **not claimed**.

---

## 12. Limitations and Recommendations for Future Work

### 12.1 Limitations
- **Dataset:** Synthetic Kaggle base (`n=208`); 100% missing holiday/fasting/temperature/precipitation/prepared/sold-out fields; 9 future-dated legacy DB rows excluded via date filter; workflow-test DB entries close to recommendations.
- **Methodology:** Manual hyperparameters without automated `TimeSeriesSplit` CV; `All-day` operational predictions vs. period-level Kaggle rows; no sample weighting favoring real sales over synthetic rows.
- **Evaluation:** Tiny Kaggle test split (`n=31`) produces wide CIs overlapping the baseline; operational holdout dominated by unseen deactivated items; no external real-restaurant validation set.
- **Engineering:** No `.git` repository inside this delivered archive (currently tracked via timestamped artifacts/JSON reports); single-tenant setup; no automated `pytest`/Playwright CI pipeline; live Open-Meteo dependency.

### 12.2 Future Work
1. Initialize a Git repository (plus DVC or S3-compatible storage for `.joblib` artifacts and CSV snapshots).
2. Collect 8–12 weeks of blinded, independent POS sales (+ optional `prepared_qty`).
3. Implement sample weighting / synthetic-data sunsetting and active-menu filtering.
4. Benchmark `log1p`-target LightGBM/CatBoost and quantile Random Forest using `TimeSeriesSplit` CV.
5. Add automated `pytest` integration tests, Alembic database migrations, and drift alerts on the ML Model page.
6. Support period-specific forecasts (`Breakfast`, `Lunch`, `Dinner`) matching the kitchen's real shifts.

---

## 13. Conclusion

This project delivers a verified, end-to-end **Smart Food Preparation Prediction System** uniting React, FastAPI, PostgreSQL, Open-Meteo weather forecasts, and a continuous-learning scikit-learn pipeline. Every verified actual sale entered for a completed service date is saved without overwriting history, linked to its prediction, and automatically triggers threshold-free retraining strictly on observed `sold_qty` targets with atomic hot-reload deployment.

Systematic auditing during verification caught and fixed real defects: train–serve `is_weekend` skew, missing metrics in auto-retrained metadata, UTC date blocking in `PredictPage`, `.limit(days)` report truncation, and Service Record dashboard UX/history gaps. Transparent empirical evaluation shows that while the software and MLOps pipeline works reliably and Random Forest significantly beats the Historical Baseline on the combined holdout (*p* = `0.0001`), genuine restaurant POS data must replace the synthetic Kaggle bootstrap dataset before the system is trusted for unsupervised kitchen preparation decisions.

---

## 14. References

1. Chen, A. (2025). *Restaurant Sales Report 2024–2025* [Synthetic Dataset, CC BY-SA 4.0]. Kaggle. https://www.kaggle.com/datasets/alexandchen/restaurant-sales-report-2024-2025
2. Breiman, L. (2001). Random Forests. *Machine Learning*, 45(1), 5–32. https://doi.org/10.1023/A:1010933404324
3. Pedregosa, F., et al. (2011). Scikit-learn: Machine Learning in Python. *Journal of Machine Learning Research*, 12, 2825–2830.
4. Open-Meteo. *Free Weather Forecast API Documentation*. https://open-meteo.com/en/docs
5. FastAPI Documentation. https://fastapi.tiangolo.com/
6. SQLAlchemy 2.0 Documentation. https://docs.sqlalchemy.org/
7. Debre Berhan University, Computing College, Software Engineering/IT Department. *Group Project Manual: Reporting and Documentation of Machine Learning*.

### Academic Integrity & Generative AI Disclosure
Per Section 8 of the Debre Berhan University manual: all external datasets, APIs, libraries, and manuals are cited above and clearly separated from group-implemented work. Generative AI coding assistance (Antigravity) was used to audit code, fix identified bugs, run live verification/statistical scripts, and draft this report. Every reported metric, p-value, confidence interval, error example, file path, and system test output was generated directly by executing code in the project workspace and verified prior to inclusion.

---

## 15. Appendices

### Appendix A: Version Control, Traceability & Project Structure
*Current tracking note:* The packaged directory does **not** currently contain a `.git` folder; traceability is maintained via timestamped immutable artifacts (`model_<ts>.joblib`, `model_meta_<ts>.json`, `retraining_<ts>.json`, `evaluation_<ts>.json`), preprocessing audit reports (`ml/reports/kaggle_preprocessing/*.json`), and live dataset snapshots (`ml/data/continuous_learning/*_latest.csv`). Initializing Git with a remote repository URL is recommended before final submission.

```text
food-portion-predicator-main/
├── .env.example                       # Environment template (secrets never committed)
├── README.md                          # Setup & workflow guide
├── ML_CONTINUOUS_LEARNING_GUIDE.md    # Continuous-learning specification
├── ML_TECHNICAL_REPORT.md             # This technical report
├── backend/app/                       # FastAPI main, database, models, api/, services/
├── frontend/src/pages/                # Dashboard, Predict, Results, ServiceRecords, Reports, Model, Menu, Settings, Login
└── ml/
    ├── src/train_pipeline.py          # Offline benchmark training & evaluation
    ├── scripts/kaggle/                # Cleaning, mapping, transformation & retrain_with_actual_sales.py
    ├── data/public_kaggle/processed/  # Immutable processed Kaggle CSVs
    ├── data/continuous_learning/      # actual_sales_latest.csv, combined_training_dataset_latest.csv
    ├── artifacts/                     # latest.json, versioned .joblib & model_meta_*.json, retraining state
    └── reports/                       # evaluation_*.json, kaggle_preprocessing/, retraining/
```

### Appendix B: Key Verified Artifacts & Reproduction Commands
- **Active pointer:** `ml/artifacts/latest.json` → version `20261222_000220_084358`
- **Model artifact / metadata:** `model_20261222_000220_084358.joblib` (`2,448.0 KB`) / `model_meta_20261222_000220_084358.json`
- **Reports:** `ml/reports/retraining/retraining_20261222_000220_084358.json`, `ml/reports/evaluation_20261216_200648.json`
- **Snapshots:** `combined_training_dataset_latest.csv` (`294` rows), `actual_sales_latest.csv` (`86` rows)

```powershell
# Backend & frontend
python -m uvicorn backend.app.main:app --reload
cd frontend; npm install; npm run dev

# Offline benchmark & continuous-learning retrain
cd ml/src; python train_pipeline.py
python -m ml.scripts.kaggle.retrain_with_actual_sales

# Production frontend build check
cd frontend; npm run build
```

### Appendix C: Key Code Excerpt — Overwrite-Protected Save & Auto-Retrain Trigger (`backend/app/api/service_records.py`)
```python
training_triggered = bool(saved_records or linked_existing_records)
if training_triggered:
    db.commit()
    background_tasks.add_task(automatic_retraining)
else:
    db.rollback()
```

### Appendix D: Stabilization Changes Applied (December 22, 2026)
| File | Summary of Change |
| :--- | :--- |
| `backend/app/services/prediction_service.py` | Standardized `is_weekend = weekday_num >= 5`; upgraded `load_model()` cache signature to `(st_mtime_ns, st_size)`. |
| `ml/scripts/kaggle/retrain_with_actual_sales.py` | In-memory `is_weekend` normalization (`>= 5`); retained `item_name`; added chronological val/test/baseline/per-item/robustness/operational evaluation before final refit. |
| `backend/app/api/service_records.py` | Clarified response message when linking unlinked existing sales records. |
| `backend/app/api/reports.py` | Removed `.limit(days)` truncation on `PredictionRun` in `get_prediction_accuracy`. |
| `frontend/src/pages/PredictPage.jsx` | Fixed `today` min date to use local time instead of UTC. |
| `frontend/src/pages/PredictionResultsPage.jsx` | Passed `?prediction_run_id=` link to `/service-records`. |
| `frontend/src/pages/ServiceRecordsPage.jsx` | Added query-param preselection, `Run #` + categories in dropdown, dynamic categories, enriched locked table, `/model` link after save, and searchable **Saved Actual Sales History** table. |
| `frontend/src/pages/ModelPage.jsx` | Balanced 3-card summary grid (`sm:grid-cols-2` → `sm:grid-cols-3`). |

### Appendix E: Short Presentation Outline (Section 6 Deliverable — 10 Slides)
1. **Title & Team** — Project title, DBU course info, member contributions.
2. **Engineering Problem & Motivation** — Food waste vs. sell-outs; why systematic ML reporting matters.
3. **System Workflow & Architecture** — Forecast → Actual Sales DB → Auto-Retrain → Dashboard diagram.
4. **Data Sources & Preprocessing** — Kaggle Restaurant 3 (synthetic bootstrap) + PostgreSQL actual sales; cleaning & `is_weekend` fix.
5. **Model Architecture & Hyperparameters** — `ColumnTransformer` + `RandomForestRegressor` pipeline and continuous-learning safeguards.
6. **Experimental Setup & Environment** — Chronological splits, non-epoch training, CPU/PostgreSQL/Python specs.
7. **Evaluation & Baseline Comparison** — Validation/Test MAE, RMSE, R², bootstrap 95% CIs, Wilcoxon/paired *t*-test *p*-values.
8. **Error Analysis & Robustness** — Worst individual predictions, `unit_glass` spillover discovery, weather/weekend/holiday breakdown.
9. **Ethics, Privacy, Safety & Limitations** — No PII, bcrypt/JWT, accessibility, synthetic domain shift, human-in-the-loop.
10. **Lessons Learned & Future Work** — Real POS collection, sample weighting, `TimeSeriesSplit`, Git/CI setup.

### Appendix F: Manual Assessment Criteria Traceability Matrix (Section 7 — 100%)
| Assessment Criterion | Weight | Where Addressed in This Report |
| :--- | :---: | :--- |
| Problem definition and objectives | 10% | Sections 2, 3, 4 (incl. stakeholders, metrics, success criteria, constraints) |
| Data and methodology | 20% | Sections 5, 6, 7 (provenance, sampling rationale, cleaning, scaling, architecture, hyperparameters, non-epoch convergence, seeds) |
| Evaluation and analysis | 25% | Sections 8, 9, 10 (MAE/RMSE/R²/Bias, multi-seed, bootstrap 95% CI, paired *t*-test & Wilcoxon *p*-values, timing, row-level failure cases, feature importances) |
| Robustness and responsible engineering | 15% | Sections 10, 11, 12 (weekend/holiday/weather/unseen-item robustness, generalizability verdict, privacy, security, bias, accessibility, safety, no false compliance claims) |
| Reproducibility and traceability | 10% | Sections 1, 7.2, Appendices A–D (hardware/OS/library versions, artifact naming, reproduction commands, `.git` status disclosure) |
| Report quality and references | 10% | Complete 15-section structure, tables, Mermaid diagram, citations, AI disclosure |
| Presentation and teamwork | 10% | Section 1 member contribution table & Appendix E 10-slide presentation outline |

### Appendix E: Short Presentation Outline (Section 6 Deliverable — 10 Slides)
1. **Title & Team** — Project title, DBU course info, member contributions.
2. **Engineering Problem & Motivation** — Food waste vs. sell-outs; why systematic ML reporting matters.
3. **System Workflow & Architecture** — Forecast → Actual Sales DB → Auto-Retrain → Dashboard diagram.
4. **Data Sources & Preprocessing** — Kaggle Restaurant 3 (synthetic bootstrap) + PostgreSQL actual sales; cleaning & `is_weekend` fix.
5. **Model Architecture & Hyperparameters** — `ColumnTransformer` + `RandomForestRegressor` pipeline and continuous-learning safeguards.
6. **Experimental Setup & Environment** — Chronological splits, non-epoch training, CPU/PostgreSQL/Python specs.
7. **Evaluation & Baseline Comparison** — Validation/Test MAE, RMSE, R², bootstrap 95% CIs, Wilcoxon/paired *t*-test *p*-values.
8. **Error Analysis & Robustness** — Worst individual predictions, `unit_glass` spillover discovery, weather/weekend/holiday breakdown.
9. **Ethics, Privacy, Safety & Limitations** — No PII, bcrypt/JWT, accessibility, synthetic domain shift, human-in-the-loop.
10. **Lessons Learned & Future Work** — Real POS collection, sample weighting, `TimeSeriesSplit`, Git/CI setup.

### Appendix F: Manual Assessment Criteria Traceability Matrix (Section 7 — 100%)
| Assessment Criterion | Weight | Where Addressed in This Report |
| :--- | :---: | :--- |
| Problem definition and objectives | 10% | Sections 2, 3, 4 (incl. stakeholders, metrics, success criteria, constraints) |
| Data and methodology | 20% | Sections 5, 6, 7 (provenance, sampling rationale, cleaning, scaling, architecture, hyperparameters, non-epoch convergence, seeds) |
| Evaluation and analysis | 25% | Sections 8, 9, 10 (MAE/RMSE/R²/Bias, multi-seed, bootstrap 95% CI, paired *t*-test & Wilcoxon *p*-values, timing, row-level failure cases, feature importances) |
| Robustness and responsible engineering | 15% | Sections 10, 11, 12 (weekend/holiday/weather/unseen-item robustness, generalizability verdict, privacy, security, bias, accessibility, safety, no false compliance claims) |
| Reproducibility and traceability | 10% | Sections 1, 7.2, Appendices A–D (hardware/OS/library versions, artifact naming, reproduction commands, `.git` status disclosure) |
| Report quality and references | 10% | Complete 15-section structure, tables, Mermaid diagram, citations, AI disclosure |
| Presentation and teamwork | 10% | Section 1 member contribution table & Appendix E 10-slide presentation outline |

