
from __future__ import annotations

import asyncio
import logging
import os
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
    version="1.1.0",
    description=(
        "Real-data weather, solar resource, and PV model "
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
# SCHEDULED WEATHER INGESTION
# =========================================================

async def scheduled_weather_ingestion():

    while not _ingestion_stop.is_set():

        try:

            payload = await open_meteo_forecast()

            result = await persist_weather_snapshot(payload)

            if result.get("saved"):
                logger.info(
                    "Weather snapshot saved to Supabase."
                )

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
                "endpoint": (
                    "Public reports (manual/source link integration pending)"
                ),
                "status": "not connected",
                "auth": "Public reporting sources",
                "update_frequency": "Depends on report publication",
                "data_type": "Actual generation where published",
                "description": (
                    "Actual plant-level production will be included "
                    "only after a reliable source and record format "
                    "are validated."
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
# GET ACTUAL GENERATION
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
