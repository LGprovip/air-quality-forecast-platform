import json
import time
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (
    ExtraTreesRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
    StackingRegressor,
    VotingRegressor,
)
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import KFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

INPUT_PATH = Path("data/training_features.parquet")
ARTIFACTS_DIR = Path("artifacts")
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

TRAIN_END = pd.Timestamp("2015-12-31 23:00:00")
VALID_END = pd.Timestamp("2016-08-31 23:00:00")

FEATURE_COLUMNS = [
    "station",
    "hour_sin",
    "hour_cos",
    "dow_sin",
    "dow_cos",
    "month_sin",
    "month_cos",
    "pm25",
    "pm10",
    "so2",
    "no2",
    "co",
    "o3",
    "temperature",
    "pressure",
    "dew_point",
    "rain",
    "wind_speed",
    "pm25_lag_1",
    "pm25_lag_2",
    "pm25_lag_3",
    "pm25_lag_6",
    "pm25_lag_12",
    "pm25_lag_24",
    "pm25_roll_mean_3",
    "pm25_roll_std_3",
    "pm25_roll_mean_6",
    "pm25_roll_std_6",
    "pm25_roll_mean_12",
    "pm25_roll_std_12",
    "pm25_roll_mean_24",
    "pm25_roll_std_24",
]


def calc_metrics(y_true, y_pred) -> dict:
    pred = np.clip(np.asarray(y_pred, dtype=float), 0.0, None)
    return {
        "mae": round(float(mean_absolute_error(y_true, pred)), 4),
        "rmse": round(float(mean_squared_error(y_true, pred) ** 0.5), 4),
        "r2": round(float(r2_score(y_true, pred)), 4),
    }


def main() -> None:
    t_start = time.time()
    print("[1/5] Đang đọc dữ liệu training_features.parquet...", flush=True)
    df = pd.read_parquet(INPUT_PATH)
    dt = pd.to_datetime(df["source_datetime"])

    train_df = df[dt <= TRAIN_END]
    valid_df = df[(dt > TRAIN_END) & (dt <= VALID_END)]
    test_df = df[dt > VALID_END]

    # Lấy mẫu đều theo thời gian để huấn luyện nhanh trên laptop mà vẫn giữ đủ 12 trạm & chu kỳ mùa
    train_sub = train_df.iloc[::4].copy()
    print(f"      Train gốc: {len(train_df)} | Train rút gọn: {len(train_sub)} | Valid: {len(valid_df)} | Test: {len(test_df)}", flush=True)

    categorical = ["station"]
    numeric = [c for c in FEATURE_COLUMNS if c not in categorical]

    preprocessor = ColumnTransformer(
        transformers=[
            ("station", OneHotEncoder(handle_unknown="ignore"), categorical),
            ("numeric", "passthrough", numeric),
        ]
    )

    rf = RandomForestRegressor(
        n_estimators=40,
        max_depth=12,
        min_samples_leaf=5,
        max_features=0.7,
        n_jobs=2,
        random_state=42,
    )
    extra = ExtraTreesRegressor(
        n_estimators=40,
        max_depth=12,
        min_samples_leaf=5,
        n_jobs=2,
        random_state=42,
    )
    hgb = HistGradientBoostingRegressor(
        max_iter=150,
        learning_rate=0.06,
        max_leaf_nodes=31,
        random_state=42,
    )

    candidates = {
        "random_forest": Pipeline([("preprocessor", preprocessor), ("model", rf)]),
        "voting": Pipeline(
            [
                ("preprocessor", preprocessor),
                (
                    "model",
                    VotingRegressor(
                        estimators=[("rf", rf), ("extra", extra), ("hgb", hgb)],
                        weights=[0.4, 0.35, 0.25],
                        n_jobs=1,
                    ),
                ),
            ]
        ),
        "stacking": Pipeline(
            [
                ("preprocessor", preprocessor),
                (
                    "model",
                    StackingRegressor(
                        estimators=[("rf", rf), ("extra", extra), ("hgb", hgb)],
                        final_estimator=Ridge(alpha=1.0),
                        cv=KFold(n_splits=2),
                        n_jobs=1,
                        passthrough=False,
                    ),
                ),
            ]
        ),
    }

    baseline_valid = calc_metrics(valid_df["pm25_target"], valid_df["pm25_lag_1"])
    validation_results = [{"model": "baseline_lag1", **baseline_valid}]

    step = 2
    for name, pipe in candidates.items():
        t0 = time.time()
        print(f"[{step}/5] Đang huấn luyện mô hình: {name}...", flush=True)
        pipe.fit(train_sub[FEATURE_COLUMNS], train_sub["pm25_target"])
        preds_valid = pipe.predict(valid_df[FEATURE_COLUMNS])
        metrics = calc_metrics(valid_df["pm25_target"], preds_valid)
        validation_results.append({"model": name, **metrics})
        print(f"      -> Xong {name} sau {time.time() - t0:.1f}s | Valid RMSE={metrics['rmse']}, MAE={metrics['mae']}, R2={metrics['r2']}", flush=True)
        step += 1

    val_table = pd.DataFrame(validation_results).sort_values("rmse")
    print("\n=== BẢNG SO SÁNH VALIDATION ===", flush=True)
    print(val_table.to_string(index=False), flush=True)

    best_model_name = val_table[val_table["model"] != "baseline_lag1"].iloc[0]["model"]
    best_pipeline = candidates[best_model_name]

    print(f"\n[5/5] Đang fit lại mô hình tốt nhất ({best_model_name}) trên train + valid...", flush=True)
    train_valid_sub = pd.concat([train_df, valid_df], ignore_index=True).iloc[::3].copy()
    best_pipeline.fit(train_valid_sub[FEATURE_COLUMNS], train_valid_sub["pm25_target"])

    test_metrics = calc_metrics(test_df["pm25_target"], best_pipeline.predict(test_df[FEATURE_COLUMNS]))
    per_station = {}
    for st, grp in test_df.groupby("station"):
        per_station[st] = calc_metrics(grp["pm25_target"], best_pipeline.predict(grp[FEATURE_COLUMNS]))

    joblib.dump(best_pipeline, ARTIFACTS_DIR / "model.joblib", compress=3)
    (ARTIFACTS_DIR / "feature_columns.json").write_text(
        json.dumps(FEATURE_COLUMNS, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    summary = {
        "best_model": best_model_name,
        "train_range": "2013-03-01 to 2015-12-31",
        "validation_range": "2016-01-01 to 2016-08-31",
        "test_range": "2016-09-01 to 2017-02-28",
        "validation": validation_results,
        "test_overall": test_metrics,
        "test_per_station": per_station,
    }
    (ARTIFACTS_DIR / "metrics.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"HOÀN TẤT sau {time.time() - t_start:.1f}s! Đã lưu artifacts/model.joblib ({best_model_name}), Test RMSE={test_metrics['rmse']}.", flush=True)


if __name__ == "__main__":
    main()