import asyncio
from collections import deque
from datetime import datetime, timedelta, timezone
import json
import httpx
import pandas as pd
import websockets

from forecast_app.config import (
    BUFFER_HOURS,
    FORECAST_HORIZON,
    MIN_LOOKBACK_HOURS,
    MODEL_VERSION,
    OBSERVATION_HTTP_URL,
    OBSERVATION_WS_URL,
)
from forecast_app.db import ForecastRecordDB, ObservationRecord, SessionLocal
from forecast_app.feature_builder import build_latest_feature


def _parse_dt(value) -> datetime:
    if isinstance(value, datetime):
        return value.replace(tzinfo=None) if value.tzinfo else value
    dt = pd.to_datetime(value)
    return dt.to_pydatetime().replace(tzinfo=None)


def _to_float(val):
    if val is None:
        return None
    try:
        f = float(val)
        return None if pd.isna(f) else f
    except (TypeError, ValueError):
        return None


class RealtimeState:
    def __init__(self, model_service):
        self.model_service = model_service
        self.buffers: dict[str, deque] = {}
        self.latest_observations: dict[str, dict] = {}
        self.latest_forecasts: dict[str, dict] = {}
        self.session_id: str | None = None
        self.last_sequence: int | None = None
        self.seen_events: set[tuple[str, int]] = set()
        self.consumer_connected: bool = False
        self.last_error: str | None = None
        self.latest_forecast_at: str | None = None
        self.lock = asyncio.Lock()

    def reset_session(self, new_session_id: str) -> None:
        self.session_id = new_session_id
        self.last_sequence = None
        self.seen_events.clear()
        self.buffers.clear()
        self.latest_observations.clear()
        self.latest_forecasts.clear()

    def ready_stations_count(self) -> int:
        return sum(
            1 for buf in self.buffers.values() if len(buf) > MIN_LOOKBACK_HOURS
        )

    def _persist_to_sql(
        self,
        session_id: str,
        sequence: int,
        obs_rows: list[dict],
        forecast_items: list[dict],
    ) -> None:
        db = SessionLocal()
        try:
            for item in obs_rows:
                exists = (
                    db.query(ObservationRecord.id)
                    .filter(
                        ObservationRecord.station == item["station"],
                        ObservationRecord.session_id == session_id,
                        ObservationRecord.sequence == sequence,
                    )
                    .first()
                )
                if not exists:
                    db.add(
                        ObservationRecord(
                            station=item["station"],
                            session_id=session_id,
                            sequence=sequence,
                            source_datetime=_parse_dt(item["source_datetime"]),
                            pm25=_to_float(item.get("pm25")),
                            pm10=_to_float(item.get("pm10")),
                            so2=_to_float(item.get("so2")),
                            no2=_to_float(item.get("no2")),
                            co=_to_float(item.get("co")),
                            o3=_to_float(item.get("o3")),
                            temperature=_to_float(item.get("temperature")),
                            pressure=_to_float(item.get("pressure")),
                            wind_speed=_to_float(item.get("wind_speed")),
                        )
                    )

            for fc in forecast_items:
                exists_fc = (
                    db.query(ForecastRecordDB.id)
                    .filter(
                        ForecastRecordDB.station == fc["station"],
                        ForecastRecordDB.session_id == session_id,
                        ForecastRecordDB.sequence == sequence,
                    )
                    .first()
                )
                if not exists_fc:
                    db.add(
                        ForecastRecordDB(
                            station=fc["station"],
                            session_id=session_id,
                            sequence=sequence,
                            observation_time=_parse_dt(fc["observation_time"]),
                            forecast_time=_parse_dt(fc["forecast_time"]),
                            observed_pm25=_to_float(fc.get("observed_pm25")),
                            predicted_pm25=float(fc["predicted_pm25"]),
                            horizon_hours=int(fc["horizon_hours"]),
                            model_version=fc["model_version"],
                        )
                    )
            db.commit()
        finally:
            db.close()

    async def process_event(self, event: dict) -> None:
        session_id = str(event.get("session_id", "default-session"))
        sequence = int(event.get("sequence", 0))
        source_dt = _parse_dt(event.get("source_datetime", datetime.now(timezone.utc)))
        observations = event.get("observations") or []

        async with self.lock:
            if self.session_id is not None and session_id != self.session_id:
                self.reset_session(session_id)
            elif self.session_id is None:
                self.session_id = session_id

            event_key = (session_id, sequence)
            if event_key in self.seen_events:
                return
            self.seen_events.add(event_key)
            self.last_sequence = sequence

            feature_payloads = []
            meta_payloads = []
            persisted_obs = []

            for raw_obs in observations:
                station = str(raw_obs.get("station", "")).strip()
                if not station:
                    continue

                row = {
                    "station": station,
                    "source_datetime": source_dt,
                    "pm25": _to_float(raw_obs.get("pm25", raw_obs.get("PM2.5"))),
                    "pm10": _to_float(raw_obs.get("pm10", raw_obs.get("PM10"))),
                    "so2": _to_float(raw_obs.get("so2", raw_obs.get("SO2"))),
                    "no2": _to_float(raw_obs.get("no2", raw_obs.get("NO2"))),
                    "co": _to_float(raw_obs.get("co", raw_obs.get("CO"))),
                    "o3": _to_float(raw_obs.get("o3", raw_obs.get("O3"))),
                    "temperature": _to_float(
                        raw_obs.get("temperature", raw_obs.get("TEMP"))
                    ),
                    "pressure": _to_float(raw_obs.get("pressure", raw_obs.get("PRES"))),
                    "dew_point": _to_float(raw_obs.get("dew_point", raw_obs.get("DEWP"))),
                    "rain": _to_float(raw_obs.get("rain", raw_obs.get("RAIN"))),
                    "wind_speed": _to_float(
                        raw_obs.get("wind_speed", raw_obs.get("WSPM"))
                    ),
                }

                if station not in self.buffers:
                    self.buffers[station] = deque(maxlen=max(BUFFER_HOURS, 72))

                buf = self.buffers[station]
                buf.append(row)

                # Forward-fill trong buffer của từng trạm cho các biến đo thiếu
                df_buf = pd.DataFrame(list(buf)).sort_values("source_datetime")
                fill_cols = [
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
                df_buf[fill_cols] = df_buf[fill_cols].ffill()
                cleaned_records = df_buf.to_dict(orient="records")
                buf.clear()
                buf.extend(cleaned_records[-buf.maxlen :])

                latest_clean = cleaned_records[-1]
                obs_entry = {
                    "station": station,
                    "source_datetime": source_dt.isoformat(),
                    "session_id": session_id,
                    "sequence": sequence,
                    "pm25": latest_clean.get("pm25"),
                    "pm10": latest_clean.get("pm10"),
                    "so2": latest_clean.get("so2"),
                    "no2": latest_clean.get("no2"),
                    "co": latest_clean.get("co"),
                    "o3": latest_clean.get("o3"),
                    "temperature": latest_clean.get("temperature"),
                    "pressure": latest_clean.get("pressure"),
                    "wind_speed": latest_clean.get("wind_speed"),
                }
                self.latest_observations[station] = obs_entry
                persisted_obs.append(obs_entry)

                feat = build_latest_feature(df_buf, min_rows=MIN_LOOKBACK_HOURS + 1)
                if feat is not None:
                    feature_payloads.append(feat.to_dict())
                    meta_payloads.append((station, source_dt, latest_clean.get("pm25")))

            forecast_items = []
            if feature_payloads and self.model_service.loaded:
                preds = self.model_service.predict(feature_payloads)
                now_iso = datetime.now(timezone.utc).isoformat()
                for (station, obs_dt, obs_pm25), pred_val in zip(meta_payloads, preds):
                    fc_item = {
                        "station": station,
                        "observation_time": obs_dt.isoformat(),
                        "forecast_time": (obs_dt + timedelta(hours=FORECAST_HORIZON)).isoformat(),
                        "observed_pm25": obs_pm25,
                        "predicted_pm25": round(float(pred_val), 2),
                        "horizon_hours": FORECAST_HORIZON,
                        "model_version": self.model_service.model_version,
                        "source_session_id": session_id,
                        "source_sequence": sequence,
                    }
                    self.latest_forecasts[station] = fc_item
                    forecast_items.append(fc_item)
                self.latest_forecast_at = now_iso

            self._persist_to_sql(session_id, sequence, persisted_obs, forecast_items)


async def _fetch_initial_live(state: RealtimeState) -> None:
    url = f"{OBSERVATION_HTTP_URL}/api/v1/live"
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict) and "observations" in data:
            await state.process_event(data)
        elif isinstance(data, dict) and "history" in data:
            for item in data["history"]:
                await state.process_event(item)


async def consume_forever(state: RealtimeState) -> None:
    backoff = 2.0
    ws_endpoint = f"{OBSERVATION_WS_URL}/ws/v1/live"

    while True:
        try:
            await _fetch_initial_live(state)
            async with websockets.connect(ws_endpoint, ping_interval=20, ping_timeout=20) as ws:
                async with state.lock:
                    state.consumer_connected = True
                    state.last_error = None
                backoff = 2.0

                async for raw_msg in ws:
                    msg = json.loads(raw_msg)
                    if isinstance(msg, dict) and "observations" in msg:
                        await state.process_event(msg)
                    elif isinstance(msg, dict) and "event" in msg and isinstance(msg["event"], dict):
                        await state.process_event(msg["event"])
        except asyncio.CancelledError:
            async with state.lock:
                state.consumer_connected = False
            raise
        except Exception as exc:
            async with state.lock:
                state.consumer_connected = False
                state.last_error = str(exc)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 1.5, 20.0)