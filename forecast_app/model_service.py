import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd


class ModelService:
    def __init__(
        self,
        model_path: Path,
        feature_columns_path: Path,
        metrics_path: Path,
        model_version: str,
    ):
        self.model_version = model_version
        self.model = None
        self.feature_columns: list[str] = []
        self.metrics: dict = {}
        self.loaded = False

        if feature_columns_path.exists():
            self.feature_columns = json.loads(feature_columns_path.read_text(encoding="utf-8"))
        if metrics_path.exists():
            self.metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        if model_path.exists():
            self.model = joblib.load(model_path)
            self.loaded = True

    def predict(self, feature_rows: list[dict]) -> list[float]:
        if not self.loaded or self.model is None or not feature_rows:
            return []
        df = pd.DataFrame(feature_rows)
        for col in self.feature_columns:
            if col not in df.columns:
                df[col] = "" if col == "station" else 0.0
        ordered_df = df[self.feature_columns]
        predictions = self.model.predict(ordered_df)
        return np.clip(predictions, 0.0, None).astype(float).tolist()