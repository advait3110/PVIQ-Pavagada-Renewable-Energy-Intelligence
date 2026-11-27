from __future__ import annotations

import asyncio
import logging
import os
from datetime import date, datetime, timedelta
from typing import Any
from pydantic import BaseModel, Field
from zoneinfo import ZoneInfo

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

LAT = float(os.getenv("SITE_LATITUDE", "14.10"))
LON = float(os.getenv("SITE_LONGITUDE", "77.26"))
SITE_NAME = os.getenv("SITE_NAME", "Pavagada Solar Park")
SITE_REGION = os.getenv("SITE_REGION", "Tumakuru district, Karnataka, India")
SITE_CAPACITY_MW = float(os.getenv("SITE_CAPACITY_MW", "2050"))
IST = ZoneInfo("Asia/Kolkata")
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")



class GenerationRecordIn(BaseModel):
    generation_date: date
    generation_mwh: float = Field(ge=0)
    original_value: float | None = Field(default=None, ge=0)
    original_unit: str | None = Field(default=None, max_length=16)
    source_name: str = Field(min_length=2, max_length=160)
    source_url: str | None = Field(default=None, max_length=500)

class GenerationImportIn(BaseModel):
    site_name: str = SITE_NAME
    records: list[GenerationRecordIn] = Field(min_length=1, max_length=5000)


app = FastAPI(title="Pavagada Renewable Intelligence API", version="1.0.0", description="Real-data weather, solar resource, and PV model endpoints for the Pavagada Solar Park case study.")
logger = logging.getLogger("pviq")
_ingestion_task: asyncio.Task | None = None
_ingestion_stop = asyncio.Event()

app.add_middleware(CORSMiddleware, allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(","), allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


_cache: dict[str, tuple[datetime, Any]] = {}
_cache_locks: dict[str, asyncio.Lock] = {}


def cache_get(key: str, ttl_seconds: int):
    item = _cache.get(key)
    if item and (datetime.utcnow() - item[0]).total_seconds() < ttl_seconds:
        return item[1]
    return None


def cache_set(key: str, value: Any):
    _cache[key] = (datetime.utcnow(), value)


def get_lock(key: str):
    if key not in _cache_locks:
        _cache_locks[key] = asyncio.Lock()
    return _cache_locks[key]


async def fetch_json(url: str, params: dict | None = None, timeout: float = 25):
    async with httpx.AsyncClient(timeout=timeout, headers={"User-Agent": "Pavagada-Renewable-Intelligence/1.0"}) as client:
        response = await client.get(url, params=params)
        response.raise_for_status()
        return response.json()



def site_info():
    return {
        "name": SITE_NAME,
        "region": SITE_REGION,
        "latitude": LAT,
        "longitude": LON,
        "timezone": "Asia/Kolkata",
        "capacity_mw": SITE_CAPACITY_MW,
        "capacity_note": "Park-level nameplate capacity reference. Actual plant-level telemetry is not connected.",
    }



async def open_meteo_forecast():
    cached = cache_get("forecast", 900)
    if cached is not None:
        return cached
    async with get_lock("forecast"):
        cached = cache_get("forecast", 900)
        if cached is not None:
            return cached
        params = {
            "latitude": LAT, "longitude": LON, "timezone": "Asia/Kolkata",
            "forecast_days": 7,
            "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,cloud_cover,wind_speed_10m,wind_direction_10m,shortwave_radiation",
            "hourly": "temperature_2m,relative_humidity_2m,precipitation,cloud_cover,wind_speed_10m,wind_direction_10m,shortwave_radiation,direct_radiation,diffuse_radiation,direct_normal_irradiance",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max,sunshine_duration,shortwave_radiation_sum",
        }
        data = await fetch_json("https://api.open-meteo.com/v1/forecast", params)
        data["_source"] = {"provider": "Open-Meteo Forecast API", "retrieved_at": datetime.now(IST).isoformat(), "kind": "forecast and current model data"}
        cache_set("forecast", data)
        return data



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
            "latitude": LAT, "longitude": LON, "timezone": "Asia/Kolkata",
            "start_date": start.isoformat(), "end_date": end.isoformat(),
            "hourly": "temperature_2m,relative_humidity_2m,precipitation,cloud_cover,wind_speed_10m,wind_direction_10m,shortwave_radiation,direct_radiation,diffuse_radiation,direct_normal_irradiance",
            "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max,sunshine_duration,shortwave_radiation_sum",
        }
        data = await fetch_json("https://archive-api.open-meteo.com/v1/archive", params)
        data["_source"] = {"provider": "Open-Meteo Historical Weather API", "retrieved_at": datetime.now(IST).isoformat(), "kind": "historical weather reanalysis"}
        cache_set(key, data)
        return data



async def pvgis_series(peakpower: float = 1000, loss: float = 14, angle: float = 15, aspect: float = 0, year: int = 2023):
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
        "lat": LAT, "lon": LON, "startyear": year, "endyear": year,
        "pvcalculation": 1, "peakpower": peakpower, "loss": loss,
        "trackingtype": 0, "angle": angle, "aspect": aspect,
        "mountingplace": "free", "outputformat": "json",
    }
    data = await fetch_json("https://re.jrc.ec.europa.eu/api/v5_3/seriescalc", params, timeout=40)
    hourly = data.get("outputs", {}).get(" hourly", []) or data.get("outputs", {}).get("hourly", [])
    totals = data.get("outputs", {}).get("totals", {})
    result = {
        "source": "PVGIS — European Commission Joint Research Centre",
        "model_year": year,
        "location": site_info(),
        "system": {"peakpower_kwp": peakpower, "loss_percent": loss, "tilt_degrees": angle, "azimuth_degrees_from_south": aspect, "tracking": "fixed"},
        "totals": totals,
        "hourly": hourly,
        "raw_outputs": data.get("outputs", {}),
        "meta": data.get("meta", {}),
        "retrieved_at": datetime.now(IST).isoformat(),
        "data_label": "PVGIS historical-weather-based PV simulation — NOT actual plant generation",
    }
    cache_set(key, result)
    return result



async def nasa_power(start: str | None = None, end: str | None = None):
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
        "community": "RE", "longitude": LON, "latitude": LAT,
        "start": start, "end": end, "format": "JSON",
    }
    data = await fetch_json("https://power.larc.nasa.gov/api/temporal/hourly/point", params, timeout=45)
    result = {"data": data, "source": "NASA POWER", "retrieved_at": datetime.now(IST).isoformat(), "location": site_info(), "parameters": params["parameters"]}
    cache_set(key, result)
    return result



async def persist_weather_snapshot(weather: dict):
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        return {"enabled": False, "message": "Supabase not configured. Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in backend/.env."}
    snapshot = {
        "site_name": SITE_NAME,
        "observed_at": weather.get("current", {}).get("time"),
        "retrieved_at": weather.get("_source", {}).get("retrieved_at"),
        "payload": {
            "current": weather.get("current", {}),
            "source": weather.get("_source", {}),
            "location": site_info(),
        },
    }
    url = f"{SUPABASE_URL}/rest/v1/weather_snapshots"
    headers = {"apikey": SUPABASE_SERVICE_ROLE_KEY, "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}", "Content-Type": "application/json", "Prefer": "return=minimal"}
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(url, json=snapshot, headers=headers)
        response.raise_for_status()
    return {"enabled": True, "saved": True}



async def scheduled_weather_ingestion():
    interval_minutes = max(15, int(os.getenv("SNAPSHOT_INTERVAL_MINUTES", "30")))
    while not _ingestion_stop.is_set():
        try:
            payload = await open_meteo_forecast()
            await persist_weather_snapshot(payload)
            logger.info("Scheduled weather snapshot cycle completed.")
        except Exception as exc:
            logger.warning("Scheduled weather snapshot failed: %s", exc)
        try:
            await asyncio.wait_for(_ingestion_stop.wait(), timeout=interval_minutes * 60)
        except asyncio.TimeoutError:
            pass


@app.on_event("startup")
async def start_scheduled_ingestion():
    global _ingestion_task
    if SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY:
        _ingestion_stop.clear()
        _ingestion_task = asyncio.create_task(scheduled_weather_ingestion())
        logger.info("Supabase scheduled ingestion enabled; interval=%s minutes", os.getenv("SNAPSHOT_INTERVAL_MINUTES", "30"))
    else:
        logger.info("Supabase not configured; scheduled persistence is disabled.")


@app.on_event("shutdown")
async def stop_scheduled_ingestion():
    if _ingestion_task:
        _ingestion_stop.set()
        await _ingestion_task



@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "Pavagada Renewable Intelligence API", "time": datetime.now(IST).isoformat(), "supabase_configured": bool(SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY)}



@app.get("/api/site")
async def site():
    return site_info()



@app.get("/api/weather")
async def weather():
    try:
        return await open_meteo_forecast()
    except Exception as exc:
        raise HTTPException(502, detail=f"Open-Meteo forecast unavailable: {exc}")



@app.get("/api/history")
async def history(days: int = Query(7, ge=1, le=30)):
    try:
        return await open_meteo_history(days)
    except Exception as exc:
        raise HTTPException(502, detail=f"Historical weather unavailable: {exc}")



@app.get("/api/pvgis")
async def pvgis(peakpower: float = Query(1000, gt=0), loss: float = Query(14, ge=0, le=50), angle: float = Query(15, ge=0, le=90), aspect: float = Query(0, ge=-180, le=180), year: int = Query(2023, ge=2005, le=2023)):
    try:
        return await pvgis_series(peakpower, loss, angle, aspect, year)
    except Exception as exc:
        raise HTTPException(502, detail=f"PVGIS solar model unavailable: {exc}")



@app.get("/api/nasa-power")
async def nasa(start: str | None = None, end: str | None = None):
    try:
        return await nasa_power(start, end)
    except Exception as exc:
        raise HTTPException(502, detail=f"NASA POWER unavailable: {exc}")



@app.get("/api/sources")
async def sources():
    return {
        "location": site_info(),
        "sources": [
            {"id": "open-meteo-forecast", "name": "Open-Meteo Forecast", "category": "Weather & solar conditions", "endpoint": "api.open-meteo.com/v1/forecast", "status": "ready", "auth": "No API key required for eligible use", "update_frequency": "Forecast refresh on a 15-minute cache", "data_type": "Forecast/model output", "description": "Current conditions and 7-day hourly/daily weather and solar radiation variables."},
            {"id": "open-meteo-archive", "name": "Open-Meteo Historical Weather", "category": "Historical weather", "endpoint": "archive-api.open-meteo.com/v1/archive", "status": "ready", "auth": "No API key required for eligible use", "update_frequency": "Cached for 6 hours", "data_type": "Historical reanalysis", "description": "Hourly historical weather and radiation values for the selected date range."},
            {"id": "pvgis", "name": "PVGIS / European Commission JRC", "category": "PV modeling", "endpoint": "re.jrc.ec.europa.eu/api/v5_3/seriescalc", "status": "ready", "auth": "No API key required", "update_frequency": "Cached for 12 hours", "data_type": "Historical weather-based simulation", "description": "Hourly modeled photovoltaic output for a configurable system at Pavagada. Not actual plant telemetry."},
            {"id": "nasa-power", "name": "NASA POWER", "category": "Solar & climate data", "endpoint": "power.larc.nasa.gov/api/temporal/hourly/point", "status": "ready", "auth": "Public API", "update_frequency": "Cached for 12 hours", "data_type": "Satellite/meteorological data", "description": "Hourly solar radiation, temperature, humidity and wind data for Pavagada coordinates."},
            {"id": "cea", "name": "Central Electricity Authority", "category": "Actual generation reference", "endpoint": "Public reports (manual/source link integration pending)", "status": "not connected", "auth": "Public reporting sources", "update_frequency": "Depends on report publication", "data_type": "Actual generation where published", "description": "Actual plant-level production will be included only after a reliable source and record format are validated."},
            {"id": "supabase", "name": "Supabase PostgreSQL", "category": "Persistence", "endpoint": "Configured by user", "status": "configured" if SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY else "optional", "auth": "Service role key kept server-side", "update_frequency": "On snapshot ingestion", "data_type": "Stored weather snapshots", "description": "Optional persistence layer for normalized API snapshots. Not required for external APIs to run."},
        ]
    }



@app.get("/api/overview")
async def overview():
    results = await asyncio.gather(open_meteo_forecast(), open_meteo_history(7), return_exceptions=True)
    forecast, history_data = results
    if isinstance(forecast, Exception):
        forecast = {"error": str(forecast)}
    if isinstance(history_data, Exception):
        history_data = {"error": str(history_data)}
    return {"site": site_info(), "weather": forecast, "history": history_data, "generated_at": datetime.now(IST).isoformat(), "source_notes": "Weather data is provider-generated observation/forecast/reanalysis. No synthetic telemetry is used."}

@app.get("/api/actual-generation")
async def get_actual_generation(limit: int = Query(5000, ge=1, le=10000)):
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        return {"enabled": False, "records": [], "message": "Supabase is not configured; use browser-local imported records."}
    url = f"{SUPABASE_URL}/rest/v1/actual_generation_records"
    params = {"select": "generation_date,generation_mwh,original_value,original_unit,source_name,source_url,created_at", "order": "generation_date.asc", "limit": str(limit), "site_name": f"eq.{SITE_NAME}"}
    headers = {"apikey": SUPABASE_SERVICE_ROLE_KEY, "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}"}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(url, params=params, headers=headers)
            response.raise_for_status()
        return {"enabled": True, "records": response.json()}
    except Exception as exc:
        raise HTTPException(502, detail=f"Actual generation records unavailable: {exc}")


@app.post("/api/actual-generation/import")
async def import_actual_generation(payload: GenerationImportIn):
    records = [
        {"site_name": payload.site_name, "generation_date": r.generation_date.isoformat(), "generation_mwh": r.generation_mwh, "original_value": r.original_value, "original_unit": r.original_unit, "source_name": r.source_name, "source_url": r.source_url}
        for r in payload.records
    ]
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        return {"stored": False, "count": len(records), "message": "Validated. Supabase not configured; browser-local persistence is used."}
    url = f"{SUPABASE_URL}/rest/v1/actual_generation_records"
    headers = {"apikey": SUPABASE_SERVICE_ROLE_KEY, "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}", "Content-Type": "application/json", "Prefer": "resolution=merge-duplicates,return=minimal"}
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(url, params={"on_conflict": "site_name,generation_date,source_name"}, json=records, headers=headers)
            response.raise_for_status()
        return {"stored": True, "count": len(records), "message": "Actual generation records upserted into Supabase."}
    except Exception as exc:
        raise HTTPException(502, detail=f"Supabase generation import failed: {exc}")



@app.post("/api/persist/weather")
async def persist_current_weather():
    try:
        data = await open_meteo_forecast()
        return await persist_weather_snapshot(data)
    except Exception as exc:
        raise HTTPException(502, detail=f"Weather snapshot could not be persisted: {exc}")


@app.get("/api/persist/weather")
async def recent_weather_snapshots(limit: int = Query(25, ge=1, le=100)):
    if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
        return {"enabled": False, "message": "Supabase is not configured", "snapshots": []}
    url = f"{SUPABASE_URL}/rest/v1/weather_snapshots"
    params = {"select": "id,site_name,observed_at,retrieved_at,created_at", "order": "created_at.desc", "limit": str(limit), "site_name": f"eq.{SITE_NAME}"}
    headers = {"apikey": SUPABASE_SERVICE_ROLE_KEY, "Authorization": f"Bearer {SUPABASE_SERVICE_ROLE_KEY}"}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(url, params=params, headers=headers)
            response.raise_for_status()
        return {"enabled": True, "snapshots": response.json()}
    except Exception as exc:
        raise HTTPException(502, detail=f"Supabase snapshots unavailable: {exc}")
