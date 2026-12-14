from datetime import datetime
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6, max_length=128)


class ForecastItem(BaseModel):
    station: str
    observation_time: datetime
    forecast_time: datetime
    observed_pm25: float | None
    predicted_pm25: float
    horizon_hours: int
    model_version: str
    source_session_id: str | None
    source_sequence: int | None


class LatestForecastsPayload(BaseModel):
    status: str
    generated_at: datetime
    session_id: str | None
    last_sequence: int | None
    ready_stations: int
    total_stations: int
    count: int
    forecasts: list[ForecastItem]