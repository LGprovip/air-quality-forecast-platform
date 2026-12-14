import glob
from pathlib import Path
import numpy as np
import pandas as pd

INPUT_GLOB = "data/PRSA_Data_*.csv"
OUTPUT = Path("data/training_features.parquet")
HORIZON = 1


def main() -> None:
    files = sorted(glob.glob(INPUT_GLOB))
    if not files:
        files = sorted(glob.glob("PRSA_Data_*.csv"))
    if not files:
        raise FileNotFoundError("Không tìm thấy file PRSA_Data_*.csv.")

    frames = []
    for file_path in files:
        df_station = pd.read_csv(file_path)
        df_station["source_datetime"] = pd.to_datetime(
            df_station[["year", "month", "day", "hour"]]
        )
        df_station = df_station.rename(
            columns={
                "PM2.5": "pm25",
                "PM10": "pm10",
                "SO2": "so2",
                "NO2": "no2",
                "CO": "co",
                "O3": "o3",
                "TEMP": "temperature",
                "PRES": "pressure",
                "DEWP": "dew_point",
                "RAIN": "rain",
                "WSPM": "wind_speed",
            }
        )
        frames.append(df_station)

    df = pd.concat(frames, ignore_index=True)
    df = df.sort_values(["station", "source_datetime"]).reset_index(drop=True)

    measurements = [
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
    ]
    # Chỉ nội suy tiến trong từng trạm, không dùng dữ liệu tương lai
    df[measurements] = df.groupby("station")[measurements].ffill()

    dt = df["source_datetime"]
    df["hour"] = dt.dt.hour
    df["day_of_week"] = dt.dt.dayofweek
    df["month"] = dt.dt.month

    df["hour_sin"] = np.sin(2 * np.pi * df["hour"] / 24)
    df["hour_cos"] = np.cos(2 * np.pi * df["hour"] / 24)
    df["dow_sin"] = np.sin(2 * np.pi * df["day_of_week"] / 7)
    df["dow_cos"] = np.cos(2 * np.pi * df["day_of_week"] / 7)
    df["month_sin"] = np.sin(2 * np.pi * (df["month"] - 1) / 12)
    df["month_cos"] = np.cos(2 * np.pi * (df["month"] - 1) / 12)

    grouped = df.groupby("station", group_keys=False)
    for lag in [1, 2, 3, 6, 12, 24]:
        df[f"pm25_lag_{lag}"] = grouped["pm25"].shift(lag)

    # Shift 1 trước khi rolling để không đưa pm25 hiện tại vào cửa sổ quá khứ
    past_pm25 = grouped["pm25"].shift(1)
    for window in [3, 6, 12, 24]:
        df[f"pm25_roll_mean_{window}"] = (
            past_pm25.groupby(df["station"])
            .rolling(window)
            .mean()
            .reset_index(level=0, drop=True)
        )
        df[f"pm25_roll_std_{window}"] = (
            past_pm25.groupby(df["station"])
            .rolling(window)
            .std()
            .reset_index(level=0, drop=True)
        )

    df["pm25_target"] = grouped["pm25"].shift(-HORIZON)
    df = df.dropna().reset_index(drop=True)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUTPUT, index=False)
    print(f"Đã lưu {OUTPUT} với {len(df)} dòng và {df.shape[1]} cột.")


if __name__ == "__main__":
    main()