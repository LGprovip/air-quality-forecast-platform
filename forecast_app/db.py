from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    DateTime,
    Float,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import declarative_base, sessionmaker

from forecast_app.config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
Base = declarative_base()


class UserAccount(Base):
    __tablename__ = "user_accounts"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    password_hash = Column(String(256), nullable=False)
    full_name = Column(String(120), nullable=False, default="Người dùng hệ thống")
    role = Column(String(24), nullable=False, default="viewer")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class ObservationRecord(Base):
    __tablename__ = "observation_records"
    __table_args__ = (
        UniqueConstraint("station", "session_id", "sequence", name="uq_obs_station_session_seq"),
    )

    id = Column(Integer, primary_key=True, index=True)
    station = Column(String(64), nullable=False, index=True)
    session_id = Column(String(128), nullable=False, index=True)
    sequence = Column(Integer, nullable=False)
    source_datetime = Column(DateTime, nullable=False, index=True)
    pm25 = Column(Float, nullable=True)
    pm10 = Column(Float, nullable=True)
    so2 = Column(Float, nullable=True)
    no2 = Column(Float, nullable=True)
    co = Column(Float, nullable=True)
    o3 = Column(Float, nullable=True)
    temperature = Column(Float, nullable=True)
    pressure = Column(Float, nullable=True)
    wind_speed = Column(Float, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


class ForecastRecordDB(Base):
    __tablename__ = "forecast_records"
    __table_args__ = (
        UniqueConstraint("station", "session_id", "sequence", name="uq_fc_station_session_seq"),
    )

    id = Column(Integer, primary_key=True, index=True)
    station = Column(String(64), nullable=False, index=True)
    session_id = Column(String(128), nullable=False, index=True)
    sequence = Column(Integer, nullable=False)
    observation_time = Column(DateTime, nullable=False, index=True)
    forecast_time = Column(DateTime, nullable=False, index=True)
    observed_pm25 = Column(Float, nullable=True)
    predicted_pm25 = Column(Float, nullable=False)
    horizon_hours = Column(Integer, nullable=False, default=1)
    model_version = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)


def init_db() -> None:
    Base.metadata.create_all(bind=engine)