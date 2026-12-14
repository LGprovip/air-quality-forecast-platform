import numpy as np
import pandas as pd

LAGS = [1, 2, 3, 6, 12, 24]
WINDOWS = [3, 6, 12, 24]


def build_latest_feature(station_frame: pd.DataFrame, min_rows: int = 25) -> pd.Series | None:
    if station_frame is None or len(station_frame) < min_rows:
        return None

    frame = station_frame.sort_values("source_datetime").reset_index(drop=True)
    latest = frame.iloc[-1].copy()
    ts = pd.Timestamp(latest["source_datetime"])
    dow = ts.dayofweek
    month = ts.month

    latest["hour_sin"] = np.sin(2 * np.pi * ts.hour / 24)
    latest["hour_cos"] = np.cos(2 * np.pi * ts.hour / 24)
    latest["dow_sin"] = np.sin(2 * np.pi * dow / 7)
    latest["dow_cos"] = np.cos(2 * np.pi * dow / 7)
    latest["month_sin"] = np.sin(2 * np.pi * (month - 1) / 12)
    latest["month_cos"] = np.cos(2 * np.pi * (month - 1) / 12)

    for lag in LAGS:
        latest[f"pm25_lag_{lag}"] = float(frame["pm25"].iloc[-1 - lag])

    for window in WINDOWS:
        past = frame["pm25"].iloc[-1 - window : -1]
        latest[f"pm25_roll_mean_{window}"] = float(past.mean())
        std_val = past.std()
        latest[f"pm25_roll_std_{window}"] = float(0.0 if pd.isna(std_val) else std_val)

    return latest