"""
Weather service: fetch forecast from Open-Meteo API
"""

import asyncio
import httpx
import os
from datetime import date, datetime
from typing import Optional
from sqlalchemy.orm import Session
from ..models.db_models import WeatherRecord, Restaurant

WEATHER_REQUEST_TIMEOUT_SECONDS = 60


class WeatherUnavailableError(Exception):
    """Raised when a prediction cannot obtain required weather data."""


WMO_CODES = {
    0: "Sunny", 1: "Mainly Clear", 2: "Partly Cloudy", 3: "Cloudy",
    45: "Foggy", 48: "Icy Fog",
    51: "Light Drizzle", 53: "Moderate Drizzle", 55: "Dense Drizzle",
    61: "Light Rain", 63: "Moderate Rain", 65: "Heavy Rain",
    80: "Light Rain Showers", 81: "Moderate Rain Showers", 82: "Heavy Rain Showers",
    95: "Thunderstorm", 96: "Thunderstorm with Hail", 99: "Thunderstorm Heavy Hail",
}

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"


async def fetch_weather_forecast(
    latitude: float, longitude: float, target_date: date, timezone: str = "Africa/Addis_Ababa"
) -> Optional[dict]:
    """
    Fetch weather forecast from Open-Meteo for the given location and date.
    Returns dict with temperature_c, condition, precipitation_mm or None on failure.
    """
    try:
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "daily": ["temperature_2m_max", "temperature_2m_min",
                      "precipitation_sum", "weathercode"],
            "timezone": timezone or "Africa/Addis_Ababa",
            "start_date": target_date.isoformat(),
            "end_date": target_date.isoformat(),
        }
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(
                WEATHER_REQUEST_TIMEOUT_SECONDS,
                connect=WEATHER_REQUEST_TIMEOUT_SECONDS,
            )
        ) as client:
            resp = await asyncio.wait_for(
                client.get(OPEN_METEO_URL, params=params),
                timeout=WEATHER_REQUEST_TIMEOUT_SECONDS,
            )
            resp.raise_for_status()
            data = resp.json()

        daily = data.get("daily", {})
        if not daily.get("time"):
            raise WeatherUnavailableError(
                "No weather forecast is available for this date. Choose a date within Open-Meteo's forecast range (normally the next 16 days)."
            )

        temp_max = daily["temperature_2m_max"][0]
        temp_min = daily["temperature_2m_min"][0]
        temp_avg = (
            round((float(temp_max) + float(temp_min)) / 2, 1)
            if temp_max is not None and temp_min is not None else None
        )
        precip = daily.get("precipitation_sum", [0])[0] or 0.0
        wmo = daily.get("weathercode", [0])[0] or 0
        condition = WMO_CODES.get(wmo, "Unknown")

        return {
            "temperature_c": temp_avg,
            "condition": condition,
            "precipitation_mm": round(float(precip), 1),
            "provider": "Open-Meteo",
            "raw": data,
        }
    except (httpx.RequestError, asyncio.TimeoutError) as e:
        raise WeatherUnavailableError(
            "Weather data could not be reached. Check your internet connection "
            "and try generating the prediction again."
        ) from e
    except httpx.HTTPStatusError as e:
        if e.response.status_code >= 500:
            message = "The weather service is temporarily unavailable. Try again later."
        else:
            message = (
                "Weather could not be retrieved for this date or location. "
                "Check the restaurant coordinates and choose a date within "
                "Open-Meteo's forecast range (normally the next 16 days)."
            )
        raise WeatherUnavailableError(message) from e
    except (ValueError, KeyError, IndexError, TypeError) as e:
        print(f"Invalid weather response: {e}")
        return None


async def get_or_fetch_weather(
    db: Session,
    restaurant: Restaurant,
    forecast_date: date,
) -> Optional[WeatherRecord]:
    """
    Return cached WeatherRecord or fetch a fresh one.
    """
    existing = (
        db.query(WeatherRecord)
        .filter(
            WeatherRecord.restaurant_id == restaurant.id,
            WeatherRecord.forecast_for == forecast_date,
        )
        .first()
    )
    if existing:
        return existing

    result = await fetch_weather_forecast(
        restaurant.latitude, restaurant.longitude, forecast_date, restaurant.timezone
    )
    if result is None:
        raise WeatherUnavailableError(
            "Weather provider returned no forecast for the selected date. "
            "Check the date and restaurant location, then try again."
        )

    record = WeatherRecord(
        restaurant_id=restaurant.id,
        forecast_for=forecast_date,
        temperature_c=result["temperature_c"],
        condition=result["condition"],
        precipitation_mm=result["precipitation_mm"],
        provider=result["provider"],
        raw_response=result.get("raw"),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record
