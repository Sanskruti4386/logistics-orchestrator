import os, httpx

OPENWEATHER_KEY = os.getenv("OPENWEATHER_KEY")

async def weather_buffer_minutes(lat: float, lon: float, base_time_min: int, perc: float=0.1) -> int:
    """
    If heavy rain/snow alerts → add buffer = base_time * perc
    Otherwise return base_time.
    """
    if not OPENWEATHER_KEY:
        return base_time_min
    url="https://api.openweathermap.org/data/3.0/onecall"
    params={"lat":lat,"lon":lon,"appid":OPENWEATHER_KEY}
    async with httpx.AsyncClient(timeout=20) as client:
        r=await client.get(url, params=params); r.raise_for_status()
        data=r.json()
        alerts = data.get("alerts", [])
        risky = any(("rain" in a.get("event","").lower() or "storm" in a.get("event","").lower())
                    for a in alerts)
        return int(base_time_min*(1+perc)) if risky else base_time_min
