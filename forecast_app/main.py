import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Query, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from forecast_app.auth import (
    authenticate_user,
    create_session_token,
    get_current_user,
    register_user,
    require_auth_api,
    seed_users,
)
from forecast_app.config import (
    BASE_DIR,
    BUFFER_HOURS,
    COOKIE_SECURE,
    FEATURE_COLUMNS_PATH,
    FORECAST_HORIZON,
    METRICS_PATH,
    MIN_LOOKBACK_HOURS,
    MODEL_PATH,
    MODEL_VERSION,
    SESSION_COOKIE_NAME,
)
from forecast_app.consumer import RealtimeState, consume_forever
from forecast_app.db import ForecastRecordDB, SessionLocal, init_db
from forecast_app.model_service import ModelService
from forecast_app.schemas import LoginRequest, RegisterRequest


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    seed_users()

    model_svc = ModelService(
        model_path=MODEL_PATH,
        feature_columns_path=FEATURE_COLUMNS_PATH,
        metrics_path=METRICS_PATH,
        model_version=MODEL_VERSION,
    )
    rt_state = RealtimeState(model_svc)
    consumer_task = asyncio.create_task(consume_forever(rt_state))

    app.state.model_service = model_svc
    app.state.rt_state = rt_state
    app.state.consumer_task = consumer_task

    try:
        yield
    finally:
        consumer_task.cancel()
        try:
            await consumer_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="Air Quality Forecast Service",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "forecast_app/static")),
    name="static",
)
templates = Jinja2Templates(directory=str(BASE_DIR / "forecast_app/templates"))


def _attach_session_cookie(response: JSONResponse, token: str) -> JSONResponse:
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=86400,
    )
    return response


@app.get("/register", include_in_schema=False)
def register_page(request: Request):
    if get_current_user(request):
        return RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse(request=request, name="register.html")


@app.post("/api/auth/register")
def api_register(payload: RegisterRequest):
    user = register_user(payload.username, payload.password, payload.full_name)
    token = create_session_token(user.username, user.full_name, user.role)
    response = JSONResponse(
        {
            "ok": True,
            "user": {
                "username": user.username,
                "full_name": user.full_name,
                "role": user.role,
            },
        },
        status_code=status.HTTP_201_CREATED,
    )
    return _attach_session_cookie(response, token)


@app.get("/login", include_in_schema=False)
def login_page(request: Request):
    if get_current_user(request):
        return RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse(request=request, name="login.html")


@app.post("/api/auth/login")
def api_login(payload: LoginRequest):
    user = authenticate_user(payload.username, payload.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tên đăng nhập hoặc mật khẩu không đúng.",
        )
    token = create_session_token(user.username, user.full_name, user.role)
    response = JSONResponse(
        {
            "ok": True,
            "user": {
                "username": user.username,
                "full_name": user.full_name,
                "role": user.role,
            },
        }
    )
    return _attach_session_cookie(response, token)


@app.post("/api/auth/logout")
def api_logout():
    response = JSONResponse({"ok": True})
    response.delete_cookie(key=SESSION_COOKIE_NAME)
    return response


@app.get("/logout", include_in_schema=False)
def logout_redirect():
    response = RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    response.delete_cookie(key=SESSION_COOKIE_NAME)
    return response


@app.get("/api/auth/me")
def auth_me(request: Request):
    user = get_current_user(request)
    if not user:
        return {"authenticated": False, "user": None}
    return {"authenticated": True, "user": user}


@app.get("/", include_in_schema=False)
def dashboard_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_302_FOUND)
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"user": user},
    )


@app.get("/health")
def health_check(request: Request):
    rt: RealtimeState = request.app.state.rt_state
    ms: ModelService = request.app.state.model_service
    ready_count = rt.ready_stations_count()
    total_stations = max(len(rt.buffers), 12)
    service_status = "ok" if (ms.loaded and ready_count > 0) else "warming_up"

    return {
        "status": service_status,
        "model_loaded": ms.loaded,
        "consumer_connected": rt.consumer_connected,
        "source_session_id": rt.session_id,
        "last_sequence": rt.last_sequence,
        "buffer_ready_stations": ready_count,
        "total_stations": total_stations,
        "min_lookback_hours": MIN_LOOKBACK_HOURS,
        "buffer_hours": BUFFER_HOURS,
        "latest_forecast_at": rt.latest_forecast_at,
        "last_error": rt.last_error,
    }


@app.get("/api/v1/model")
def model_info(request: Request):
    require_auth_api(request)
    ms: ModelService = request.app.state.model_service
    return {
        "model_version": ms.model_version,
        "model_loaded": ms.loaded,
        "horizon_hours": FORECAST_HORIZON,
        "feature_count": len(ms.feature_columns),
        "metrics": ms.metrics,
    }


@app.get("/api/v1/status")
def stream_status(request: Request):
    require_auth_api(request)
    rt: RealtimeState = request.app.state.rt_state
    return {
        "session_id": rt.session_id,
        "last_sequence": rt.last_sequence,
        "consumer_connected": rt.consumer_connected,
        "ready_stations": rt.ready_stations_count(),
        "buffered_stations": len(rt.buffers),
        "latest_forecast_at": rt.latest_forecast_at,
        "last_error": rt.last_error,
    }


@app.get("/api/v1/observations/latest")
def latest_observations(request: Request):
    require_auth_api(request)
    rt: RealtimeState = request.app.state.rt_state
    items = sorted(rt.latest_observations.values(), key=lambda x: x["station"])
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "count": len(items),
        "observations": items,
    }


@app.get("/api/v1/forecasts/latest")
def latest_forecasts(request: Request):
    require_auth_api(request)
    rt: RealtimeState = request.app.state.rt_state
    items = sorted(rt.latest_forecasts.values(), key=lambda x: x["station"])
    ready_count = rt.ready_stations_count()
    total_stations = max(len(rt.buffers), 12)
    status_label = "ready" if items else "warming_up"

    return {
        "status": status_label,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "session_id": rt.session_id,
        "last_sequence": rt.last_sequence,
        "ready_stations": ready_count,
        "total_stations": total_stations,
        "count": len(items),
        "forecasts": items,
    }


@app.get("/api/v1/forecasts/{station}")
def station_forecast(station: str, request: Request):
    require_auth_api(request)
    rt: RealtimeState = request.app.state.rt_state
    match = rt.latest_forecasts.get(station)
    if not match:
        for k, v in rt.latest_forecasts.items():
            if k.lower() == station.lower():
                match = v
                break
    if not match:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Chưa có dữ liệu dự báo cho trạm '{station}' (có thể đang warming_up).",
        )
    return match


@app.get("/api/v1/history/forecasts")
def forecast_history(
    request: Request,
    station: str | None = Query(default=None),
    limit: int = Query(default=60, ge=1, le=500),
):
    require_auth_api(request)
    db = SessionLocal()
    try:
        q = db.query(ForecastRecordDB)
        if station and station != "ALL":
            q = q.filter(ForecastRecordDB.station == station)
        rows = q.order_by(ForecastRecordDB.id.desc()).limit(limit).all()
        return {
            "count": len(rows),
            "records": [
                {
                    "id": r.id,
                    "station": r.station,
                    "session_id": r.session_id,
                    "sequence": r.sequence,
                    "observation_time": r.observation_time.isoformat(),
                    "forecast_time": r.forecast_time.isoformat(),
                    "observed_pm25": r.observed_pm25,
                    "predicted_pm25": r.predicted_pm25,
                    "horizon_hours": r.horizon_hours,
                    "model_version": r.model_version,
                }
                for r in reversed(rows)
            ],
        }
    finally:
        db.close()