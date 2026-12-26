"""Data tools for the NYC 311 agent. Each tool is just a function."""
from datetime import date, timedelta

import requests

URL = "https://data.cityofnewyork.us/resource/erm2-nwe9.json"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
COLUMNS = {"borough", "agency", "complaint_type"}
BOROUGHS = {"BRONX", "BROOKLYN", "MANHATTAN", "QUEENS", "STATEN ISLAND"}


def check_dates(start_date, end_date, max_days=None):
    """Return clean dates, or raise an error the model can read and fix."""
    start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
    if end <= start:
        raise ValueError("end_date must be after start_date (end_date is not included)")
    if max_days is not None and (end - start).days > max_days:
        raise ValueError(f"date range is too long; the limit is {max_days} days")
    return start.isoformat(), end.isoformat()


def daily_counts(start_date, end_date, complaint_type=None):
    """Requests per day, optionally for one complaint type. Excludes end_date."""
    start_date, end_date = check_dates(start_date, end_date, max_days=366)
    where = f"created_date >= '{start_date}' and created_date < '{end_date}'"
    if complaint_type is not None:
        safe = complaint_type.replace("'", "''")  # keeps quotes from breaking the query
        where += f" and complaint_type = '{safe}'"

    params = {
        "$select": "date_trunc_ymd(created_date) as day, count(*) as n",
        "$where": where,
        "$group": "day",
        "$order": "day",
    }
    r = requests.get(URL, params=params, timeout=30)
    r.raise_for_status()
    return [{"day": x["day"][:10], "n": int(x["n"])} for x in r.json()]


def counts_by(column, start_date, end_date, borough=None, limit=10):
    """Top values of a column by request count, optionally in one borough."""
    # Reject inputs we don't support. The model reads these messages and retries.
    if column not in COLUMNS:
        raise ValueError(f"column must be one of {sorted(COLUMNS)}")
    if borough is not None and borough not in BOROUGHS:
        raise ValueError(f"borough must be one of {sorted(BOROUGHS)}")
    start_date, end_date = check_dates(start_date, end_date)
    limit = max(1, min(int(limit), 50))

    where = f"created_date >= '{start_date}' and created_date < '{end_date}'"
    if borough is not None:
        where += f" and borough = '{borough}'"

    params = {
        "$select": f"{column}, count(*) as n",
        "$where": where,
        "$group": column,
        "$order": "n DESC",
        "$limit": limit,
    }
    r = requests.get(URL, params=params, timeout=30)
    r.raise_for_status()
    return [{"value": x.get(column, "Unknown"), "n": int(x["n"])} for x in r.json()]


def get_weather(start_date, end_date):
    """Daily NYC low and high in Fahrenheit. Excludes end_date."""
    start_date, end_date = check_dates(start_date, end_date, max_days=93)
    # Open-Meteo includes its end date, so step back one day to match the 311 tools
    last_day = date.fromisoformat(end_date) - timedelta(days=1)
    params = {
        "latitude": 40.71,
        "longitude": -74.01,
        "daily": "temperature_2m_min,temperature_2m_max",
        "temperature_unit": "fahrenheit",
        "timezone": "America/New_York",
        "start_date": start_date,
        "end_date": last_day.isoformat(),
    }
    r = requests.get(WEATHER_URL, params=params, timeout=30)
    r.raise_for_status()
    d = r.json()["daily"]
    return [
        {"day": day, "low_f": low, "high_f": high}
        for day, low, high in zip(
            d["time"], d["temperature_2m_min"], d["temperature_2m_max"]
        )
    ]


def percent_change(old, new):
    """Percent change from old to new, and new as a multiple of old."""
    if old == 0:
        raise ValueError("old can't be 0")
    return {"percent": round((new - old) / old * 100, 1), "times": round(new / old, 2)}


if __name__ == "__main__":
    # Quick check of all four tools, with no AI involved
    print("Heat complaints per day")
    for row in daily_counts("2026-12-14", "2026-12-21", complaint_type="Heat/Hot Water"):
        print(row)

    print("\nTop Brooklyn complaints")
    for row in counts_by("complaint_type", "2026-12-14", "2026-12-21", borough="BROOKLYN"):
        print(row)

    print("\nWeather")
    for row in get_weather("2026-12-14", "2026-12-21"):
        print(row)

    print("\nChange in heat complaints, Dec 15 to 16")
    print(percent_change(709, 2259))
