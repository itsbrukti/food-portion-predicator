"""Safely retrain the operational demand model with verified restaurant sales.

Uses the processed Kaggle training data as the initial/reference dataset and
verified, prediction-linked operational sales as additional examples. A new
artifact is deployed only when it beats the currently deployed model on a
chronological holdout consisting exclusively of real restaurant records.

Run from the project root:
    python -m ml.scripts.kaggle.retrain_with_actual_sales
"""
from __future__ import annotations
import json, math, sys
from datetime import datetime
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sqlalchemy import text
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error

BASE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(BASE))
from backend.app.database import engine

ART = BASE / 'ml' / 'artifacts'
REPORTS = BASE / 'ml' / 'reports' / 'retraining'
DATA = BASE / 'ml' / 'data' / 'public_kaggle' / 'processed' / 'kaggle_restaurant_3_training_25_columns.csv'
CAT = ['item_id', 'category', 'unit', 'day_of_week', 'weather_condition']
NUM = ['day_of_week_num', 'month', 'is_weekend', 'is_holiday', 'is_fasting_day',
       'temperature_forecast_c', 'precipitation_mm', 'lag_1_sales', 'lag_7_sales',
       'same_weekday_last_week', 'rolling_7_service_avg', 'rolling_14_service_avg']
FEATURES = CAT + NUM
TARGET = 'quantity_sold'
MIN_ACTUAL_ROWS = 20
MIN_IMPROVEMENT = 0.0  # candidate must have strictly lower MAE


def operational_rows():
    sql = text('''
      SELECT d.id, d.item_id, m.item_code AS item_code, m.name AS item_name,
             c.name AS category, m.unit, d.service_date, d.sold_qty,
             d.sold_out_flag, d.is_verified, d.service_period,
             pr.prediction_date, wr.temperature_c, wr.condition, wr.precipitation_mm
      FROM daily_item_records d
      JOIN menu_items m ON m.id=d.item_id
      JOIN menu_categories c ON c.id=m.category_id
      LEFT JOIN prediction_items pi ON pi.id=d.prediction_item_id
      LEFT JOIN prediction_runs pr ON pr.id=pi.prediction_run_id
      LEFT JOIN weather_records wr ON wr.id=pr.weather_record_id
      WHERE d.is_verified=TRUE AND d.prediction_item_id IS NOT NULL
        AND d.sold_out_flag=FALSE AND d.sold_qty IS NOT NULL AND d.sold_qty >= 0
      ORDER BY d.service_date, d.id
    ''')
    with engine.connect() as conn:
        raw = pd.read_sql(sql, conn)
        history = pd.read_sql(text('''SELECT item_id, service_date, sold_qty, sold_out_flag,
              service_period, is_verified FROM daily_item_records
              WHERE is_verified=TRUE ORDER BY service_date, id'''), conn)
    if raw.empty:
        return pd.DataFrame()
    raw['service_date'] = pd.to_datetime(raw['service_date'])
    history['service_date'] = pd.to_datetime(history['service_date'])
    rows=[]
    for _, r in raw.iterrows():
        d=r.service_date
        h=history[(history.item_id==r.item_id)&(history.service_date<d)&(~history.sold_out_flag.fillna(False))]
        daily=h.groupby('service_date').sold_qty.sum().sort_index(ascending=False).astype(float).tolist()
        same=h[h.service_date.dt.weekday==d.weekday()].sort_values('service_date',ascending=False)
        rows.append({
          'item_id':r.item_code, 'category':r.category, 'unit':r.unit,
          'day_of_week':d.day_name(), 'weather_condition':r.condition or 'Unknown',
          'day_of_week_num':d.weekday(), 'month':d.month, 'is_weekend':int(d.weekday()>=5),
          'is_holiday':0, 'is_fasting_day':0,
          'temperature_forecast_c':r.temperature_c,
          'precipitation_mm':r.precipitation_mm if pd.notna(r.precipitation_mm) else 0.0,
          'lag_1_sales':daily[0] if len(daily)>0 else np.nan,
          'lag_7_sales':daily[6] if len(daily)>=7 else np.nan,
          'same_weekday_last_week':float(same.iloc[0].sold_qty) if len(same) else np.nan,
          'rolling_7_service_avg':float(np.mean(daily[:7])) if daily else np.nan,
          'rolling_14_service_avg':float(np.mean(daily[:14])) if daily else np.nan,
          TARGET:float(r.sold_qty), 'service_date':d, 'source_record_id':int(r.id)
        })
    return pd.DataFrame(rows).drop_duplicates('source_record_id')


def build_pipeline():
    prep=ColumnTransformer([
      ('cat', Pipeline([('impute',SimpleImputer(strategy='constant',fill_value='UNKNOWN')),
                        ('ohe',OneHotEncoder(handle_unknown='ignore'))]), CAT),
      ('num', Pipeline([('impute',SimpleImputer(strategy='median')),
                        ('scale',StandardScaler())]), NUM)
    ])
    return Pipeline([('prep',prep),('model',RandomForestRegressor(
      n_estimators=240,max_depth=14,min_samples_leaf=2,random_state=42,n_jobs=-1))])


def main():
    print('Loading original Kaggle training dataset...')
    kag=pd.read_csv(DATA,parse_dates=['service_date'])
    kag=kag.dropna(subset=[TARGET,'service_date','item_id']).copy()
    kag[TARGET]=pd.to_numeric(kag[TARGET],errors='coerce')
    kag=kag[kag[TARGET].ge(0)]
    actual=operational_rows()
    print(f'Kaggle usable rows: {len(kag)}; verified linked actual-sales rows: {len(actual)}')
    REPORTS.mkdir(parents=True,exist_ok=True)
    if len(actual)<MIN_ACTUAL_ROWS:
        print(f'NOT DEPLOYED: need at least {MIN_ACTUAL_ROWS} eligible actual sales rows; currently {len(actual)}.')
        print('Actual sales remain safely stored in PostgreSQL. Collect more linked records and run again.')
        return 2

    actual=actual.sort_values('service_date').reset_index(drop=True)
    split=max(1,int(len(actual)*0.8))
    train_actual=actual.iloc[:split]
    test_actual=actual.iloc[split:]
    if len(test_actual)<4:
        print('NOT DEPLOYED: too few actual records in the chronological evaluation set.')
        return 2

    # Original Kaggle data remains in every candidate training run; recent actual
    # restaurant records are added only to the training portion, never the holdout.
    combined=pd.concat([kag,train_actual],ignore_index=True,sort=False)
    X_train=combined[FEATURES].copy(); y_train=combined[TARGET].astype(float)
    X_test=test_actual[FEATURES].copy(); y_test=test_actual[TARGET].astype(float)

    latest=ART/'latest.json'
    if not latest.exists():
        print('NOT DEPLOYED: operational model pointer ml/artifacts/latest.json is missing.')
        return 2
    ref=json.loads(latest.read_text(encoding='utf-8'))
    current_path=ART/ref['path']; meta_path=ART/ref['meta']
    current=joblib.load(current_path)
    candidate=build_pipeline()
    candidate.fit(X_train,y_train)
    baseline_pred=np.clip(current.predict(X_test),0,None)
    candidate_pred=np.clip(candidate.predict(X_test),0,None)
    baseline_mae=float(mean_absolute_error(y_test,baseline_pred))
    candidate_mae=float(mean_absolute_error(y_test,candidate_pred))
    baseline_rmse=float(math.sqrt(mean_squared_error(y_test,baseline_pred)))
    candidate_rmse=float(math.sqrt(mean_squared_error(y_test,candidate_pred)))
    report={
      'run_at':datetime.now().isoformat(), 'status':'rejected',
      'kaggle_rows_used':int(len(kag)), 'actual_sales_rows_total':int(len(actual)),
      'actual_sales_rows_training':int(len(train_actual)), 'actual_sales_rows_holdout':int(len(test_actual)),
      'holdout_source':'verified prediction-linked actual restaurant sales, chronological latest 20%',
      'current_model_version':ref.get('version'),
      'current_model_holdout_mae':round(baseline_mae,4),
      'candidate_holdout_mae':round(candidate_mae,4),
      'current_model_holdout_rmse':round(baseline_rmse,4),
      'candidate_holdout_rmse':round(candidate_rmse,4),
      'deployment_rule':'candidate MAE must be strictly lower than current model MAE on identical actual-sales holdout'
    }
    if candidate_mae < baseline_mae - MIN_IMPROVEMENT:
        version=datetime.now().strftime('%Y%m%d_%H%M%S')
        artifact=f'model_{version}.joblib'; metadata=f'model_meta_{version}.json'
        joblib.dump(candidate,ART/artifact)
        meta={
          'version':version,'algorithm':'RandomForestRegressor (Kaggle + verified actual sales)',
          'trained_at':datetime.now().isoformat(),'dataset_rows':int(len(combined)),
          'dataset_source':'Processed Kaggle Restaurant 3 dataset plus verified prediction-linked operational sales',
          'kaggle_rows':int(len(kag)),'actual_sales_rows':int(len(train_actual)),
          'features':FEATURES,'target':TARGET,
          'validation_metrics':{'MAE':round(candidate_mae,4),'RMSE':round(candidate_rmse,4)},
          'previous_model_version':ref.get('version'),'status':'deployed',
          'artifact_path':artifact,'evaluation_holdout':'latest 20% of verified actual restaurant sales'
        }
        (ART/metadata).write_text(json.dumps(meta,indent=2),encoding='utf-8')
        # Atomic pointer replacement: a failed write cannot leave a partial pointer.
        temp=ART/'latest.json.tmp'
        temp.write_text(json.dumps({'version':version,'path':artifact,'meta':metadata},indent=2),encoding='utf-8')
        temp.replace(latest)
        report['status']='deployed'; report['deployed_version']=version
        print(f'ACCEPTED and deployed model {version}.')
    else:
        print('REJECTED: candidate did not outperform the deployed model. Existing model remains active.')
    report_path=REPORTS/f'retraining_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
    report_path.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))
    print(f'Retraining report: {report_path}')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
