import os, math, httpx
from typing import List, Tuple

MAPBOX_TOKEN = os.getenv("MAPBOX_TOKEN")

def haversine(a: Tuple[float,float], b: Tuple[float,float]) -> float:
    # km
    R=6371
    dlat=math.radians(b[0]-a[0]); dlon=math.radians(b[1]-a[1])
    s= (math.sin(dlat/2)**2
       + math.cos(math.radians(a[0]))*math.cos(math.radians(b[0]))*math.sin(dlon/2)**2)
    return 2*R*math.asin(math.sqrt(s))

async def distance_matrix(coords: List[Tuple[float,float]]) -> List[List[float]]:
    """
    coords: [(lat,lon), ...] -> returns time minutes matrix using Mapbox Matrix (traffic-aware).
    fallback to haversine*2 min if token missing (for offline dev).
    """
    if not MAPBOX_TOKEN:
        n=len(coords)
        return [[(haversine(coords[i],coords[j])/40)*60 for j in range(n)] for i in range(n)]
    # Mapbox expects lon,lat
    locs = ";".join([f"{c[1]},{c[0]}" for c in coords])
    url = f"https://api.mapbox.com/directions-matrix/v1/mapbox/driving-traffic/{locs}"
    params = {"annotations":"duration", "access_token": MAPBOX_TOKEN}
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.get(url, params=params)
        r.raise_for_status()
        durations = r.json()["durations"]
        # seconds -> minutes
        return [[(d or 0)/60 for d in row] for row in durations]

async def route_polyline(latlon_pairs: List[Tuple[float,float]]) -> dict:
    """Return a GeoJSON LineString using Mapbox Directions."""
    if not MAPBOX_TOKEN:
        return {"type":"Feature","geometry":{"type":"LineString",
                    "coordinates":[(lon,lat) for lat,lon in latlon_pairs]},
                "properties":{}}
    locs=";".join([f"{lon},{lat}" for lat,lon in latlon_pairs])
    url=f"https://api.mapbox.com/directions/v5/mapbox/driving-traffic/{locs}"
    params={"geometries":"geojson","overview":"full","access_token":MAPBOX_TOKEN}
    async with httpx.AsyncClient(timeout=30) as client:
        r=await client.get(url,params=params); r.raise_for_status()
        return r.json()["routes"][0]["geometry"]
