import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

OBSERVATION_HTTP_URL = os.getenv(
    "OBSERVATION_HTTP_URL",
    "https://beijing-observation-simulator.onrender.com",
).rstrip("/")
OBSERVATION_WS_URL = os.getenv(
    "OBSERVATION_WS_URL",
    "wss://beijing-observation-simulator.onrender.com",
).rstrip("/")

MODEL_PATH = Path(os.getenv("MODEL_PATH", str(BASE_DIR / "artifacts/model.joblib")))
FEATURE_COLUMNS_PATH = Path(
    os.getenv("FEATURE_COLUMNS_PATH", str(BASE_DIR / "artifacts/feature_columns.json"))
)
METRICS_PATH = Path(
    os.getenv("METRICS_PATH", str(BASE_DIR / "artifacts/metrics.json"))
)

BUFFER_HOURS = int(os.getenv("BUFFER_HOURS", "48"))
MIN_LOOKBACK_HOURS = int(os.getenv("MIN_LOOKBACK_HOURS", "24"))
FORECAST_HORIZON = int(os.getenv("FORECAST_HORIZON", "1"))
MODEL_VERSION = os.getenv("MODEL_VERSION", "rf-ensemble-v1")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{(DATA_DIR / 'air_quality.db').as_posix()}",
)
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

SESSION_SECRET = os.getenv("SESSION_SECRET", "air-quality-forecast-secret-2026")
SESSION_COOKIE_NAME = "aq_session_token"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"

DEMO_ADMIN_USER = os.getenv("DEMO_ADMIN_USER", "admin")
DEMO_ADMIN_PASS = os.getenv("DEMO_ADMIN_PASS", "Admin@12345")
DEMO_VIEWER_USER = os.getenv("DEMO_VIEWER_USER", "giangvien")
DEMO_VIEWER_PASS = os.getenv("DEMO_VIEWER_PASS", "Forecast@2026")