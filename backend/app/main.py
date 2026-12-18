
from __future__ import annotations

import asyncio
import logging
import os
import re
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

# =========================================================
# CONFIGURATION
# =========================================================

load_dotenv()

LAT = float(os.getenv("SITE_LATITUDE", "14.10"))
LON = float(os.getenv("SITE_LONGITUDE", "77.26"))

SITE_NAME = os.getenv("SITE_NAME", "Pavagada Solar Park")
SITE_REGION = os.getenv(
    "SITE_REGION",
    "Tumakuru district, Karnataka, India",
)
SITE_CAPACITY_MW = float(os.getenv("SITE_CAPACITY_MW", "2050"))

IST = ZoneInfo("Asia/Kolkata")

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")

# New Supabase secret key is preferred.
# Legacy service-role JWT remains supported.
SUPABASE_SECRET_KEY = (
    os.getenv("SUPABASE_SECRET_KEY", "").strip()
    or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
)

SUPABASE_CONFIGURED = bool(
    SUPABASE_URL and SUPABASE_SECRET_KEY
)

SNAPSHOT_INTERVAL_MINUTES = max(
    15,
    int(os.getenv("SNAPSHOT_INTERVAL_MINUTES", "30")),
)

logger = logging.getLogger("pviq")
logging.basicConfig(level=logging.INFO)

# =========================================================
# FASTAPI APPLICATION
# =========================================================

app = FastAPI(
    title="Pavagada Renewable Intelligence API",
    version="1.2.0",
    description=(
        "Real-data weather, solar resource, PV estimation, and PV model "
        "endpoints for the Pavagada Solar Park case study."
    ),
)

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================================================
# BACKGROUND TASK MANAGEMENT
# =========================================================

_ingestion_task: asyncio.Task | None = None
_ingestion_stop = asyncio.Event()

# =========================================================
# CACHE
# =========================================================

_cache: dict[str, tuple[datetime, Any]] = {}
_cache_locks: dict[str, asyncio.Lock] = {}


def cache_get(key: str, ttl_seconds: int):
    item = _cache.get(key)

    if item and (
        datetime.utcnow() - item[0]
    ).total_seconds() < ttl_seconds:
        return item[1]

    return None


def cache_set(key: str, value: Any):
    _cache[key] = (datetime.utcnow(), value)


def get_lock(key: str):
    if key not in _cache_locks:
        _cache_locks[key] = asyncio.Lock()

    return _cache_locks[key]


# =========================================================
# EXTERNAL HTTP REQUESTS
# =========================================================

async def fetch_json(
    url: str,
    params: dict | None = None,
    timeout: float = 25,
):
    async with httpx.AsyncClient(
        timeout=timeout,
        headers={
            "User-Agent": "Pavagada-Renewable-Intelligence/1.1"
        },
    ) as client:

        response = await client.get(
            url,
            params=params,
        )

        response.raise_for_status()
        return response.json()


# =========================================================
# SITE INFORMATION
# =========================================================

def site_info():
    return {
        "name": SITE_NAME,
        "region": SITE_REGION,
        "latitude": LAT,
        "longitude": LON,
        "timezone": "Asia/Kolkata",
        "capacity_mw": SITE_CAPACITY_MW,
        "capacity_note": (
            "Park-level nameplate capacity reference. "
            "Actual plant-level telemetry is not connected."
        ),
    }


# =========================================================
# OPEN-METEO FORECAST
# =========================================================

async def open_meteo_forecast():

    cached = cache_get("forecast", 900)

    if cached is not None:
        return cached

    async with get_lock("forecast"):

        cached = cache_get("forecast", 900)

        if cached is not None:
            return cached

        params = {
            "latitude": LAT,
            "longitude": LON,
            "timezone": "Asia/Kolkata",
            "forecast_days": 7,

            "current": (
                "temperature_2m,relative_humidity_2m,"
                "apparent_temperature,precipitation,"
                "weather_code,cloud_cover,wind_speed_10m,"
                "wind_direction_10m,shortwave_radiation"
            ),

            "hourly": (
                "temperature_2m,relative_humidity_2m,"
                "precipitation,cloud_cover,wind_speed_10m,"
                "wind_direction_10m,shortwave_radiation,"
                "direct_radiation,diffuse_radiation,"
                "direct_normal_irradiance"
            ),

            "daily": (
                "weather_code,temperature_2m_max,"
                "temperature_2m_min,precipitation_sum,"
                "wind_speed_10m_max,sunshine_duration,"
                "shortwave_radiation_sum"
            ),
        }

        data = await fetch_json(
            "https://api.open-meteo.com/v1/forecast",
            params,
        )

        data["_source"] = {
            "provider": "Open-Meteo Forecast API",
            "retrieved_at": datetime.now(IST).isoformat(),
            "kind": "forecast and current model data",
        }

        cache_set("forecast", data)

        return data


# =========================================================
# OPEN-METEO HISTORICAL WEATHER
# =========================================================

async def open_meteo_history(days: int = 7):

    days = max(1, min(days, 30))
    key = f"history:{days}"

    cached = cache_get(key, 21600)

    if cached is not None:
        return cached

    async with get_lock(key):

        cached = cache_get(key, 21600)

        if cached is not None:
            return cached

        end = datetime.now(IST).date() - timedelta(days=1)
        start = end - timedelta(days=days - 1)

        params = {
            "latitude": LAT,
            "longitude": LON,
            "timezone": "Asia/Kolkata",
            "start_date": start.isoformat(),
            "end_date": end.isoformat(),

            "hourly": (
                "temperature_2m,relative_humidity_2m,"
                "precipitation,cloud_cover,wind_speed_10m,"
                "wind_direction_10m,shortwave_radiation,"
                "direct_radiation,diffuse_radiation,"
                "direct_normal_irradiance"
            ),

            "daily": (
                "temperature_2m_max,temperature_2m_min,"
                "precipitation_sum,wind_speed_10m_max,"
                "sunshine_duration,shortwave_radiation_sum"
            ),
        }

        data = await fetch_json(
            "https://archive-api.open-meteo.com/v1/archive",
            params,
        )

        data["_source"] = {
            "provider": "Open-Meteo Historical Weather API",
            "retrieved_at": datetime.now(IST).isoformat(),
            "kind": "historical weather reanalysis",
        }

        cache_set(key, data)

        return data


# =========================================================
# PVGIS SOLAR MODEL
# =========================================================

async def pvgis_series(
    peakpower: float = 1000,
    loss: float = 14,
    angle: float = 15,
    aspect: float = 0,
    year: int = 2023,
):

    peakpower = max(1, min(peakpower, 50000))
    loss = max(0, min(loss, 50))
    angle = max(0, min(angle, 90))
    aspect = max(-180, min(aspect, 180))
    year = max(2005, min(year, 2023))

    key = f"pvgis:{peakpower}:{loss}:{angle}:{aspect}:{year}"

    cached = cache_get(key, 43200)

    if cached is not None:
        return cached

    params = {
        "lat": LAT,
        "lon": LON,
        "startyear": year,
        "endyear": year,
        "pvcalculation": 1,
        "peakpower": peakpower,
        "loss": loss,
        "trackingtype": 0,
        "angle": angle,
        "aspect": aspect,
        "mountingplace": "free",
        "outputformat": "json",
    }

    data = await fetch_json(
        "https://re.jrc.ec.europa.eu/api/v5_3/seriescalc",
        params,
        timeout=40,
    )

    outputs = data.get("outputs", {})

    hourly = (
        outputs.get("hourly", [])
        or outputs.get(" hourly", [])
    )

    result = {
        "source": "PVGIS — European Commission Joint Research Centre",
        "model_year": year,
        "location": site_info(),

        "system": {
            "peakpower_kwp": peakpower,
            "loss_percent": loss,
            "tilt_degrees": angle,
            "azimuth_degrees_from_south": aspect,
            "tracking": "fixed",
        },

        "totals": outputs.get("totals", {}),
        "hourly": hourly,
        "raw_outputs": outputs,
        "meta": data.get("meta", {}),

        "retrieved_at": datetime.now(IST).isoformat(),

        "data_label": (
            "PVGIS historical-weather-based PV simulation "
            "— NOT actual plant generation"
        ),
    }

    cache_set(key, result)

    return result


# =========================================================
# NASA POWER
# =========================================================

async def nasa_power(
    start: str | None = None,
    end: str | None = None,
):

    end_date = datetime.now(IST).date() - timedelta(days=2)
    start_date = end_date - timedelta(days=29)

    start = start or start_date.strftime("%Y%m%d")
    end = end or end_date.strftime("%Y%m%d")

    key = f"nasa:{start}:{end}"

    cached = cache_get(key, 43200)

    if cached is not None:
        return cached

    params = {
        "parameters": "ALLSKY_SFC_SW_DWN,T2M,RH2M,WS10M",
        "community": "RE",
        "longitude": LON,
        "latitude": LAT,
        "start": start,
        "end": end,
        "format": "JSON",
    }

    data = await fetch_json(
        "https://power.larc.nasa.gov/api/temporal/hourly/point",
        params,
        timeout=45,
    )

    result = {
        "data": data,
        "source": "NASA POWER",
        "retrieved_at": datetime.now(IST).isoformat(),
        "location": site_info(),
        "parameters": params["parameters"],
    }

    cache_set(key, result)

    return result


# =========================================================
# SUPABASE AUTHENTICATION
# =========================================================

def supabase_headers(prefer: str | None = None):

    if not SUPABASE_CONFIGURED:
        raise RuntimeError(
            "Supabase is not configured. "
            "Check SUPABASE_URL and SUPABASE_SECRET_KEY."
        )

    key = SUPABASE_SECRET_KEY

    headers = {
        "apikey": key,
        "Content-Type": "application/json",
    }

    # New Supabase secret keys use the sb_secret_ format.
    # Do not send these non-JWT keys as a Bearer JWT.
    #
    # Legacy service-role keys are JWTs and require
    # the Authorization header.

    if not key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {key}"

    if prefer:
        headers["Prefer"] = prefer

    return headers


# =========================================================
# SUPABASE REST REQUEST
# =========================================================

async def supabase_request(
    method: str,
    table: str,
    *,
    params: dict | None = None,
    json: Any = None,
    prefer: str | None = None,
):

    if not SUPABASE_CONFIGURED:
        raise RuntimeError("Supabase is not configured.")

    url = f"{SUPABASE_URL}/rest/v1/{table}"

    try:

        async with httpx.AsyncClient(timeout=30) as client:

            response = await client.request(
                method,
                url,
                params=params,
                json=json,
                headers=supabase_headers(prefer),
            )

            response.raise_for_status()

            if response.status_code == 204 or not response.content:
                return None

            return response.json()

    except httpx.HTTPStatusError as exc:

        # Log the actual Supabase response without
        # exposing API keys or passwords.

        logger.error(
            "Supabase HTTP error: %s",
            exc.response.status_code,
        )

        logger.error(
            "Supabase response body: %s",
            exc.response.text[:2000],
        )

        raise

    except httpx.RequestError as exc:

        logger.error(
            "Supabase connection error: %s",
            str(exc),
        )

        raise


# =========================================================
# WEATHER SNAPSHOT PERSISTENCE
# =========================================================

async def persist_weather_snapshot(weather: dict):

    if not SUPABASE_CONFIGURED:
        return {
            "enabled": False,
            "saved": False,
            "message": (
                "Supabase is not configured. "
                "Set SUPABASE_URL and SUPABASE_SECRET_KEY."
            ),
        }

    snapshot = {
        "site_name": SITE_NAME,

        "observed_at": (
            weather.get("current", {}).get("time")
        ),

        "retrieved_at": (
            weather.get("_source", {}).get("retrieved_at")
        ),

        "payload": {
            "current": weather.get("current", {}),
            "source": weather.get("_source", {}),
            "location": site_info(),
        },
    }

    await supabase_request(
        "POST",
        "weather_snapshots",
        json=snapshot,
        prefer="return=minimal",
    )

    return {
        "enabled": True,
        "saved": True,
        "site_name": SITE_NAME,
    }


# =========================================================
# FORECAST ARCHIVE PERSISTENCE
# =========================================================

FORECAST_ARCHIVE_FIELDS = (
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "cloud_cover",
    "wind_speed_10m",
    "wind_direction_10m",
    "shortwave_radiation",
    "direct_radiation",
    "diffuse_radiation",
    "direct_normal_irradiance",
)


async def persist_forecast_archive(forecast: dict):
    """Store future hourly forecast values with their issue and valid times.

    The issue time identifies when the forecast was retrieved. The valid time
    identifies when each forecast value applies. Historical/reanalysis values
    are not stored here and must not be described as ground-station observations.
    """
    if not SUPABASE_CONFIGURED:
        return {"enabled": False, "saved": False, "count": 0}

    hourly = forecast.get("hourly") or {}
    times = hourly.get("time") or []
    source = forecast.get("_source") or {}
    issued_raw = source.get("retrieved_at")

    if not times or not issued_raw:
        return {
            "enabled": True,
            "saved": False,
            "count": 0,
            "message": "Forecast payload has no hourly times or retrieval timestamp.",
        }

    try:
        issued_at = datetime.fromisoformat(issued_raw)
        if issued_at.tzinfo is None:
            issued_at = issued_at.replace(tzinfo=IST)
    except (TypeError, ValueError):
        raise ValueError("Forecast retrieval timestamp is invalid.")

    rows = []
    for index, raw_valid_time in enumerate(times):
        try:
            valid_at = datetime.fromisoformat(str(raw_valid_time))
            if valid_at.tzinfo is None:
                valid_at = valid_at.replace(tzinfo=IST)
        except ValueError:
            continue

        lead_hours = (valid_at - issued_at).total_seconds() / 3600
        # Do not archive past-hour values as forecasts.
        if lead_hours < 0:
            continue

        values = {}
        for field in FORECAST_ARCHIVE_FIELDS:
            series = hourly.get(field) or []
            value = series[index] if index < len(series) else None
            values[field] = value

        rows.append({
            "site_name": SITE_NAME,
            "forecast_issued_at": issued_at.isoformat(),
            "valid_time": valid_at.isoformat(),
            "lead_hours": round(lead_hours, 3),
            "source_name": source.get("provider", "Open-Meteo Forecast API"),
            "payload": values,
        })

    if not rows:
        return {"enabled": True, "saved": False, "count": 0}

    # PostgREST upsert is idempotent for the unique issue/valid-time pair.
    await supabase_request(
        "POST",
        "forecast_archive",
        params={"on_conflict": "site_name,forecast_issued_at,valid_time"},
        json=rows,
        prefer="resolution=merge-duplicates,return=minimal",
    )

    return {
        "enabled": True,
        "saved": True,
        "count": len(rows),
        "site_name": SITE_NAME,
        "forecast_issued_at": issued_at.isoformat(),
    }


# =========================================================
# SCHEDULED WEATHER INGESTION
# =========================================================

async def scheduled_weather_ingestion():

    while not _ingestion_stop.is_set():

        try:

            payload = await open_meteo_forecast()

            try:
                result = await persist_weather_snapshot(payload)
                if result.get("saved"):
                    logger.info("Weather snapshot saved to Supabase.")
            except Exception:
                logger.exception("Weather snapshot persistence failed.")

            try:
                archive_result = await persist_forecast_archive(payload)
                if archive_result.get("saved"):
                    logger.info(
                        "Archived %s future forecast points to Supabase.",
                        archive_result.get("count", 0),
                    )
            except Exception:
                logger.exception("Forecast archive persistence failed.")

        except Exception:

            logger.exception(
                "Scheduled weather snapshot failed."
            )

        try:

            await asyncio.wait_for(
                _ingestion_stop.wait(),
                timeout=SNAPSHOT_INTERVAL_MINUTES * 60,
            )

        except asyncio.TimeoutError:
            pass


@app.on_event("startup")
async def start_scheduled_ingestion():

    global _ingestion_task

    if SUPABASE_CONFIGURED:

        _ingestion_stop.clear()

        _ingestion_task = asyncio.create_task(
            scheduled_weather_ingestion()
        )

        logger.info(
            "Supabase scheduled ingestion enabled. "
            "Interval: %s minutes.",
            SNAPSHOT_INTERVAL_MINUTES,
        )

    else:

        logger.info(
            "Supabase not configured. "
            "Scheduled persistence disabled."
        )


@app.on_event("shutdown")
async def stop_scheduled_ingestion():

    global _ingestion_task

    if _ingestion_task:

        _ingestion_stop.set()

        try:
            await _ingestion_task

        except asyncio.CancelledError:
            pass

        _ingestion_task = None


# =========================================================
# HEALTH
# =========================================================

@app.get("/api/health")
async def health():

    return {
        "status": "ok",
        "service": "Pavagada Renewable Intelligence API",
        "time": datetime.now(IST).isoformat(),
        "supabase_configured": SUPABASE_CONFIGURED,
    }


# =========================================================
# SITE
# =========================================================

@app.get("/api/site")
async def site():
    return site_info()


# =========================================================
# WEATHER
# =========================================================

@app.get("/api/weather")
async def weather():

    try:
        return await open_meteo_forecast()

    except Exception as exc:

        logger.exception("Open-Meteo forecast failed.")

        raise HTTPException(
            502,
            detail=f"Open-Meteo forecast unavailable: {exc}",
        )


@app.get("/api/history")
async def history(
    days: int = Query(7, ge=1, le=30),
):

    try:
        return await open_meteo_history(days)

    except Exception as exc:

        logger.exception("Historical weather request failed.")

        raise HTTPException(
            502,
            detail=f"Historical weather unavailable: {exc}",
        )


# =========================================================
# FORECAST ARCHIVE
# =========================================================

@app.get("/api/forecast-archive")
async def get_forecast_archive(
    days: int = Query(30, ge=1, le=90),
    limit: int = Query(5000, ge=1, le=20000),
):
    if not SUPABASE_CONFIGURED:
        return {
            "enabled": False,
            "records": [],
            "message": "Supabase is not configured.",
        }

    cutoff = (datetime.now(IST) - timedelta(days=days)).isoformat()
    params = {
        "select": (
            "site_name,forecast_issued_at,valid_time,lead_hours,"
            "source_name,payload,created_at"
        ),
        "site_name": f"eq.{SITE_NAME}",
        "forecast_issued_at": f"gte.{cutoff}",
        "order": "forecast_issued_at.desc,valid_time.asc",
        "limit": str(limit),
    }

    try:
        records = await supabase_request(
            "GET",
            "forecast_archive",
            params=params,
        )
        return {
            "enabled": True,
            "days": days,
            "count": len(records or []),
            "records": records or [],
            "comparison_reference": (
                "Forecast archive values are model forecasts. "
                "They are not actual plant output or ground-station observations."
            ),
        }
    except Exception as exc:
        logger.exception("Forecast archive retrieval failed.")
        raise HTTPException(
            502,
            detail=f"Forecast archive unavailable: {exc}",
        )


# =========================================================
# FORECAST ACCURACY: FORECAST VS HISTORICAL REANALYSIS
# =========================================================

ACCURACY_VARIABLES = {
    "temperature_2m": {"label": "Temperature", "unit": "°C"},
    "relative_humidity_2m": {"label": "Relative humidity", "unit": "%"},
    "precipitation": {"label": "Precipitation", "unit": "mm"},
    "cloud_cover": {"label": "Cloud cover", "unit": "%"},
    "wind_speed_10m": {"label": "Wind speed", "unit": "km/h"},
    "shortwave_radiation": {"label": "Shortwave radiation", "unit": "W/m²"},
}


def _hour_key(value: datetime) -> str:
    return value.astimezone(IST).strftime("%Y-%m-%dT%H:%M")


def _accuracy_metrics(pairs: list[tuple[float, float]]) -> dict:
    if not pairs:
        return {"samples": 0, "mae": None, "rmse": None, "bias": None}
    errors = [forecast - reference for forecast, reference in pairs]
    absolute = [abs(error) for error in errors]
    return {
        "samples": len(pairs),
        "mae": round(sum(absolute) / len(absolute), 4),
        "rmse": round((sum(error * error for error in errors) / len(errors)) ** 0.5, 4),
        "bias": round(sum(errors) / len(errors), 4),
    }


@app.get("/api/forecast-accuracy")
async def forecast_accuracy(
    days: int = Query(30, ge=1, le=30),
    min_lead_hours: float = Query(0, ge=0, le=168),
):
    """
    Evaluate archived Open-Meteo forecasts against later Open-Meteo archive
    reanalysis values at the same hourly valid timestamps.

    This is a forecast-versus-reanalysis comparison, not ground-station
    verification. Current-day timestamps are excluded because the archive
    endpoint is queried only through the previous completed local day.
    """
    if not SUPABASE_CONFIGURED:
        return {
            "enabled": False,
            "days": days,
            "records": 0,
            "matched_timestamps": 0,
            "metrics": [],
            "by_lead": [],
            "message": "Supabase is not configured.",
        }

    now = datetime.now(IST)
    # Open-Meteo's historical archive is not necessarily complete through
    # yesterday. Use a conservative five-day availability buffer.
    latest_archive_date = now.date() - timedelta(days=5)
    archive_end_exclusive = datetime.combine(
        latest_archive_date + timedelta(days=1),
        datetime.min.time(),
        tzinfo=IST,
    )
    issue_cutoff = (now - timedelta(days=days)).isoformat()

    query = {
        "select": "forecast_issued_at,valid_time,lead_hours,payload",
        "site_name": f"eq.{SITE_NAME}",
        "forecast_issued_at": f"gte.{issue_cutoff}",
        "valid_time": f"lt.{archive_end_exclusive.isoformat()}",
        "lead_hours": f"gte.{min_lead_hours}",
        "order": "forecast_issued_at.desc",
        "limit": "20000",
    }

    try:
        archived = await supabase_request(
            "GET",
            "forecast_archive",
            params=query,
        )
        archived = archived or []
        if not archived:
            return {
                "enabled": True,
                "days": days,
                "records": 0,
                "matched_timestamps": 0,
                "metrics": [],
                "by_lead": [],
                "message": (
                    "No completed forecast timestamps are available yet. "
                    "Allow the archive to accumulate and valid times to pass."
                ),
                "comparison": "Open-Meteo forecast versus Open-Meteo historical reanalysis",
                "verification_note": "Reanalysis is not a ground-station observation.",
            }

        # Normalize forecast valid timestamps to IST and determine the
        # completed local-date range needed from the archive API.
        keyed_rows = []
        for row in archived:
            try:
                valid = datetime.fromisoformat(str(row["valid_time"]))
                if valid.tzinfo is None:
                    valid = valid.replace(tzinfo=IST)
                valid = valid.astimezone(IST)
                if valid.date() >= now.date():
                    continue
                keyed_rows.append((row, valid, _hour_key(valid)))
            except (KeyError, TypeError, ValueError):
                continue

        if not keyed_rows:
            return {
                "enabled": True,
                "days": days,
                "records": len(archived),
                "matched_timestamps": 0,
                "metrics": [],
                "by_lead": [],
                "message": "Archived forecasts exist, but none have completed valid dates yet.",
                "comparison": "Open-Meteo forecast versus Open-Meteo historical reanalysis",
                "verification_note": "Reanalysis is not a ground-station observation.",
            }

        start_date = min(item[1].date() for item in keyed_rows)
        end_date = min(
            max(item[1].date() for item in keyed_rows),
            latest_archive_date,
        )
        if end_date < start_date:
            return {
                "enabled": True,
                "days": days,
                "records": len(archived),
                "matched_timestamps": 0,
                "metrics": [],
                "by_lead": [],
                "message": (
                    "Forecasts have not yet matured into the historical archive's "
                    "available date range. Try again after more days have passed."
                ),
                "comparison": "Open-Meteo forecast versus Open-Meteo historical reanalysis",
                "verification_note": "Reanalysis is not a ground-station observation.",
            }

        params = {
            "latitude": LAT,
            "longitude": LON,
            "timezone": "Asia/Kolkata",
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "hourly": ",".join(ACCURACY_VARIABLES.keys()),
        }
        reference_data = await fetch_json(
            "https://archive-api.open-meteo.com/v1/archive",
            params,
            timeout=45,
        )
        reference_hourly = reference_data.get("hourly") or {}
        reference_times = reference_hourly.get("time") or []
        reference_by_time = {}
        for index, raw_time in enumerate(reference_times):
            # Open-Meteo returns local ISO timestamps because timezone is set.
            try:
                local_time = datetime.fromisoformat(str(raw_time))
                if local_time.tzinfo is None:
                    local_time = local_time.replace(tzinfo=IST)
                reference_by_time[_hour_key(local_time)] = {
                    field: (reference_hourly.get(field) or [])[index]
                    if index < len(reference_hourly.get(field) or []) else None
                    for field in ACCURACY_VARIABLES
                }
            except ValueError:
                continue

        pairs_by_variable = {field: [] for field in ACCURACY_VARIABLES}
        pairs_by_lead = {
            "0–24 h": {field: [] for field in ACCURACY_VARIABLES},
            "24–72 h": {field: [] for field in ACCURACY_VARIABLES},
            "72+ h": {field: [] for field in ACCURACY_VARIABLES},
        }
        matched_times = set()

        for row, valid, key in keyed_rows:
            reference = reference_by_time.get(key)
            if reference is None:
                continue
            payload = row.get("payload") or {}
            try:
                lead = float(row.get("lead_hours", 0))
            except (TypeError, ValueError):
                lead = 0
            bucket = "0–24 h" if lead < 24 else "24–72 h" if lead < 72 else "72+ h"

            for field in ACCURACY_VARIABLES:
                forecast_value = payload.get(field)
                reference_value = reference.get(field)
                try:
                    forecast_number = float(forecast_value)
                    reference_number = float(reference_value)
                    if not (
                        forecast_number == forecast_number
                        and reference_number == reference_number
                    ):
                        continue
                except (TypeError, ValueError):
                    continue
                pair = (forecast_number, reference_number)
                pairs_by_variable[field].append(pair)
                pairs_by_lead[bucket][field].append(pair)
            matched_times.add(key)

        metrics = []
        for field, metadata in ACCURACY_VARIABLES.items():
            result = _accuracy_metrics(pairs_by_variable[field])
            metrics.append({
                "variable": field,
                "label": metadata["label"],
                "unit": metadata["unit"],
                **result,
            })

        by_lead = []
        for bucket, variable_pairs in pairs_by_lead.items():
            for field, metadata in ACCURACY_VARIABLES.items():
                result = _accuracy_metrics(variable_pairs[field])
                by_lead.append({
                    "lead_bucket": bucket,
                    "variable": field,
                    "label": metadata["label"],
                    "unit": metadata["unit"],
                    **result,
                })

        # Diagnose precipitation pairs so a zero-error result is not
        # mistaken for broad forecast skill when both datasets are dry.
        precipitation_pairs = pairs_by_variable["precipitation"]
        zero_tolerance = 1e-9
        forecast_precipitation = [pair[0] for pair in precipitation_pairs]
        reference_precipitation = [pair[1] for pair in precipitation_pairs]

        forecast_zero_count = sum(
            abs(value) <= zero_tolerance for value in forecast_precipitation
        )
        reference_zero_count = sum(
            abs(value) <= zero_tolerance for value in reference_precipitation
        )
        forecast_positive_count = sum(
            value > zero_tolerance for value in forecast_precipitation
        )
        reference_positive_count = sum(
            value > zero_tolerance for value in reference_precipitation
        )
        both_zero_count = sum(
            abs(forecast_value) <= zero_tolerance
            and abs(reference_value) <= zero_tolerance
            for forecast_value, reference_value in precipitation_pairs
        )
        forecast_zero_reference_positive_count = sum(
            abs(forecast_value) <= zero_tolerance
            and reference_value > zero_tolerance
            for forecast_value, reference_value in precipitation_pairs
        )
        forecast_positive_reference_zero_count = sum(
            forecast_value > zero_tolerance
            and abs(reference_value) <= zero_tolerance
            for forecast_value, reference_value in precipitation_pairs
        )

        precipitation_diagnostic = {
            "samples": len(precipitation_pairs),
            "zero_tolerance_mm": zero_tolerance,
            "forecast": {
                "zero_count": forecast_zero_count,
                "positive_count": forecast_positive_count,
                "minimum_mm": round(min(forecast_precipitation), 4) if forecast_precipitation else None,
                "maximum_mm": round(max(forecast_precipitation), 4) if forecast_precipitation else None,
            },
            "reanalysis": {
                "zero_count": reference_zero_count,
                "positive_count": reference_positive_count,
                "minimum_mm": round(min(reference_precipitation), 4) if reference_precipitation else None,
                "maximum_mm": round(max(reference_precipitation), 4) if reference_precipitation else None,
            },
            "both_zero_count": both_zero_count,
            "forecast_zero_reanalysis_positive_count": forecast_zero_reference_positive_count,
            "forecast_positive_reanalysis_zero_count": forecast_positive_reference_zero_count,
            "interpretation": (
                "All matched precipitation pairs are zero in both datasets; "
                "the zero error describes this dry matched sample only."
                if precipitation_pairs and both_zero_count == len(precipitation_pairs)
                else (
                    "At least one matched precipitation value is positive; "
                    "interpret the error using the paired counts and ranges."
                    if precipitation_pairs
                    else "No valid matched precipitation pairs were available."
                )
            ),
        }

        return {
            "enabled": True,
            "days": days,
            "records": len(archived),
            "matched_timestamps": len(matched_times),
            "matched_forecast_values": sum(item["samples"] for item in metrics),
            "metrics": metrics,
            "by_lead": by_lead,
            "precipitation_diagnostic": precipitation_diagnostic,
            "comparison": "Open-Meteo Forecast API versus Open-Meteo Historical Weather API reanalysis",
            "reference_period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
            },
            "verification_note": (
                "These metrics measure forecast agreement with later reanalysis. "
                "They are not verified against ground-station observations or plant telemetry."
            ),
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Forecast accuracy evaluation failed.")
        raise HTTPException(
            502,
            detail=f"Forecast accuracy evaluation unavailable: {exc}",
        )



# =========================================================
# SHORT-TERM SOLAR GENERATION ESTIMATION
# =========================================================


def estimate_solar_generation(
    forecast: dict,
    system_capacity_mw: float,
    performance_ratio: float,
    temperature_coefficient: float,
    noct_c: float,
):
    """Estimate hourly AC-equivalent output from forecast GHI and air temperature.

    This is a transparent screening model, not a plant digital twin. Open-Meteo
    shortwave_radiation is used as horizontal irradiance (W/m²). The simple
    temperature correction uses an assumed NOCT and module power coefficient.
    Each hourly energy value assumes the hourly radiation value represents the
    average irradiance over that one-hour interval.
    """
    hourly = forecast.get("hourly") or {}
    times = hourly.get("time") or []
    ghi_values = hourly.get("shortwave_radiation") or []
    temperature_values = hourly.get("temperature_2m") or []

    if not times or not ghi_values or not temperature_values:
        raise ValueError("Open-Meteo forecast is missing hourly radiation or temperature values.")

    rows = []
    daily = {}
    for index, raw_time in enumerate(times):
        if index >= len(ghi_values) or index >= len(temperature_values):
            continue
        ghi = ghi_values[index]
        ambient = temperature_values[index]
        if ghi is None or ambient is None:
            continue
        ghi = max(0.0, float(ghi))
        ambient = float(ambient)

        # NOCT cell-temperature approximation and linear module temperature derate.
        cell_temp = ambient + ((noct_c - 20.0) / 800.0) * ghi
        temperature_factor = max(0.0, 1.0 + temperature_coefficient * (cell_temp - 25.0))
        dc_equivalent_mw = system_capacity_mw * (ghi / 1000.0)
        estimated_power_mw = min(
            system_capacity_mw,
            max(0.0, dc_equivalent_mw * performance_ratio * temperature_factor),
        )
        estimated_energy_mwh = estimated_power_mw  # one-hour interval
        day_key = str(raw_time)[:10]
        item = {
            "time": raw_time,
            "ghi_w_m2": round(ghi, 2),
            "ambient_temperature_c": round(ambient, 2),
            "estimated_cell_temperature_c": round(cell_temp, 2),
            "estimated_power_mw": round(estimated_power_mw, 3),
            "estimated_energy_mwh": round(estimated_energy_mwh, 3),
        }
        rows.append(item)
        aggregate = daily.setdefault(day_key, {
            "date": day_key,
            "estimated_energy_mwh": 0.0,
            "peak_power_mw": 0.0,
            "ghi_sum_w_m2": 0.0,
            "daylight_hours": 0,
            "hours": 0,
        })
        aggregate["estimated_energy_mwh"] += estimated_energy_mwh
        aggregate["peak_power_mw"] = max(aggregate["peak_power_mw"], estimated_power_mw)
        aggregate["ghi_sum_w_m2"] += ghi
        aggregate["daylight_hours"] += 1 if ghi > 20 else 0
        aggregate["hours"] += 1

    daily_rows = []
    for aggregate in daily.values():
        hours = aggregate.pop("hours")
        ghi_sum = aggregate.pop("ghi_sum_w_m2")
        aggregate["estimated_energy_mwh"] = round(aggregate["estimated_energy_mwh"], 3)
        aggregate["peak_power_mw"] = round(aggregate["peak_power_mw"], 3)
        aggregate["mean_hourly_ghi_w_m2"] = round(ghi_sum / hours, 2) if hours else 0.0
        daily_rows.append(aggregate)

    return {
        "site": site_info(),
        "source": "Open-Meteo Forecast API",
        "retrieved_at": forecast.get("_source", {}).get("retrieved_at"),
        "forecast_kind": "weather-model forecast",
        "model": "Simplified irradiance + temperature-derate PV estimate",
        "system": {
            "capacity_mw": system_capacity_mw,
            "performance_ratio": performance_ratio,
            "temperature_coefficient_per_c": temperature_coefficient,
            "nominal_operating_cell_temperature_c": noct_c,
        },
        "assumptions": [
            "Open-Meteo shortwave_radiation is treated as global horizontal irradiance (GHI).",
            "Hourly irradiance is treated as the average over its one-hour interval.",
            "A simplified NOCT cell-temperature approximation is used.",
            "Performance ratio represents aggregate optical, electrical, inverter and balance-of-system losses.",
            "No plant-specific inverter, module, soiling, availability or SCADA measurements are connected.",
        ],
        "hourly": rows,
        "daily": daily_rows,
        "totals": {
            "forecast_energy_mwh": round(sum(row["estimated_energy_mwh"] for row in rows), 3),
            "peak_power_mw": round(max((row["estimated_power_mw"] for row in rows), default=0.0), 3),
            "forecast_hours": len(rows),
        },
        "data_label": "Weather-forecast-driven PV generation estimate — NOT actual generation or a verified plant forecast",
    }


@app.get("/api/solar-generation-estimate")
async def solar_generation_estimate(
    system_capacity_mw: float = Query(SITE_CAPACITY_MW, gt=0, le=100000),
    performance_ratio: float = Query(0.90, ge=0.50, le=1.00),
    temperature_coefficient: float = Query(-0.004, ge=-0.01, le=0.0),
    noct_c: float = Query(45.0, ge=30.0, le=60.0),
):
    try:
        forecast = await open_meteo_forecast()
        return estimate_solar_generation(
            forecast,
            system_capacity_mw,
            performance_ratio,
            temperature_coefficient,
            noct_c,
        )
    except Exception as exc:
        logger.exception("Solar generation estimation failed.")
        raise HTTPException(
            502,
            detail=f"Solar generation estimate unavailable: {exc}",
        )


# =========================================================
# PVGIS
# =========================================================

@app.get("/api/pvgis")
async def pvgis(
    peakpower: float = Query(1000, gt=0),
    loss: float = Query(14, ge=0, le=50),
    angle: float = Query(15, ge=0, le=90),
    aspect: float = Query(0, ge=-180, le=180),
    year: int = Query(2023, ge=2005, le=2023),
):

    try:

        return await pvgis_series(
            peakpower,
            loss,
            angle,
            aspect,
            year,
        )

    except Exception as exc:

        logger.exception("PVGIS request failed.")

        raise HTTPException(
            502,
            detail=f"PVGIS solar model unavailable: {exc}",
        )


# =========================================================
# NASA POWER
# =========================================================

@app.get("/api/nasa-power")
async def nasa(
    start: str | None = None,
    end: str | None = None,
):

    try:
        return await nasa_power(start, end)

    except Exception as exc:

        logger.exception("NASA POWER request failed.")

        raise HTTPException(
            502,
            detail=f"NASA POWER unavailable: {exc}",
        )


# =========================================================
# DATA SOURCE CATALOG
# =========================================================

@app.get("/api/sources")
async def sources():

    return {
        "location": site_info(),

        "sources": [

            {
                "id": "open-meteo-forecast",
                "name": "Open-Meteo Forecast",
                "category": "Weather & solar conditions",
                "endpoint": "api.open-meteo.com/v1/forecast",
                "status": "ready",
                "auth": "No API key required for eligible use",
                "update_frequency": "15-minute cache",
                "data_type": "Forecast/model output",
                "description": (
                    "Current conditions and 7-day hourly/daily "
                    "weather and solar radiation variables."
                ),
            },

            {
                "id": "open-meteo-archive",
                "name": "Open-Meteo Historical Weather",
                "category": "Historical weather",
                "endpoint": "archive-api.open-meteo.com/v1/archive",
                "status": "ready",
                "auth": "No API key required for eligible use",
                "update_frequency": "6-hour cache",
                "data_type": "Historical reanalysis",
                "description": (
                    "Hourly historical weather and radiation "
                    "values for the selected date range."
                ),
            },

            {
                "id": "forecast-archive",
                "name": "PVIQ Forecast Archive",
                "category": "Forecast persistence",
                "endpoint": "/api/forecast-archive",
                "status": "configured" if SUPABASE_CONFIGURED else "optional",
                "auth": "Server-side Supabase secret key",
                "update_frequency": f"Every {SNAPSHOT_INTERVAL_MINUTES} minutes",
                "data_type": "Timestamped forecast runs",
                "description": (
                    "Stores future hourly forecast values with forecast issue "
                    "time and valid time for later forecast-versus-reanalysis "
                    "evaluation. Not ground-station observations."
                ),
            },

            {
                "id": "forecast-accuracy",
                "name": "Forecast Accuracy Evaluation",
                "category": "Forecast analytics",
                "endpoint": "/api/forecast-accuracy",
                "status": "configured" if SUPABASE_CONFIGURED else "optional",
                "auth": "Server-side Supabase secret key",
                "update_frequency": "On dashboard request",
                "data_type": "Forecast versus historical reanalysis comparison",
                "description": (
                    "Calculates MAE, RMSE and mean bias for matching hourly "
                    "forecast and later reanalysis values. Not station-verified."
                ),
            },

            {
                "id": "solar-generation-estimate",
                "name": "Solar Generation Estimation",
                "category": "Forecast analytics",
                "endpoint": "/api/solar-generation-estimate",
                "status": "ready",
                "auth": "No API key required beyond Open-Meteo public endpoint",
                "update_frequency": "On dashboard request · Open-Meteo forecast cache",
                "data_type": "Weather-forecast-driven PV estimate",
                "description": (
                    "Calculates a transparent simplified hourly PV estimate "
                    "from forecast shortwave radiation, ambient temperature, "
                    "configured system capacity and explicit performance assumptions. "
                    "Not actual plant generation or a SCADA forecast."
                ),
            },

            {
                "id": "pvgis",
                "name": "PVGIS / European Commission JRC",
                "category": "PV modeling",
                "endpoint": "re.jrc.ec.europa.eu/api/v5_3/seriescalc",
                "status": "ready",
                "auth": "No API key required",
                "update_frequency": "12-hour cache",
                "data_type": "Historical weather-based simulation",
                "description": (
                    "Hourly modeled photovoltaic output for a "
                    "configurable system at Pavagada. "
                    "Not actual plant telemetry."
                ),
            },

            {
                "id": "nasa-power",
                "name": "NASA POWER",
                "category": "Solar & climate data",
                "endpoint": (
                    "power.larc.nasa.gov/api/temporal/hourly/point"
                ),
                "status": "ready",
                "auth": "Public API",
                "update_frequency": "12-hour cache",
                "data_type": "Satellite/meteorological data",
                "description": (
                    "Hourly solar radiation, temperature, "
                    "humidity and wind data for Pavagada."
                ),
            },

            {
                "id": "cea",
                "name": "Central Electricity Authority",
                "category": "Actual generation reference",
                "endpoint": "CSV upload via /api/actual-generation/import",
                "status": "reference",
                "auth": "User supplies a downloaded CSV",
                "update_frequency": "On-demand CSV import",
                "data_type": "User-imported published generation values",
                "description": (
                    "CEA is a possible source for published generation data. "
                    "PVIQ imports only the rows supplied in the user's CSV; "
                    "it does not fetch or parse CEA PDFs automatically. "
                    "The source row and aggregation level must be checked before import."
                ),
            },

            {
                "id": "supabase",
                "name": "Supabase PostgreSQL",
                "category": "Persistence",
                "endpoint": "Configured by user",
                "status": (
                    "configured"
                    if SUPABASE_CONFIGURED
                    else "optional"
                ),
                "auth": "Server-side secret key",
                "update_frequency": "On snapshot ingestion",
                "data_type": "Stored weather snapshots",
                "description": (
                    "Persistence layer for source-backed API snapshots. "
                    "Not required for external APIs to run."
                ),
            },

        ],
    }


# =========================================================
# OVERVIEW
# =========================================================

@app.get("/api/overview")
async def overview():

    results = await asyncio.gather(
        open_meteo_forecast(),
        open_meteo_history(7),
        return_exceptions=True,
    )

    forecast, history_data = results

    if isinstance(forecast, Exception):
        forecast = {"error": str(forecast)}

    if isinstance(history_data, Exception):
        history_data = {"error": str(history_data)}

    return {
        "site": site_info(),
        "weather": forecast,
        "history": history_data,
        "generated_at": datetime.now(IST).isoformat(),
        "source_notes": (
            "Weather data is provider-generated observation, "
            "forecast or reanalysis. No synthetic telemetry is used."
        ),
    }


# =========================================================
# GENERATION MODELS
# =========================================================

class GenerationRecordIn(BaseModel):

    generation_date: date

    generation_mwh: float = Field(ge=0)

    original_value: float | None = Field(
        default=None,
        ge=0,
    )

    original_unit: str | None = Field(
        default=None,
        max_length=16,
    )

    source_name: str = Field(
        min_length=2,
        max_length=160,
    )

    source_url: str | None = Field(
        default=None,
        max_length=500,
    )


class GenerationImportIn(BaseModel):

    site_name: str = SITE_NAME

    records: list[GenerationRecordIn] = Field(
        min_length=1,
        max_length=5000,
    )


# =========================================================
# GENERATION IMPORT IS CSV-BASED; SOURCE METADATA IS PROVIDED BY THE CLIENT.\n\n\n# GET ACTUAL GENERATION
# =========================================================

@app.get("/api/actual-generation")
async def get_actual_generation(
    limit: int = Query(5000, ge=1, le=10000),
):

    if not SUPABASE_CONFIGURED:

        return {
            "enabled": False,
            "records": [],
            "message": (
                "Supabase is not configured; "
                "use browser-local imported records."
            ),
        }

    params = {
        "select": (
            "generation_date,generation_mwh,original_value,"
            "original_unit,source_name,source_url,created_at"
        ),
        "order": "generation_date.asc",
        "limit": str(limit),
        "site_name": f"eq.{SITE_NAME}",
    }

    try:

        records = await supabase_request(
            "GET",
            "actual_generation_records",
            params=params,
        )

        return {
            "enabled": True,
            "records": records or [],
        }

    except Exception as exc:

        logger.exception(
            "Actual generation retrieval failed."
        )

        raise HTTPException(
            502,
            detail=f"Actual generation records unavailable: {exc}",
        )


@app.delete("/api/actual-generation")
async def delete_actual_generation(
    generation_date: date = Query(...),
    source_name: str = Query(..., min_length=1, max_length=200),
):
    """Delete exactly one source-specific generation record for this site."""
    if not SUPABASE_CONFIGURED:
        raise HTTPException(
            status_code=503,
            detail="Supabase is not configured; cloud deletion is unavailable.",
        )

    try:
        deleted = await supabase_request(
            "DELETE",
            "actual_generation_records",
            params={
                "site_name": f"eq.{SITE_NAME}",
                "generation_date": f"eq.{generation_date.isoformat()}",
                "source_name": f"eq.{source_name}",
                "select": "id,generation_date,source_name",
            },
            prefer="return=representation",
        )
        if not deleted:
            raise HTTPException(
                status_code=404,
                detail="No matching generation record was found to delete.",
            )
        return {
            "deleted": True,
            "count": len(deleted),
            "generation_date": generation_date.isoformat(),
            "source_name": source_name,
        }
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Actual generation deletion failed.")
        raise HTTPException(
            502,
            detail=f"Could not delete generation record from Supabase: {exc}",
        ) from exc


# =========================================================
# IMPORT ACTUAL GENERATION
# =========================================================

@app.post("/api/actual-generation/import")
async def import_actual_generation(
    payload: GenerationImportIn,
):

    records = [

        {
            "site_name": payload.site_name,
            "generation_date": record.generation_date.isoformat(),
            "generation_mwh": record.generation_mwh,
            "original_value": record.original_value,
            "original_unit": record.original_unit,
            "source_name": record.source_name,
            "source_url": record.source_url,
        }

        for record in payload.records

    ]

    if not SUPABASE_CONFIGURED:

        return {
            "stored": False,
            "count": len(records),
            "message": (
                "Validated. Supabase not configured; "
                "browser-local persistence is used."
            ),
        }

    try:

        await supabase_request(
            "POST",
            "actual_generation_records",

            params={
                "on_conflict": (
                    "site_name,generation_date,source_name"
                )
            },

            json=records,

            prefer=(
                "resolution=merge-duplicates,return=minimal"
            ),
        )

        return {
            "stored": True,
            "count": len(records),
            "message": (
                "Actual generation records upserted into Supabase."
            ),
        }

    except Exception as exc:

        logger.exception(
            "Actual generation import failed."
        )

        raise HTTPException(
            502,
            detail=f"Supabase generation import failed: {exc}",
        )



# =========================================================
# CEA OFFICIAL DAILY REPORT IMPORT
# =========================================================

CEA_REPORT_BASE_URL = (
    "https://gen-re.cea.gov.in/public/uploads/dailyReport/pdf/"
)
CEA_SOURCE_NAME = "Central Electricity Authority - Daily Renewable Generation Report"


def _extract_pavagada_cea_row(pdf_bytes: bytes, report_date: date) -> dict:
    """Extract Pavagada generation using the verified standalone extractor logic.

    The parser anchors on the Pavagada station marker, then reads the
    park-capacity row that follows it. It never substitutes state or station
    generation totals.
    """
    try:
        import pymupdf
    except ImportError as exc:
        raise RuntimeError(
            "PDF extraction requires PyMuPDF. Install it in the backend "
            "environment with: pip install pymupdf"
        ) from exc

    try:
        if not pdf_bytes.startswith(b"%PDF"):
            raise ValueError("Downloaded content is not a PDF.")

        document = pymupdf.open(stream=pdf_bytes, filetype="pdf")
        try:
            text = "\n".join(page.get_text() for page in document)
        finally:
            document.close()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(
            f"The downloaded CEA document could not be read as a PDF: {exc}"
        ) from exc

    # Exact anchor used by extract_cea_report.py, successfully run by the user.
    marker = "PVG_SPRING SOLAR INDIA"
    marker_position = text.upper().find(marker)

    if marker_position == -1:
        raise ValueError(
            "Pavagada station entries were not found in the CEA report."
        )

    search_text = text[marker_position:]

    # In this report layout, the aggregate capacity is followed by daily and
    # month-to-date generation. This matches the tested standalone extractor.
    aggregate_pattern = re.compile(
        r"2050\.00\s+"
        r"(\d+\.\d+)\s+"
        r"(\d+\.\d+)"
    )
    match = aggregate_pattern.search(search_text)

    if not match:
        raise ValueError(
            "The Pavagada 2,050 MW aggregate capacity row could not be "
            "verified after the Pavagada station entries. No station or "
            "state total was substituted."
        )

    daily_generation_mu = float(match.group(1))
    cumulative_generation_mu = float(match.group(2))

    if daily_generation_mu <= 0 or cumulative_generation_mu < 0:
        raise ValueError("The extracted Pavagada generation values are invalid.")

    extracted_capacity_mw = 2050.0
    if abs(extracted_capacity_mw - SITE_CAPACITY_MW) > 1.0:
        raise ValueError(
            f"CEA capacity {extracted_capacity_mw:.2f} MW does not match "
            f"configured site capacity {SITE_CAPACITY_MW:.2f} MW."
        )

    generation_mwh = daily_generation_mu * 1000.0
    maximum_daily_mwh = SITE_CAPACITY_MW * 24.0 * 1.05
    if generation_mwh > maximum_daily_mwh:
        raise ValueError(
            f"Extracted daily generation {generation_mwh:,.2f} MWh exceeds "
            f"the physical daily capacity check of {maximum_daily_mwh:,.2f} MWh."
        )

    report_url = f"{CEA_REPORT_BASE_URL}Report-{report_date.isoformat()}.pdf"
    return {
        "generation_date": report_date.isoformat(),
        "generation_mwh": round(generation_mwh, 3),
        "original_value": daily_generation_mu,
        "original_unit": "MU",
        "source_name": CEA_SOURCE_NAME,
        "source_url": report_url,
    }


async def _fetch_cea_record(report_date: date) -> dict:
    report_url = f"{CEA_REPORT_BASE_URL}Report-{report_date.isoformat()}.pdf"
    try:
        async with httpx.AsyncClient(
            timeout=45,
            follow_redirects=True,
            headers={"User-Agent": "PVIQ-Pavagada-Renewable-Intelligence/1.0"},
        ) as client:
            response = await client.get(report_url)
            if response.status_code == 404:
                raise ValueError(
                    f"No CEA daily report was found on the publication server for {report_date.isoformat()}."
                )
            response.raise_for_status()
            content_type = response.headers.get("content-type", "").lower()
            if "pdf" not in content_type and not response.content.startswith(b"%PDF"):
                raise ValueError("The CEA publication URL did not return a PDF document.")
            return _extract_pavagada_cea_row(response.content, report_date)
    except httpx.HTTPStatusError as exc:
        raise ValueError(
            f"CEA publication server returned HTTP {exc.response.status_code} "
            f"for {report_date.isoformat()}."
        ) from exc
    except httpx.RequestError as exc:
        raise ValueError(f"Could not reach the CEA publication server: {exc}") from exc


async def _save_cea_records(records: list[dict]) -> bool:
    if not records:
        return False
    if not SUPABASE_CONFIGURED:
        return False
    rows = [
        {
            "site_name": SITE_NAME,
            **record,
        }
        for record in records
    ]
    await supabase_request(
        "POST",
        "actual_generation_records",
        params={"on_conflict": "site_name,generation_date,source_name"},
        json=rows,
        prefer="resolution=merge-duplicates,return=minimal",
    )
    return True


@app.post("/api/actual-generation/cea")
async def import_cea_generation(report_date: date = Query(...)):
    """Fetch and import one verified Pavagada aggregate record from CEA."""
    try:
        record = await _fetch_cea_record(report_date)
        stored = await _save_cea_records([record])
        return {
            "success": True,
            "stored": stored,
            "record": record,
            "message": (
                "Verified CEA Pavagada aggregate record imported"
                + (" and saved to Supabase." if stored else "; Supabase is not configured.")
            ),
        }
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("CEA daily generation import failed.")
        raise HTTPException(
            status_code=502,
            detail=f"CEA generation import failed: {exc}",
        ) from exc


@app.post("/api/actual-generation/cea-range")
async def import_cea_generation_range(
    start_date: date = Query(...),
    end_date: date = Query(...),
):
    """Fetch up to 31 reports; skip missing or unverified daily rows."""
    if end_date < start_date:
        raise HTTPException(status_code=422, detail="End date must be on or after start date.")
    span = (end_date - start_date).days + 1
    if span > 31:
        raise HTTPException(status_code=422, detail="Choose a maximum range of 31 days per batch.")

    imported: list[dict] = []
    skipped: list[dict] = []
    current = start_date
    while current <= end_date:
        try:
            imported.append(await _fetch_cea_record(current))
        except (ValueError, RuntimeError) as exc:
            skipped.append({"date": current.isoformat(), "reason": str(exc)})
        current += timedelta(days=1)

    try:
        stored = await _save_cea_records(imported)
    except Exception as exc:
        logger.exception("CEA date-range persistence failed.")
        raise HTTPException(
            status_code=502,
            detail=f"Verified CEA records were extracted, but Supabase persistence failed: {exc}",
        ) from exc

    return {
        "success": True,
        "enabled": SUPABASE_CONFIGURED,
        "stored": stored,
        "imported_count": len(imported),
        "skipped_count": len(skipped),
        "records": imported,
        "skipped": skipped,
        "message": (
            f"{len(imported)} verified CEA record(s) imported; "
            f"{len(skipped)} date(s) skipped."
        ),
    }


# =========================================================
# MANUAL WEATHER PERSISTENCE
# =========================================================

@app.post("/api/persist/weather")
async def persist_current_weather():

    try:

        data = await open_meteo_forecast()

        return await persist_weather_snapshot(data)

    except Exception as exc:

        logger.exception(
            "Weather snapshot persistence failed."
        )

        raise HTTPException(
            502,
            detail=f"Weather snapshot could not be persisted: {exc}",
        )


# =========================================================
# GET WEATHER SNAPSHOTS
# =========================================================

@app.get("/api/persist/weather")
async def recent_weather_snapshots(
    limit: int = Query(25, ge=1, le=100),
):

    if not SUPABASE_CONFIGURED:

        return {
            "enabled": False,
            "message": "Supabase is not configured.",
            "snapshots": [],
        }

    params = {
        "select": (
            "id,site_name,observed_at,retrieved_at,created_at"
        ),
        "order": "created_at.desc",
        "limit": str(limit),
        "site_name": f"eq.{SITE_NAME}",
    }

    try:

        snapshots = await supabase_request(
            "GET",
            "weather_snapshots",
            params=params,
        )

        return {
            "enabled": True,
            "snapshots": snapshots or [],
        }

    except Exception as exc:

        logger.exception(
            "Weather snapshot retrieval failed."
        )

        raise HTTPException(
            502,
            detail=f"Supabase snapshots unavailable: {exc}",
        )
